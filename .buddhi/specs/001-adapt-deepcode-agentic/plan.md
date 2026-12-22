# Implementation Plan: Buddhi Agentic Platform (DeepCode Migration with LiteRT-LM, Angular 22, and Textual)

**Branch**: `001-adapt-deepcode-agentic` | **Date**: 2026-12-22 | **Spec**: [spec.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/001-adapt-deepcode-agentic/spec.md)

**Input**: Feature specification from `.buddhi/specs/001-adapt-deepcode-agentic/spec.md` and clean-room contracts from [deepcode-audit.md](file:///C:/DevDojo/Buddhi/buddhi-cli/docs/deepcode-audit.md).

---

## Summary

Build a clean-slate, local-only agentic coding platform (`buddhi`) in `buddhi-cli` adapting DeepCode's multi-surface architecture with zero runtime imports from `temp/deepcode`. A single Python `>=3.12` daemon (`FastAPI` + `uvicorn` + `Pydantic v2` + `SQLite WAL`) manages local AI inference through an isolated `litert-lm serve` wrapper (defaulting to Gemma 4 E4B), discovers project/user extensions canonically from `.agents/`, and serves four surfaces over loopback JSON-RPC 2.0 + WebSocket: headless CLI (`buddhi exec`), Textual TUI (`buddhi`/`buddhi tui`), Angular 22 + `angular.lk` WebUI (`buddhi web`) matching `buddhi-ai`'s layout and WCAG 2.2 AA remediated OKLCH color theme, and a build-from-source Tauri v2 Desktop app (`buddhi desktop`). Full DeepCode feature parity includes `/goal` verification loops, Paper2Code multi-stage workflows, and scheduled automations.

---

## Technical Context

**Language/Version**: Python `>=3.12` (core, daemon, CLI, TUI), TypeScript `~6.0` / Angular `22.3` (`web-ui/`), Rust stable / Tauri `v2` (`desktop/src-tauri/`).

**Primary Dependencies**:
- Python (`uv`): `fastapi`, `uvicorn[standard]`, `httpx`, `pydantic>=2`, `typer`, `textual`, `pyyaml`, `croniter`, stdlib `sqlite3` (SQLite 3.43+ `STRICT` + WAL).
- WebUI (`pnpm`): `@angular/core ^22.3`, `@angular/cdk`, `@angular/router`, `tailwindcss ^4`, `@tailwindcss/postcss`, `angular.lk` primitives (`class-variance-authority`, `clsx`, `tailwind-merge`), `@lucide/angular`, `@fontsource/geist`, `@fontsource/geist-mono`, `@fontsource/source-serif-4`, `marked`, `shiki`.
- Desktop (`cargo`): `tauri 2`, `reqwest` / loopback HTTP+WS client, `serde`, `tokio` (no prebuilt `externalBin`, no telemetry/updater crates).
- External local runtime: `litert-lm` CLI (`uv tool install litert-lm`) serving Gemma 4 E4B/E2B locally.

**Storage**: Single local SQLite database (`~/.buddhi/buddhi.db`, WAL mode, `STRICT` tables, `foreign_keys=ON`, `1` serialized writer + `4-8` read-only connections) + `~/.buddhi/config.toml`, `~/.buddhi/litert-lm-config.json`, `~/.buddhi/daemon.state.json` (`0600` / user-only DACL), and `~/.buddhi/artifacts/`.

**Testing**: `pytest` + `pytest-asyncio` (core, RPC/WS transport, SQLite WAL, LiteRT-LM mock, `/goal`, workflows, headless CLI), Textual `Pilot` (headless TUI), `vitest` + `@angular/core` `TestBed` (WebUI + ARIA/keyboard), `cargo test` (Tauri sidecar state machine), `ruff`, `mypy`, `cargo clippy`, `buddhi scripts verify-a11y`, `buddhi scripts contrast`.

**Target Platform**: Windows 11, macOS, and Linux developer workstations (local loopback only).

**Project Type**: Multi-surface local monorepo (Python CLI/Daemon/TUI + Angular 22 WebUI + Tauri v2 Desktop).

**Performance Goals**:
- Cross-surface event propagation (`skills.changed`, `approval.requested`, thread updates) `< 500 ms` (SC-003).
- WebSocket heartbeat `30s` ping / `2s` pong; concurrency isolation `8` normal / `4` slow executors; outbox cap `1024` frames / `8 MiB` (`1013` + `event/replay`).
- Desktop cold-start sidecar handshake `< 45s`; graceful shutdown `< 35s`.

**Constraints**:
- Strictly local-only: loopback `127.0.0.1:7420` (daemon) and `127.0.0.1:8080` (`litert-lm serve`, internal only). Zero cloud LLM APIs, remote OAuth, billing, voice dictation, or telemetry.
- Zero `deepcode` commands, `~/.deepcode` defaults, or runtime imports from `temp/deepcode`.
- Build-from-source Desktop (`no externalBin`); zero Node/`pnpm` required for PyPI/`uv` end users (compiled WebUI bundled into wheel).
- WCAG 2.2 AA contrast (`>= 4.5:1` text, `>= 3:1` UI) across light and dark modes.

**Scale/Scope**: Single-user local workstation, up to `32` concurrent WebSocket clients, `50,000`-row / `14`-day durable event replay log, `11` WebUI feature views, `20+` `buddhi` CLI subcommands.

---

## Architectural Trade-offs & System Design Lenses

### 1. Structural Trade-off Evaluations (`system-design`)

| Decision | Chosen Approach | Alternative Rejected | Trade-off Summary |
| :--- | :--- | :--- | :--- |
| **Core Topology** | Single loopback daemon (`127.0.0.1:7420`) serving CLI, TUI, WebUI, and Desktop | Embedded in-process core per client | Gains single SQLite writer, shared `litert-lm` process ownership, and `<500ms` cross-surface live updates; costs daemon lifecycle management (mitigated by attach-or-spawn + `buddhi service`). |
| **LiteRT-LM Integration** | Managed `litert-lm serve --config ~/.buddhi/litert-lm-config.json` on `127.0.0.1:8080` via `httpx` SSE | Inline CLI flags on `serve` or shelling out to `litert-lm run` per turn | Locally verified `litert-lm serve` reads `backend` and `enable_speculative_decoding` from `--config FILE`, not inline flags. Isolated config enables clean GPU→CPU fallback without mutating `~/.litert-lm/config.json` and avoids cold model reload per turn. |
| **SQLite Concurrency** | Single serialized writer (`BEGIN IMMEDIATE`) + `4-8` read-only connections in WAL mode | Uncoordinated multi-connection writes from `8+4` executors | Eliminates `SQLITE_BUSY` write-upgrade deadlocks and makes state mutation + `events.seq` emission atomic; keeps reads non-blocking. |
| **Event Persistence** | Durable coarse events in SQLite `events` table; live-only `item.delta` & `terminal.output` | Persisting every token delta | Keeps `event/replay` fast and bounded (`50k` rows / `14d`) after `1013` backpressure disconnects without bloating SQLite. |
| **Tauri Sidecar Transport** | Loopback HTTP/WS (`127.0.0.1:7420`) attach-or-spawn | Dedicated piped-stdio sidecar per window | Allows Desktop, TUI, and WebUI to share one live daemon and one loaded Gemma 4 E4B model in VRAM/RAM; prevents duplicate model loads. |

### 2. Three Architectural Lenses

- **Fewest-slices**: Slice 1 delivers the full local loop end-to-end (`src/buddhi/` core + `litert-lm` wrapper + SQLite WAL + FastAPI JSON-RPC daemon + `.agents/` loader + `buddhi exec --json`). Subsequent slices attach surfaces cleanly onto the frozen JSON-RPC 2.0 contract: Slice 2 (Textual TUI), Slice 3 (Angular 22 + `angular.lk` WebUI), Slice 4 (Tauri v2 Desktop + OS services), Slice 5 (`/goal` loop, Paper2Code workflows, scheduled automations).
- **Risk-first**: De-risk the three highest-volatility boundaries first in Slice 1: (1) `litert-lm serve` subprocess lifecycle + GPU→CPU fallback + non-stderr readiness polling (`/v1/models`), (2) WebSocket backpressure (`1013`), drain mode (`-32000`), and one-time `#ticket=` / `Origin` / `Host` security controls, and (3) WCAG 2.2 AA contrast remediation of `buddhi-ai`'s raw OKLCH tokens before scaffolding UI components.
- **Seam-quality**: Strict unidirectional layering (`cli/` & `tui/` -> `app_server/` -> `core/` -> `runtime/`, `agents_loader/`, `storage/`). All clients speak the same Pydantic-validated JSON-RPC 2.0 schema (`buddhi schema` exports JSON Schema for Angular TypeScript types). Zero shims or imports from `temp/deepcode`.

---

## `AGENTS.md` & `DESIGN.md` Compliance Check

*GATE: Checked pre-implementation; remediation actions scheduled in Phase 0 / Slice 1.*

- [ ] **`AGENTS.md` missing** (removed in `v2` reset commit `41c7359`): Create concise root `AGENTS.md` (~12 lines) via `/agents-md` once `pyproject.toml`, `web-ui/package.json`, and `desktop/src-tauri/Cargo.toml` are initialized.
- [ ] **`DESIGN.md` missing**: Create root `DESIGN.md` documenting the two-layer OKLCH (WebUI) and sRGB hex (Textual TUI) token contract derived from `buddhi-ai`, including WCAG 2.2 AA contrast remediations, and validate via `/design-md` + `buddhi scripts contrast`.
- [ ] **`A11Y-DECISIONS.md` & `REPORT.md` missing**: Create both before WebUI/Desktop delivery per `.agents/rules/a11y.md`.
- [x] **Architectural constraints respected**: Clean-room `docs/deepcode-audit.md` contracts, local-only LiteRT-LM inference, `.agents/` canonical discovery, zero `deepcode` commands, zero cloud egress.
- [x] **Approved toolchain**: `uv` (Python >=3.12), `pnpm` (Angular 22), `cargo` (Tauri v2), `litert-lm` CLI.

---

## Architecture Blueprint

### 1. Backend Core, Daemon & LiteRT-LM Runtime (`src/buddhi/`)
- **CLI (`src/buddhi/cli/`)**: Typer root app (`buddhi`) with default callback launching Textual TUI; subcommands `tui`/`chat`, `web`, `desktop`, `serve`, `service`, `init`, `exec`, `loop`, `schedule`, `automation`, `approval`, `model`, `skill`, `plugin`, `hooks`, `mcp`, `session`, `workflow`, `schema`, `exit-codes`, `doctor`.
- **LiteRT-LM Wrapper (`src/buddhi/runtime/`)**:
  - `LiteRTManager` renders `~/.buddhi/litert-lm-config.json` (backend `gpu`/`cpu`, `enable_speculative_decoding`), runs `litert-lm serve --config ~/.buddhi/litert-lm-config.json --host 127.0.0.1 --port 8080`, polls `GET /v1/models` (ignoring stderr `FutureWarning` noise), falls back to CPU with `server.warning` (`LITERT_GPU_FALLBACK`) if GPU startup fails, and wraps `litert-lm list|import|describe|delete` under `buddhi model`.
  - `LiteRTClient` streams `POST /v1/chat/completions` over `httpx.AsyncClient` and maps SSE chunks/tool calls into `item.delta`.
- **JSON-RPC 2.0 Daemon (`src/buddhi/app_server/`)**:
  - Loopback `127.0.0.1:7420` (`GET /health`, `POST /rpc`, `WS /ws`, `POST /auth/exchange`, static WebUI `GET /*`) + stdio transport (`1 MiB` frame cap).
  - Dual `asyncio.Semaphore` pools (`8` normal / `4` slow), max `32` WS clients, `30s`/`2s` heartbeat, outbox cap `1024` frames / `8 MiB` (close `1013` + `event/replay`), drain-mode allowlist (`-32000` `SERVICE_DRAINING`, `retryable: true`).
  - Explicitly omits `provider/login/*`, `provider/logout`, `mcp/oauth/*`, billing, dictation, and telemetry (`-32601`).
- **`.agents/` Canonical Loader (`src/buddhi/agents_loader/`)**:
  - Precedence: builtin (`src/buddhi/builtin_agents/`) -> `~/.agents/` -> workspace `.agents/` hierarchy (plus `AGENTS.md`).
  - Discovers skills (`skills/*/SKILL.md`), rules (`rules/*.md`), agents (`agents/*.md`), hooks (`hooks.json` + `hooks/`), memory (`memory/`), and local stdio MCP (`mcp_config.json`).
  - Debounced (`250ms`) watcher emits `skills.changed`, `mcp.changed`, `settings.changed`.
- **Advanced Parity (`src/buddhi/core/`)**:
  - `/goal` state machine (`goal_engine.py`): `pending -> running -> verify -> passed|retry|escalated` + `paused`/`reopen`/`cleared`, `GoalRuntimeContext`, `settle()`, hold cap `3`, premature self-block guard (`<3` turns), tiered verify pipeline (rule -> `verify_cmd` -> optional reviewer), stall (`3`) / rejection (`10`) / `impossible` / stale-objective guards, two-step confirmation for proposed checks.
  - Paper2Code `WorkflowService` (`ingest_spec -> plan_architecture -> extract_components -> generate_code -> verify`) and `SchedulerService` (cron/interval/once persisted in SQLite).

### 2. SQLite WAL Persistence (`src/buddhi/storage/`)
- **Database**: `~/.buddhi/buddhi.db` (`PRAGMA journal_mode=WAL`, `foreign_keys=ON`, `synchronous=NORMAL`, `busy_timeout=5000`, `auto_vacuum=INCREMENTAL`, `STRICT` tables).
- **Tables**: `schema_migrations`, `projects`, `model_configs`, `threads`, `goals`, `turns`, `turn_items`, `goal_verdicts`, `approvals`, `events` (`seq INTEGER PRIMARY KEY AUTOINCREMENT`, `CHECK (method != 'item.delta')`), `workflow_runs`, `workflow_stages`, `automations`, `automation_runs`.
- **Migrations**: Versioned SQL files in `src/buddhi/storage/migrations/` with SHA-256 verification and pre-migration `conn.backup()` snapshots (`~/.buddhi/backups/`, retain `3`).
- **Retention**: `events` capped at `50,000` rows / `14` days (floor `5,000`, `gap_detected: true` triggers full `thread/get` resync); inline tool/terminal output capped at `64 KiB` with spill to `~/.buddhi/artifacts/`.

### 3. Security Controls
- **Loopback & DNS Rebinding**: Bind `127.0.0.1` only (reject `0.0.0.0`/`::`). Validate `Host` against exact loopback allowlist (`421 Misdirected Request`) and `Origin` against allowlist (`403 Forbidden`, no `ACA-Origin: *`, no cookies). Keep `127.0.0.1:8080` internal to the daemon.
- **Browser Auth**: One-time `#ticket=<token>` (`secrets.token_urlsafe(32)`, SHA-256 stored, `60s` TTL, fragment stripped via `history.replaceState`) -> `POST /auth/exchange` -> origin-bound `sessionToken` stored in memory/`sessionStorage` only -> WS subprotocol `Sec-WebSocket-Protocol: buddhi.rpc, buddhi.session.<token>` (server echoes `buddhi.rpc` only). Redact tokens from all logs.
- **Hook Trust Gate**: Canonical `SHA-256` over `.agents/hooks.json` + all referenced `.agents/hooks/*` scripts persisted per workspace. Untrusted or modified hooks fail closed until explicitly approved (`buddhi hooks trust` / UI dialog); never auto-trusted in non-TTY `exec`.
- **Tool Sandbox & Approvals**: `os.path.realpath()` workspace containment; protected paths (`.agents/hooks*`, `.agents/mcp_config.json`, `.git/hooks/*`, `~/.buddhi/*`) always `high_risk`; approval bypasses bound strictly to `(turn_id, tool_call_id, args_hash)` via `approval/respond` (never literal `"CONFIRMED"` strings); Windows Job Objects / POSIX process groups for timeout cleanup; non-TTY auto-deny (`exit 1`).
- **Desktop CSP & Zero Egress**: `connect-src 'self' ipc: http://ipc.localhost http://127.0.0.1:7420 ws://127.0.0.1:7420` (`withGlobalTauri: false`, `:8080` excluded, zero remote fonts/CDNs/telemetry).

### 4. Angular 22 WebUI (`web-ui/`), Textual TUI (`src/buddhi/tui/`) & Accessibility Strategy
- **Visual System**: Replicates `buddhi-ai`'s `LkSidebarProvider` + collapsible `LkSidebar` + `LkSidebarInset`, `Geist` / `Geist Mono` / `Source Serif 4` bundled via `@fontsource/*`, and `angular.lk` primitives across `11` lazy-loaded views (`/chat`, `/history`, `/models`, `/customizations`, `/goals`, `/workflows`, `/automations`, `/approvals`, `/usage`, `/settings`, `/system-info`).
- **WCAG 2.2 AA Contrast Remediation (programmatically verified via `check_contrast`)**:
  - Preserve `--primary` (`oklch(0.6397 0.1720 36.4421)` / `#e05d38`) for borders, focus rings, and icons (`3.03:1` light / `4.29:1` dark PASS `>= 3:1`).
  - Remediate 4 raw `buddhi-ai` AA text contrast gaps in `DESIGN.md` & `styles.css`:
    1. `--primary` button text (`#ffffff` on `#e05d38` = `3.63:1` FAIL) -> set `--primary-foreground: oklch(0.14 0 0)` (`5.79:1` PASS) or darkened `--primary-button: oklch(0.54 0.17 36.44)` for white text (document choice in `A11Y-DECISIONS.md`).
    2. `--destructive` button surface (`#ffffff` on `#ef4444` = `3.76:1` FAIL) -> darken to `oklch(0.55 0.21 25.33)`.
    3. Light `--muted-foreground` (`4.04:1` on `#e8ebed` FAIL) -> darken to `oklch(0.49 0.023 264.36)` (`>= 4.5:1`).
    4. Never use raw `--primary` (`#e05d38`) for small text; define `--primary-text` verified `>= 4.5:1` in light and dark modes.
- **Textual TUI**: Registers `buddhi-dark` (`#1c2433` bg / `#2a3040` surface / `#e5e5e5` text / `#e05d38` accent) and `buddhi-light` (`#e8ebed` bg / `#ffffff` surface / `#333333` text / `#e05d38` accent) matching `DESIGN.md`, with non-blocking `MarkdownStream`, `@file` & `/` completion, keyboard bindings (`Ctrl+K`, `Ctrl+T`, `Ctrl+N`, `Ctrl+S`, `Ctrl+I`, `Esc`), and focus-trapped `ApprovalScreen`.
- **A11Y Strategy (Standard AA Profile)**:
  - Skip link `<a href="#main-content" class="skip-link">`, semantic landmarks (`<nav>`, `<main tabindex="-1">`, `<aside>`), `aria-current="page"`, Angular `TitleStrategy` + focus-on-nav, native `<button>` via `LkButton`, `>= 24x24px` targets (`44x44px` advised), `>= 2px` `--ring` focus rings.
  - `LkDialog` / `LkAlertDialog` with `@angular/cdk/a11y` `FocusTrap`, `Esc` dismiss, and focus restoration.
  - **Streaming live-region rule**: Never attach `aria-live` to token-streaming text; use `role="log"` + `aria-busy="true"` on active turn + standing `<div role="status" class="sr-only">` for state transitions (`"Generating response"`, `"Response ready"`, `"Approval required"`), plus keyboard-reachable **Stop generating** button. Actionable `LkToaster` notifications persist until dismissed (SC 2.2.1).
  - Honor `prefers-reduced-motion: reduce` in WebUI and reduced-motion/NO_COLOR in TUI.
  - Governance & gates: maintain `DESIGN.md`, `A11Y-DECISIONS.md`, `REPORT.md`; pass `buddhi scripts contrast`, `buddhi scripts verify-a11y`, and independent `fresh-context` subagent verification before release.

### 5. Packaging, Build-From-Source Desktop & OS Services
- **Python Wheel**: `pnpm --dir web-ui run build` -> bundle `web-ui/dist/web-ui/browser` into `buddhi/web_static/` via Hatch/uv build (`BUDDHI_WEB_DIST` -> `importlib.resources` -> dev fallback). Exclude `temp/`, `node_modules/`, `target/`.
- **Tauri v2 Desktop (`desktop/`)**: `tauri.conf.json` sets `beforeBuildCommand: "pnpm --dir ../web-ui run build"`, `frontendDist: "../../web-ui/dist/web-ui/browser"`, zero `externalBin`. `sidecar.rs` probes `GET /health` to attach or spawns `buddhi serve --host 127.0.0.1 --port 7420`, guards callbacks with `AtomicU64` generation counter, enforces `45s` startup handshake / `35s` shutdown grace + process-tree cleanup, and exposes `sidecar_status` / `sidecar_restart` / `get_daemon_session`.
- **OS Services (`buddhi service`)**: User-scoped manifests embedding `sys.executable -m buddhi serve --host 127.0.0.1 --port 7420` for Windows Task Scheduler (`schtasks /XML`), macOS `launchd` (`~/Library/LaunchAgents/ai.buddhi.daemon.plist`), and Linux `systemd --user` (`~/.config/systemd/user/buddhi-daemon.service`).

### 6. Testing & Verification Strategy
- **L0 Static Gates**: `ruff`, `mypy`, `cargo clippy`, `tests/static/test_hygiene.py` (zero `deepcode`/`~/.deepcode`/`temp/deepcode`), `buddhi scripts verify-a11y`, `buddhi scripts contrast --design-md DESIGN.md`.
- **L1 Unit / State Machines**: `/goal` state machine & guards, `.agents/` parser & digest trust, WS queue/drain state, Angular signals/ARIA (`vitest`), Rust sidecar state machine + `AtomicU64` generation guard (`cargo test`).
- **L2 Component & Protocol Integration**: Real FastAPI daemon + SQLite WAL + mocked OpenAI-compat SSE `litert-lm` server (`1013` backpressure, `event/replay`, `-32000` drain, `#ticket=` auth, GPU→CPU fallback), Textual `Pilot` headless UI tests, Angular `TestBed` component tests, Rust sidecar attach/spawn/shutdown against loopback mock server. All fixtures isolate `HOME`/`BUDDHI_HOME` to `tmp_path` and inject short boundary timers.
- **L3 Build & Smoke**: `buddhi exec --json` subprocess contract (`0`/`1`/`130`, non-TTY auto-deny), `pnpm --dir web-ui build`, `cargo tauri build --debug --no-bundle`, and optional `@pytest.mark.live_llm` Gemma 4 E4B smoke.

---

## Project Structure

### Documentation (this feature)

```text
.buddhi/specs/001-adapt-deepcode-agentic/
├── spec.md                  # Feature specification (/specify)
├── plan.md                  # This implementation plan (/spec-plan)
└── tasks.md                 # Actionable task list (/spec-tasks — next step)
```

### Source Code (repository root)

```text
AGENTS.md                            # Concise repo commands & workflow guide (create in Phase 0)
DESIGN.md                            # Two-layer OKLCH + TUI hex token contract (create in Phase 0)
A11Y-DECISIONS.md                    # WCAG 2.2 AA design decisions (create in Phase 0)
REPORT.md                            # A11Y release verification evidence (updated on UI delivery)
pyproject.toml                       # uv project (Python >=3.12), script: buddhi, buddhi-mcp

src/buddhi/
├── __init__.py
├── config.py                        # Pydantic v2 settings, ~/.buddhi/ paths, daemon.state.json
├── cli/
│   ├── app.py                       # Root Typer CLI (default -> Textual TUI)
│   ├── daemon_cmds.py               # serve, service, web, desktop, doctor, init
│   ├── exec_cmds.py                 # exec (--json, --json-result, --transcript, --detach), loop
│   ├── model_cmds.py                # model list|pull|describe|delete|use|status
│   ├── ext_cmds.py                  # skill, plugin, hooks, mcp, approval, session
│   ├── automation_cmds.py           # workflow, schedule, automation
│   └── meta_cmds.py                 # schema, exit-codes
├── app_server/
│   ├── server.py                    # FastAPI + uvicorn (127.0.0.1:7420), Host/Origin middleware, static WebUI
│   ├── stdio.py                     # Stdio JSON-RPC 2.0 (1 MiB cap)
│   ├── protocol.py                  # JSON-RPC 2.0 envelopes & error codes
│   ├── dispatcher.py                # Method router, 8 normal / 4 slow pools, drain gate
│   ├── ws_hub.py                    # 32-client cap, 30s/2s heartbeat, 1024/8MiB outbox -> 1013
│   ├── auth.py                      # One-time #ticket= -> origin-bound sessionToken
│   └── handlers/                    # lifecycle, thread, goal, approval, model, extensions, workspace, automation
├── core/
│   ├── container.py                 # Service wiring & graceful shutdown
│   ├── event_bus.py                 # SQLite durable events + live-only item.delta fan-out
│   ├── agent_runner.py              # Turn loop, tool calls, 70% token compaction
│   ├── approvals.py                 # Risk tiers, (turn_id, call_id, args_hash) binding, non-TTY auto-deny
│   ├── goal_engine.py               # /goal state machine, tiered verifier, stall/rejection/staleness guards
│   ├── workflow_service.py          # Paper2Code multi-stage pipeline
│   ├── scheduler_service.py         # Cron/interval/once automation scheduler
│   ├── headless.py                  # exec runner & NDJSON/Result JSON output
│   └── tools/                       # registry, filesystem, terminal (Job Object/pgid), git, mcp_bridge
├── runtime/
│   ├── litert_manager.py            # litert-lm serve --config ~/.buddhi/litert-lm-config.json, GPU->CPU fallback
│   ├── litert_client.py             # httpx SSE client for /v1/chat/completions & /v1/models
│   └── tokenizer.py                 # Token budget & 70% context-pressure alerts
├── agents_loader/
│   ├── discovery.py                 # Builtin -> ~/.agents/ -> workspace .agents/ + AGENTS.md
│   ├── parsers.py                   # Skills, rules, agents, memory frontmatter parsers
│   ├── hooks.py                     # Canonical SHA-256 bundle trust gate & sandboxed hook runner
│   ├── mcp_config.py                # Local stdio MCP loader (rejects remote OAuth)
│   └── watcher.py                   # 250ms debounced reload -> skills.changed / mcp.changed
├── storage/
│   ├── db.py                        # SQLite WAL single-writer + bounded read pool
│   ├── repositories.py              # Typed Pydantic v2 repositories + retention pruning
│   └── migrations/                  # 0001_initial.sql (STRICT tables + indexes)
├── service/                         # OS service installers (windows_task.py, launchd.py, systemd_user.py)
├── tui/
│   ├── app.py                       # Textual BuddhiTuiApp
│   ├── themes.py                    # buddhi-dark & buddhi-light (synced to DESIGN.md)
│   ├── styles/app.tcss
│   ├── rpc_bridge.py                # Loopback WS JSON-RPC client + event/replay
│   ├── screens/                     # main_screen, approval_modal, session_modal, inspector_modal
│   └── widgets/                     # message_log, composer (@file, /slash), status_bar, tool_card
├── builtin_agents/                  # Default system skills & rules
└── mcp_server/                      # buddhi-mcp stdio server

web-ui/                              # Angular 22 + pnpm + Tailwind v4 + angular.lk
├── package.json
├── angular.json                     # Browser output -> dist/web-ui/browser
├── postcss.config.mjs
└── src/
    ├── index.html                   # Zero external URLs
    ├── styles.css                   # OKLCH light/dark tokens + AA remediations + prefers-reduced-motion
    └── app/
        ├── app.ts / app.html / app.config.ts / app.routes.ts
        ├── core/                    # auth/ticket-auth, rpc/rpc-client, state/{theme,a11y-announcer,workspace-store}
        ├── components/              # ui/ (angular.lk primitives), shell/, mode-toggle/, approval-dialog/
        └── features/                # chat, history, models, customizations, goals, workflows, automations,
                                     # approvals, usage, settings, system-info

desktop/                             # Tauri v2 build-from-source shell
├── package.json
└── src-tauri/
    ├── Cargo.toml                   # Zero telemetry/updater crates
    ├── tauri.conf.json              # beforeBuildCommand: pnpm --dir ../web-ui run build, loopback-only CSP
    ├── capabilities/default.json    # Minimal IPC commands only
    └── src/
        ├── lib.rs                   # Tauri commands (sidecar_status, sidecar_restart, get_daemon_session)
        └── sidecar.rs               # Attach-or-spawn, AtomicU64 generation guard, 45s/35s lifecycle

tests/
├── static/                          # Hygiene (zero deepcode), tauri.conf.json CSP checks
├── unit/                            # /goal state machine, .agents/ parsers, risk evaluator, OS manifests
├── integration/                     # FastAPI RPC/WS/1013/drain, SQLite WAL, LiteRT-LM mock, workflows, exec CLI
└── tui/                             # Headless Textual Pilot tests
```

**Structure Decision**: Multi-package monorepo with Python (`src/buddhi/`), Angular 22 (`web-ui/`), and Tauri v2 (`desktop/`) sharing one canonical JSON-RPC 2.0 contract and one two-layer design token system (`DESIGN.md`). Compiled WebUI assets are embedded into the Python wheel (`buddhi/web_static/`) and referenced directly by Tauri (`frontendDist`) so both `buddhi web` and `buddhi desktop` build from a single frontend source.

---

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
| :--- | :--- | :--- |
| **3-runtime monorepo (Python + Angular 22 + Rust/Tauri)** | Spec requires Textual TUI, Angular 22 + `angular.lk` WebUI matching `buddhi-ai`, and build-from-source Tauri v2 Desktop sharing one local agentic service. | Single-stack UI cannot satisfy both Angular 22 `angular.lk` parity and native Tauri v2 build-from-source requirements. |
| **Dedicated SQLite single-writer + read-only pool** | Daemon runs `8` normal + `4` slow executors plus scheduled automations concurrently. | Direct per-request read-write connections trigger `SQLITE_BUSY` write-upgrade failures under streaming + replay load. |
| **Isolated `~/.buddhi/litert-lm-config.json` wrapper** | Verified `litert-lm serve` reads backend/speculative-decoding from `--config FILE`, not inline flags. | Mutating user `~/.litert-lm/config.json` would clobber user settings and break automatic GPU→CPU fallback. |
