---
description: "Task list for Buddhi Agentic Platform (DeepCode migration with LiteRT-LM, Angular 22, Textual, and Tauri v2)"
---

# Tasks: Buddhi Agentic Platform (`001-adapt-deepcode-agentic`)

**Input**: Design documents from `.buddhi/specs/001-adapt-deepcode-agentic/` (`spec.md`, `plan.md`) and clean-room reference [deepcode-audit.md](file:///C:/DevDojo/Buddhi/buddhi-cli/docs/deepcode-audit.md).

**Organization**: Tasks are grouped by phase and user story (`US1` P1 MVP -> `US2` P2 -> `US3` P3 -> `US4` P4 -> `US5` P5) so each slice can be implemented, tested, and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (distinct files, no unresolved dependencies).
- **[Story]**: Maps task to its user story (`US1`, `US2`, `US3`, `US4`, `US5`).
- All paths are repository-relative and match `plan.md`.

## Path Conventions

- **Python Core / Daemon / CLI / TUI**: `src/buddhi/` and `tests/`
- **Angular 22 WebUI**: `web-ui/` (`dist/web-ui/browser` bundled to `src/buddhi/web_static/`)
- **Tauri v2 Desktop**: `desktop/src-tauri/`
- **Root Governance**: `AGENTS.md`, `DESIGN.md`, `A11Y-DECISIONS.md`, `REPORT.md`

---

## Phase 1: Setup (Project Initialization & Governance)

**Purpose**: Initialize repository manifests, linters, test scaffolding, and design/accessibility governance files before coding.

- [x] T001 Create Python package manifest `pyproject.toml` (`requires-python = ">=3.12"`, `uv_build`/`hatchling`, scripts `buddhi = "buddhi.cli.app:main"` and `buddhi-mcp = "buddhi.mcp_server.server:main"`, deps: `fastapi`, `uvicorn[standard]`, `httpx`, `pydantic>=2`, `typer`, `textual`, `pyyaml`, `croniter`, dev deps: `pytest`, `pytest-asyncio`, `ruff`, `mypy`) and initial `src/buddhi/__init__.py`
- [x] T002 [P] Create Angular 22 workspace in `web-ui/` (`web-ui/package.json` using `pnpm`, `web-ui/angular.json` outputting to `dist/web-ui/browser`, `web-ui/postcss.config.mjs`, `web-ui/tsconfig.json`, `web-ui/vitest.config.ts`) with `@angular/core ^22.3`, `@angular/cdk`, `@angular/router`, `tailwindcss ^4`, `@tailwindcss/postcss`, `class-variance-authority`, `clsx`, `tailwind-merge`, `@lucide/angular`, `@fontsource/geist`, `@fontsource/geist-mono`, `@fontsource/source-serif-4`, `marked`, `shiki`
- [x] T003 [P] Create Tauri v2 desktop workspace skeleton in `desktop/package.json`, `desktop/src-tauri/Cargo.toml` (zero telemetry/updater crates), `desktop/src-tauri/tauri.conf.json` (`beforeBuildCommand: "pnpm --dir ../web-ui run build"`, `frontendDist: "../../web-ui/dist/web-ui/browser"`, zero `externalBin`, loopback-only CSP excluding `:8080`), and `desktop/src-tauri/capabilities/default.json`
- [x] T004 [P] Create root governance docs: `AGENTS.md` (~12 lines covering `uv`, `pnpm`, `cargo`, and test commands), `DESIGN.md` (two-layer OKLCH WebUI + sRGB hex Textual TUI token contract with WCAG 2.2 AA remediated `--primary-foreground`, `--destructive`, light `--muted-foreground`, and `--primary-text`), `A11Y-DECISIONS.md`, and `REPORT.md`
- [x] T005 [P] Add static hygiene and CSP contract test in `tests/static/test_hygiene.py` asserting zero `deepcode` / `~/.deepcode` / `temp/deepcode` runtime references across `src/`, `web-ui/src/`, and `desktop/src-tauri/src/` and validating `desktop/src-tauri/tauri.conf.json` CSP and paths
- [x] T006 [P] Configure shared pytest fixtures in `tests/conftest.py` (scratch `HOME`/`USERPROFILE`/`BUDDHI_HOME` via `tmp_path`, injected short timer/timeout seams, deterministic process-tree teardown)

**Checkpoint**: Toolchains (`uv`, `pnpm`, `cargo`), governance docs, and L0 static test harness exist.

---

## Phase 2: Foundational (Blocking Core Infrastructure)

**Purpose**: Database schema, configuration, protocol envelopes, and security middleware that MUST exist before any user story runs.

**⚠️ CRITICAL**: No user story slice (`US1`–`US5`) can begin until this phase is complete.

- [x] T007 Implement Pydantic v2 settings and `~/.buddhi/` runtime path management in `src/buddhi/config.py` (defaults: daemon `127.0.0.1:7420`, LiteRT-LM `127.0.0.1:8080`, Gemma 4 E4B `litert-community/gemma-4-E4B-it-litert-lm`, strict loopback validation rejecting `0.0.0.0`/`::`, `daemon.state.json` writer with `0600`/user-only DACL, token log redaction helper)
- [x] T008 [P] Create initial forward-only SQLite migration `src/buddhi/storage/migrations/0001_initial.sql` with `STRICT` tables (`schema_migrations`, `projects`, `model_configs`, `threads`, `goals`, `turns`, `turn_items`, `goal_verdicts`, `approvals`, `events` with `CHECK (method != 'item.delta')`, `workflow_runs`, `workflow_stages`, `automations`, `automation_runs`) and partial/unique indexes per `plan.md`
- [x] T009 Implement SQLite WAL connection manager and migration runner in `src/buddhi/storage/db.py` (`WAL`, `foreign_keys=ON`, `synchronous=NORMAL`, `busy_timeout=5000`, `auto_vacuum=INCREMENTAL`, SHA-256 migration checksum verification, pre-migration `conn.backup()` retaining latest `3` backups, `1` serialized writer with `BEGIN IMMEDIATE` + `4-8` read-only pool, idle retention pruning + `64 KiB` output spill to `~/.buddhi/artifacts/`)
- [x] T010 [P] Implement typed Pydantic v2 repositories in `src/buddhi/storage/repositories.py` for projects, model configs, threads, turns, turn items, goals, verdicts, approvals, durable events (`event/replay` with `gap_detected`), workflow runs/stages, and automations/runs
- [x] T011 [P] Implement canonical JSON-RPC 2.0 envelopes, error codes (`-32000 SERVICE_DRAINING`, `-32601`, `-32602`, `SIDECAR_STOPPED`), and streaming notification types in `src/buddhi/app_server/protocol.py`
- [x] T012 [P] Implement loopback `Host` (`421 Misdirected Request`) / `Origin` (`403 Forbidden`, no `ACA-Origin: *`, no cookies) validator and one-time `#ticket=<token>` -> origin-scoped `sessionToken` auth store in `src/buddhi/app_server/auth.py` (SHA-256 hashed tickets, `60s` TTL, max `16` pending, constant-time `hmac.compare_digest`, WS subprotocol `buddhi.rpc` / `buddhi.session.<token>`)
- [x] T013 [P] Create `src/buddhi/core/event_bus.py` fanning out live-only `item.delta`/`terminal.output` in memory and persisting durable events atomically via `src/buddhi/storage/repositories.py`

**Checkpoint**: Foundational config, SQLite WAL storage, JSON-RPC envelopes, loopback auth, and event bus are ready for US1.

---

## Phase 3: User Story 1 — Local AI Runtime & Core `buddhi` Agentic Service (Priority: P1) 🎯 MVP

**Goal**: Deliver the working end-to-end local coding agent loop: LiteRT-LM CLI wrapper (Gemma 4 E4B), canonical `.agents/` discovery with digest-gated hook trust, JSON-RPC 2.0 daemon (`HTTP/WS` + `stdio`) with clean-room backpressure/drain semantics, sandboxed tools + approval gates, and `buddhi init`/`serve`/`doctor`/`model`/`exec`.

**Independent Test**: Run `buddhi serve`, confirm health and `.agents/` discovery with `buddhi doctor`, and run `buddhi exec "Summarize this repository" --json-result` against a workspace with `.agents/skills/` and `.agents/rules/`. Verify exit code `0`, valid JSON result, and zero outbound cloud API calls.

### Tests for User Story 1 (Write First — Fail Before Implementing) ⚠️

- [x] T014 [P] [US1] Write SQLite WAL concurrency, migration checksum, `event/replay` gap detection, and `item.delta` exclusion tests in `tests/integration/test_storage_wal.py`
- [x] T015 [P] [US1] Write LiteRT-LM wrapper tests (mocked OpenAI-compat HTTP/SSE server, missing binary error, `--config` generation, GPU→CPU fallback emitting `server.warning`, orphan cleanup) in `tests/integration/test_litert_runtime.py`
- [x] T016 [P] [US1] Write FastAPI JSON-RPC 2.0, WS framing (`1003` binary reject, `30s`/`2s` heartbeat, `>32` client cap, `1013` overflow + `event/replay`), dual `8`/`4` pool isolation, drain mode (`-32000 SERVICE_DRAINING`), and omitted cloud RPC (`-32601`) tests in `tests/integration/test_ws_transport.py`
- [x] T017 [P] [US1] Write `#ticket=` single-use exchange, `Host`/`Origin` rejection (`421`/`403`), and WS subprotocol auth (`1008` on expiry/revocation) tests in `tests/integration/test_web_auth.py`
- [x] T018 [P] [US1] Write `.agents/` discovery precedence, malformed YAML/JSON fault tolerance, hook SHA-256 bundle trust gate (blocks untrusted/modified scripts), and live `skills.changed`/`mcp.changed` reload tests in `tests/integration/test_agents_discovery.py`
- [x] T019 [P] [US1] Write headless `buddhi exec` CLI contract tests (`--transcript`, `--json` NDJSON, `--json-result` schema, `--detach`, exit codes `0`/`1`/`130`, non-TTY approval auto-deny) in `tests/integration/test_cli_exec.py`

### Implementation for User Story 1

- [x] T020 [US1] Implement `LiteRTManager` in `src/buddhi/runtime/litert_manager.py` (renders isolated `~/.buddhi/litert-lm-config.json`, manages `litert-lm serve --config ... --host 127.0.0.1 --port 8080`, polls `GET /v1/models`, GPU→CPU fallback with `server.warning` `LITERT_GPU_FALLBACK`, wraps `litert-lm list|import|describe|delete`, process-tree cleanup)
- [x] T021 [P] [US1] Implement `LiteRTClient` (`httpx.AsyncClient` SSE streaming + tool call parsing for `/v1/chat/completions` and `/v1/models`) in `src/buddhi/runtime/litert_client.py` and token budget estimator (`8000` default, `70%` pressure alert) in `src/buddhi/runtime/tokenizer.py`
- [x] T022 [P] [US1] Implement `.agents/` parsers (`skills/*/SKILL.md`, `rules/*.md`, `AGENTS.md`, `agents/*.md`, `memory/`) in `src/buddhi/agents_loader/parsers.py`, precedence resolver (builtin -> `~/.agents/` -> workspace `.agents/`) in `src/buddhi/agents_loader/discovery.py`, and local-stdio-only loader in `src/buddhi/agents_loader/mcp_config.py`
- [x] T023 [US1] Implement canonical SHA-256 bundle trust gate and hardened hook runner (no `shell=True`, `realpath()` containment, `30s` cap, secret stripping) in `src/buddhi/agents_loader/hooks.py` and `250ms` debounced file watcher in `src/buddhi/agents_loader/watcher.py` (depends on T022)
- [x] T024 [P] [US1] Seed minimal default builtin system skills/rules in `src/buddhi/builtin_agents/` (no `deepcode` references)
- [x] T025 [US1] Implement `ApprovalService` (deterministic risk tiers `read_only`/`mutating_workspace`/`high_risk`/`hard_deny`, `(turn_id, tool_call_id, args_hash)` binding, protected-path gating, non-TTY auto-deny) in `src/buddhi/core/approvals.py`
- [x] T026 [US1] Implement sandboxed local tools (`src/buddhi/core/tools/registry.py`, `filesystem.py`, `terminal.py` with Windows Job Object / POSIX `pgid` cleanup, `git.py`, `mcp_bridge.py`) respecting `ApprovalService` and `realpath()` workspace bounds
- [x] T027 [US1] Implement `AgentRunner` (system prompt assembly with `.agents/` rules/skills, streaming LiteRT-LM tool-call loop, `70%` context compaction) in `src/buddhi/core/agent_runner.py` and service container wiring in `src/buddhi/core/container.py` (depends on T020, T021, T023, T025, T026)
- [x] T028 [US1] Implement `ws_hub.py` (`32`-client cap, `30s`/`2s` heartbeat, `1024`-frame/`8 MiB` outbox -> close `1013`, `32`-frame/`4 MiB` inbox, binary -> `1003`) in `src/buddhi/app_server/ws_hub.py` and dual-pool `dispatcher.py` (`8` normal / `4` slow semaphores, drain-mode gate) in `src/buddhi/app_server/dispatcher.py`
- [x] T029 [US1] Implement RPC handlers in `src/buddhi/app_server/handlers/` (`lifecycle.py`, `thread.py`, `approval.py`, `model.py`, `extensions.py`, `workspace.py`), FastAPI server (`GET /health`, `POST /rpc`, `WS /ws`, `POST /auth/exchange`, static WebUI mount) in `src/buddhi/app_server/server.py`, and `1 MiB`-capped stdio transport in `src/buddhi/app_server/stdio.py`
- [x] T030 [US1] Implement headless `exec` runner in `src/buddhi/core/headless.py` and Typer CLI commands (`src/buddhi/cli/app.py`, `daemon_cmds.py` for `init`/`serve`/`doctor`, `model_cmds.py`, `ext_cmds.py`, `exec_cmds.py`, `meta_cmds.py` for `schema`/`exit-codes`) plus `src/buddhi/mcp_server/server.py`

**Checkpoint**: US1 MVP works standalone — run `uv run pytest tests/static/ tests/integration/test_storage_wal.py tests/integration/test_litert_runtime.py tests/integration/test_ws_transport.py tests/integration/test_web_auth.py tests/integration/test_agents_discovery.py tests/integration/test_cli_exec.py` and smoke-test `buddhi doctor` / `buddhi exec --json-result`.

---

## Phase 4: User Story 2 — Textual TUI Surface with `buddhi-ai` Color Theme (Priority: P2)

**Goal**: Deliver the full-screen Textual TUI (`buddhi`, `buddhi tui`, `buddhi chat`) styled with `buddhi-ai`-aligned dark/light themes, incremental streaming markdown, `@file` / `/` completion, keyboard-operable approvals, and session switching.

**Independent Test**: Run `uv run pytest tests/tui/` using Textual `Pilot` headless tests against an in-process daemon verifying theme toggle, streaming responsiveness, `@file` expansion, inline approval keyboard actions, and thread resume.

### Tests for User Story 2 (Write First — Fail Before Implementing) ⚠️

- [x] T031 [P] [US2] Write headless Textual `Pilot` tests in `tests/tui/test_tui_app.py` covering theme toggle (`buddhi-dark`/`buddhi-light`), non-blocking streaming markdown, `@file` completion, inline approval keys (`1`/`a`, `2`/`s`, `3`/`d`/`Esc`), and session resume

### Implementation for User Story 2

- [x] T032 [P] [US2] Implement `BUDDHI_DARK` and `BUDDHI_LIGHT` Textual `Theme` definitions synced to `DESIGN.md` hex tokens in `src/buddhi/tui/themes.py` and Textual stylesheet in `src/buddhi/tui/styles/app.tcss` (high-contrast focus rings, reduced-motion / `NO_COLOR` support)
- [ ] T033 [P] [US2] Implement async loopback WebSocket RPC client with `event/replay` reconnect in `src/buddhi/tui/rpc_bridge.py`
- [ ] T034 [P] [US2] Build TUI widgets in `src/buddhi/tui/widgets/`: `message_log.py` (streaming Markdown + syntax highlight + `You:`/`Buddhi:` labels), `composer.py` (`@file` and `/slash` completion popovers), `status_bar.py` (model, GPU/CPU badge, token pressure, goal status), `tool_card.py` (collapsible tool/diff preview)
- [ ] T035 [US2] Build TUI screens in `src/buddhi/tui/screens/`: `main_screen.py`, `approval_modal.py` (focus-trapped `ModalScreen`), `session_modal.py`, `inspector_modal.py` (diff/terminal/`.agents/` viewer) and wire `BuddhiTuiApp` in `src/buddhi/tui/app.py` (`Ctrl+K`, `Ctrl+T`, `Ctrl+N`, `Ctrl+S`, `Ctrl+I`, `Esc`)
- [ ] T036 [US2] Wire `buddhi` default callback, `buddhi tui`, and `buddhi chat` in `src/buddhi/cli/app.py`

**Checkpoint**: US1 and US2 both work independently against the local `buddhi` daemon.

---

## Phase 5: User Story 3 — Angular 22 + `angular.lk` WebUI Surface (Priority: P3)

**Goal**: Build the Angular 22 + Tailwind v4 + `angular.lk` WebUI mirroring `buddhi-ai`'s collapsible sidebar layout and WCAG 2.2 AA remediated OKLCH color theme, served via `buddhi web` with one-time `#ticket=` auth and live WS updates.

**Independent Test**: Run `pnpm --dir web-ui test -- --run`, `pnpm --dir web-ui build`, `buddhi scripts contrast --css web-ui/src/styles.css`, and `buddhi scripts verify-a11y web-ui --src src`; open `buddhi web` to verify ticket exchange, theme switching, live `.agents/` updates, and inspector views.

### Tests for User Story 3 (Write First — Fail Before Implementing) ⚠️

- [ ] T037 [P] [US3] Write Vitest unit/component tests for `TicketAuthService` (hash strip + single exchange), `RpcClientService` (`1013` reconnect + `event/replay` + drain banner), and `ThemeService` (`light`/`dark`/`system`) in `web-ui/src/app/core/` (`*.spec.ts`)
- [ ] T038 [P] [US3] Write Vitest keyboard/ARIA tests (`web-ui/src/app/app.a11y.spec.ts`) verifying skip link, landmarks, `aria-current="page"`, focus-trapped `LkDialog` approvals, `role="log"` + standing `role="status"` streaming pattern (no `aria-live` on streaming tokens), icon-button labels, and `prefers-reduced-motion`

### Implementation for User Story 3

- [x] T039 [P] [US3] Author `web-ui/src/index.html` (`<html lang="en">`, zero external URLs) and `web-ui/src/styles.css` (bundled `@fontsource/{geist,geist-mono,source-serif-4}`, OKLCH light/dark tokens + AA remediations, `@theme inline`, `.lk-disclosure-panel`, `prefers-reduced-motion: reduce`, Shiki dark theme)
- [ ] T040 [P] [US3] Implement core WebUI services in `web-ui/src/app/core/`: `auth/ticket-auth.service.ts` (`sessionStorage`/memory only), `rpc/rpc.types.ts` (generated/synced from `buddhi schema`), `rpc/rpc-client.service.ts`, `state/theme.service.ts`, `state/a11y-announcer.service.ts`, `state/workspace-store.service.ts`
- [ ] T041 [P] [US3] Implement `angular.lk` UI primitives under `web-ui/src/app/components/ui/` (`sidebar`, `button`, `dialog`, `alert-dialog`, `dropdown-menu`, `sonner`/`LkToaster` with persistent actionable toasts, `tabs`, `card`, `badge`, `input`, `prompt-input`, `conversation`, `message`, `reasoning`, `chain-of-thought`, `command`, `sheet`, `collapsible`, `progress`, `skeleton`, `tooltip`, `separator`) backed by `@angular/cdk`
- [ ] T042 [US3] Implement `WorkspaceShellComponent` (`LkSidebarProvider` + `<nav aria-label="Primary navigation">` + `<main id="main-content" tabindex="-1">`), `ModeToggleComponent`, and global focus-trapped `ApprovalDialogComponent` under `web-ui/src/app/components/` plus `app.ts`/`app.html`/`app.config.ts` (skip link, `TitleStrategy`, focus-on-nav) and lazy routes in `web-ui/src/app/app.routes.ts`
- [ ] T043 [P] [US3] Implement Chat & Inspector feature (`web-ui/src/app/features/chat/`: message list with Shiki/marked, composer with `@file`/`/` completion, collapsible Diff/Terminal/Files inspector) and History (`web-ui/src/app/features/history/`)
- [ ] T044 [P] [US3] Implement Models (LiteRT-LM lifecycle & Gemma 4 E4B/E2B controls) in `web-ui/src/app/features/models/` and Customizations (`.agents/` skills, rules, hooks trust digests, agents, plugins, MCP) in `web-ui/src/app/features/customizations/`
- [ ] T045 [P] [US3] Implement Approvals (`web-ui/src/app/features/approvals/`), Usage (`web-ui/src/app/features/usage/`), Settings (`web-ui/src/app/features/settings/`), and System Info (`web-ui/src/app/features/system-info/` including desktop sidecar recovery banner)
- [ ] T046 [US3] Implement `buddhi web` CLI launcher in `src/buddhi/cli/daemon_cmds.py` (ensures daemon is running, issues one-time ticket, opens `http://127.0.0.1:<port>/#ticket=<token>`) and static asset resolution (`BUDDHI_WEB_DIST` -> packaged `buddhi/web_static` -> `web-ui/dist/web-ui/browser`) in `src/buddhi/app_server/server.py`
- [ ] T047 [US3] Run WebUI A11Y verification gates: `buddhi scripts contrast --css web-ui/src/styles.css --page-bg "#e8ebed"`, `--page-bg "#1c2433"`, and `buddhi scripts verify-a11y web-ui --src src`; resolve any CRITICAL/HIGH findings

**Checkpoint**: `buddhi web` serves the complete Angular 22 + `angular.lk` workspace with verified WCAG 2.2 AA contrast and static checks.

---

## Phase 6: User Story 4 — Build-From-Source Tauri v2 Desktop App & OS Services (Priority: P4)

**Goal**: Wrap the Angular 22 WebUI in a build-from-source Tauri v2 native shell with generation-guarded daemon attach-or-spawn lifecycle, strict loopback CSP, and user-scoped OS service installers (`buddhi service`).

**Independent Test**: Run `cargo test --manifest-path desktop/src-tauri/Cargo.toml`, `cargo tauri build --debug --no-bundle`, and verify cold-start attach/spawn (`<45s`), crash recovery banner, and clean window-close shutdown (`<35s`, zero orphaned processes).

### Tests for User Story 4 (Write First — Fail Before Implementing) ⚠️

- [x] T048 [P] [US4] Write Rust sidecar state-machine tests in `desktop/src-tauri/src/sidecar.rs` (`#[cfg(test)]`) covering `stopped->starting->ready->stopping->stopped`/`crashed`, `AtomicU64` stale-generation drop, attach-to-healthy-daemon without spawning, startup timeout kill, and graceful `shutdown` + `SIDECAR_STOPPED` erroring
- [x] T049 [P] [US4] Write unit tests for Windows Task Scheduler XML, macOS `launchd` plist, and Linux `systemd --user` unit generation in `tests/unit/test_service_manifests.py` (absolute executable path, `--host 127.0.0.1`, `~/.buddhi/logs/` paths)

### Implementation for User Story 4

- [ ] T050 [US4] Implement `SidecarManager` in `desktop/src-tauri/src/sidecar.rs` (probes `GET http://127.0.0.1:7420/health` to attach or spawns `buddhi serve --host 127.0.0.1 --port 7420`, `AtomicU64` generation guard, `45s` `initialize` readiness handshake, `35s` shutdown grace + process-tree kill covering child `litert-lm`, `sidecar://state-changed` event)
- [ ] T051 [US4] Implement Tauri IPC commands (`sidecar_status`, `sidecar_restart`, `get_daemon_session`, workspace folder picker) and `RunEvent::ExitRequested` teardown in `desktop/src-tauri/src/lib.rs` and `desktop/src-tauri/src/main.rs` (`withGlobalTauri: false`)
- [ ] T052 [P] [US4] Implement cross-platform OS service installers in `src/buddhi/service/` (`base.py`, `windows_task.py`, `launchd.py`, `systemd_user.py`) and wire `buddhi service install|start|stop|status|uninstall` + `buddhi desktop` launcher in `src/buddhi/cli/daemon_cmds.py`

**Checkpoint**: Tauri v2 Desktop builds cleanly from source, attaches/spawns the local daemon with zero orphans, and OS services install user-scoped manifests cleanly.

---

## Phase 7: User Story 5 — Autonomous `/goal` Loop, Paper2Code Workflows & Scheduled Automations (Priority: P5)

**Goal**: Deliver full DeepCode orchestration parity across Core/Daemon, CLI, TUI, WebUI, and Desktop: verification-gated `/goal` loops, Paper2Code multi-stage pipelines, and recurring cron/interval automations.

**Independent Test**: Run `uv run pytest tests/unit/test_goal_machine.py tests/integration/test_goal_runner.py tests/integration/test_workflows_automations.py`; verify deterministic `passed`/`escalated` termination, Paper2Code stage streaming, and automation persistence across CLI and WebUI.

### Tests for User Story 5 (Write First — Fail Before Implementing) ⚠️

- [x] T053 [P] [US5] Write `/goal` state-machine unit tests in `tests/unit/test_goal_machine.py` (all transitions, `settle()`, hold cap `3`, premature self-block guard `<3` turns, stall cap `3`, rejection cap `10`, `impossible=true`, stale `expected_objective` verdict discard, two-step proposed check confirmation)
- [ ] T054 [P] [US5] Write `/goal` runner integration tests in `tests/integration/test_goal_runner.py` (tiered pipeline: rule -> RTK-compressed `verify_cmd` -> optional reviewer, fail-closed exception, unavailable verifier -> `escalated` without incrementing rejections)
- [ ] T055 [P] [US5] Write Paper2Code workflow & scheduled automation integration tests in `tests/integration/test_workflows_automations.py` (stage notifications, cron/interval trigger, SQLite run history, non-interactive approval enforcement)

### Implementation for User Story 5

- [ ] T056 [US5] Implement `GoalEngine` and turn-scoped `GoalRuntimeContext` (`get_goal`, `update_goal`, `propose_goal_checks`) in `src/buddhi/core/goal_engine.py` and RPC handlers in `src/buddhi/app_server/handlers/goal.py`
- [ ] T057 [P] [US5] Implement Paper2Code `WorkflowService` (`ingest_spec -> plan_architecture -> extract_components -> generate_code -> verify`) in `src/buddhi/core/workflow_service.py` and `SchedulerService` (cron/interval/once asyncio loop) in `src/buddhi/core/scheduler_service.py`
- [ ] T058 [US5] Implement RPC handlers in `src/buddhi/app_server/handlers/automation.py` (`workflow/*`, `schedule/*`, `automation/*`), register them in `src/buddhi/app_server/dispatcher.py` (slow pool for runs/verify), and wire CLI commands (`buddhi loop`, `buddhi workflow`, `buddhi schedule`, `buddhi automation`) in `src/buddhi/cli/exec_cmds.py` and `src/buddhi/cli/automation_cmds.py`
- [ ] T059 [P] [US5] Add `/goal`, `/workflow`, and `/schedule` slash commands and goal-state inspector panel in `src/buddhi/tui/widgets/composer.py` and `src/buddhi/tui/screens/inspector_modal.py`
- [ ] T060 [P] [US5] Implement WebUI feature pages for Goals (`web-ui/src/app/features/goals/`), Paper2Code Workflows (`web-ui/src/app/features/workflows/`), and Scheduled Automations (`web-ui/src/app/features/automations/`) with full keyboard/ARIA parity

**Checkpoint**: Full DeepCode feature parity operates across CLI, TUI, WebUI, and Desktop against the single local LiteRT-LM runtime.

---

## Phase 8: Polish, Packaging & Final Verification

**Purpose**: Bundle compiled WebUI into Python wheel, harden CI/publish pipeline, complete independent A11Y verification, and validate all success criteria (`SC-001`–`SC-007`).

- [ ] T061 Configure Hatch/uv wheel packaging in `pyproject.toml` to bundle `web-ui/dist/web-ui/browser` into `buddhi/web_static/` and exclude `temp/`, `web-ui/node_modules/`, `web-ui/.angular/`, `desktop/src-tauri/target/`, and `desktop/src-tauri/gen/`
- [ ] T062 [P] Update `.github/workflows/publish.yml` to build `web-ui/` with `pnpm`, verify `index.html`, run `uv build`, and run L0–L2 verification gates (`ruff`, `mypy`, `pytest`, `vitest`, `cargo clippy`, `cargo test`)
- [ ] T063 [P] Run `fresh-context` independent subagent A11Y verification reproducing `buddhi scripts verify-a11y` and `buddhi scripts contrast` across light and dark modes; record evidence and manual keyboard/screen-reader checklist in `REPORT.md` and `A11Y-DECISIONS.md`
- [ ] T064 Verify wheel build integrity (`uv build`), clean-room hygiene (`tests/static/test_hygiene.py`), zero-cloud-egress audit, and end-to-end `SC-001`–`SC-007` acceptance walkthrough (plus optional `@pytest.mark.live_llm` Gemma 4 E4B smoke when hardware is available)

---

## Dependencies & Execution Order

### Phase Dependencies

1. **Phase 1: Setup (`T001`–`T006`)** -> No dependencies.
2. **Phase 2: Foundational (`T007`–`T013`)** -> Depends on Phase 1. **Blocks all user stories.**
3. **Phase 3: US1 P1 MVP (`T014`–`T030`)** -> Depends on Phase 2. Delivers standalone local daemon + LiteRT-LM + `.agents/` + `buddhi exec`.
4. **Phase 4: US2 P2 TUI (`T031`–`T036`)** -> Depends on Phase 2 (and US1 daemon for live end-to-end checks). Can run in parallel with US3 once US1 RPC contracts freeze.
5. **Phase 5: US3 P3 WebUI (`T037`–`T047`)** -> Depends on Phase 2 (and US1 RPC/auth endpoints). Can run in parallel with US2.
6. **Phase 6: US4 P4 Desktop & OS Services (`T048`–`T052`)** -> Depends on Phase 3 (daemon `/health` + `initialize`/`shutdown`) and Phase 5 (`web-ui/dist/web-ui/browser`).
7. **Phase 7: US5 P5 `/goal`, Workflows & Automations (`T053`–`T060`)** -> Depends on Phase 3 (`AgentRunner`, `dispatcher.py`, SQLite schema); UI tasks `T059`/`T060` depend on US2/US3 shells.
8. **Phase 8: Polish & Packaging (`T061`–`T064`)** -> Depends on all target user stories being complete.

### Parallel Opportunities

- **Setup**: `T002`, `T003`, `T004`, `T005`, `T006` run in parallel alongside/after `T001`.
- **Foundational**: `T008`, `T010`, `T011`, `T012`, `T013` run in parallel after `T007` (`T009` follows `T008`).
- **US1 Tests**: `T014`–`T019` can all be authored in parallel before implementation.
- **US2 & US3**: Can be implemented in parallel once US1's JSON-RPC 2.0 contract (`T028`–`T029`) stabilizes.
- **US5 UIs**: `T059` (TUI) and `T060` (WebUI) run in parallel once `T058` exposes the RPC handlers.

### Implementation Strategy

- **MVP First**: Complete Phases 1 -> 2 -> 3 (`T001`–`T030`), pause and validate `US1` independently (`buddhi doctor`, `buddhi exec --json-result`).
- **Incremental Multi-Surface Delivery**: Add `US2` (Textual TUI) -> `US3` (Angular 22 WebUI + A11Y gates) -> `US4` (Tauri v2 Desktop + OS services) -> `US5` (`/goal`, Paper2Code, Automations) -> Phase 8 (wheel packaging & release evidence).
