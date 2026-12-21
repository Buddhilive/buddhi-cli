# Implementation Plan: Multi-Surface Clients (TUI, Web UI, Tauri v2 Desktop)

**Branch**: `019-multi-surface-clients` (active git branch: `v2`) | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `.buddhi/specs/019-multi-surface-clients/spec.md`

---

## Summary

Implement Phase 4 of `.buddhi/migration-guide.md` by delivering three thin client surfaces over the existing Phase 3 loopback JSON-RPC 2.0 daemon (`http://127.0.0.1:7420`, `ws://127.0.0.1:7420/ws`) with zero duplicated SQLite, context-paging, or `/goal` logic:

1. **Daemon Seam Hardening (Prerequisite)**: Fix loopback origin prefix-matching bypass in `src/buddhi/daemon/server.py`, add `CORSMiddleware` supporting `http://localhost:*`, `http://127.0.0.1:*`, `tauri://localhost`, and `http://tauri.localhost` (Windows Tauri v2), wire `shutdown_requested` to `uvicorn.Server.should_exit`, expose `active_tokens`/`active_session_id` in `daemon.health`, add empty-query browse + `include_superseded` lineage support in `graph.query` / `memory.search`, and emit a final `task.stream` event on `escalated`.
2. **Terminal UI (`src/buddhi/tui/`, `buddhi tui`) — P1 MVP**: Textual + `websockets` split-pane thin client with live `used / 8000` context meter (`>= 5600` warning, `>= 7600` flush), phase-grouped streaming log, verification badge footer, `/goal` input bar, auto-reconnect, and graceful exit code `1` when `[tui]` extras are absent.
3. **Angular 22 Web UI (`web-ui/`) — P2 & P3**: Adopt the `oklch` light/dark palette (`--primary: oklch(0.6397 0.1720 36.4421)`), Geist / Geist Mono / Source Serif 4 fonts, `angular.lk` Vega primitives, and collapsible `lk-sidebar-provider` / `lk-sidebar-inset` / header layout from `C:\DevDojo\Buddhi\buddhi-ai-vibe\buddhi-ai`—bound strictly to the local `buddhi-cli` daemon. Codify tokens in `DESIGN.md` (`/design-md`) first, then build Signal-based RPC + Tauri bridge services, Dashboard, Memory & Graph Explorer, and Task Trace View under WCAG 2.2 AA.
4. **Tauri v2 Desktop App (`desktop/`) — P4**: Build-from-source Rust shell wrapping `web-ui/dist/web-ui/browser`, managing `buddhi daemon start --port 7420` via `sidecar.rs` (attach-if-healthy, 45s health poll, `AtomicU64` generation guard, `sidecar:*` events, graceful `shutdown` + kill fallback), with strict loopback CSP.

---

## Technical Context

**Language/Version**: Python >= 3.10 (TUI & daemon), TypeScript ~6.0 / Angular 22.3 (Web UI), Rust edition 2021 / Tauri v2 (Desktop)

**Primary Dependencies**:
- Python: `textual`, `websockets` (already in `pyproject.toml` `[tui]` extra), `fastapi`, `uvicorn`, `typer`, `rich`
- Web UI: `@angular/*` 22.3, Tailwind CSS v4, `@lucide/angular`, `class-variance-authority`, `clsx`, `tailwind-merge`, `@buddhilive/cli` + additions: `@angular/cdk` (`^22.3`), `@fontsource/geist`, `@fontsource/geist-mono`, `@fontsource/source-serif-4` (self-hosted offline fonts; Tauri event bridge uses guarded `window.__TAURI_INTERNALS__` or `@tauri-apps/api`)
- Desktop: `tauri = "2"`, `serde = { version = "1", features = ["derive"] }`, `serde_json = "1"` (loopback HTTP via `std::net::TcpStream`, zero `reqwest`/`tokio` bloat)

**Storage**: Read/write exclusively via daemon RPC (`core.db` owned by Phase 2/3 daemon); Web UI persists theme preference (`light|dark|system`) in `localStorage` only.

**Testing**: `pytest` (with Textual headless `app.run_test()` pilot & `FastAPI TestClient`), `ruff`, `mypy`, Vitest (`npm --prefix web-ui test`), ESLint + Prettier (`npm --prefix web-ui run lint`), `buddhi scripts contrast`, `buddhi scripts verify-a11y web-ui --src src`, `cargo test` + `cargo check`.

**Target Platform**: Cross-platform local developer workstations (Windows primary, macOS, Linux).

**Project Type**: Multi-surface local-first CLI + Web UI + Desktop app monorepo.

**Performance Goals**:
- TUI & Web UI stream `task.stream` frames live with zero blocking on main UI thread.
- Desktop window paints immediately on launch while sidecar starts asynchronously (`STARTUP_TIMEOUT = 45s`, `250ms` health poll).
- Desktop graceful shutdown completes in `< 3s` once `uvicorn.Server.should_exit` is wired.

**Constraints**:
- Strictly loopback-only (`127.0.0.1` / `localhost`); zero external network requests or telemetry.
- Zero runtime imports, build dependencies, or verbatim copies from `temp/deepcode` or `C:\DevDojo\Buddhi\buddhi-ai-vibe\buddhi-ai`.
- Standard WCAG 2.2 AA compliance (`>= 4.5:1` normal text, `>= 3.0:1` UI/focus contrast, full keyboard operability).
- No `[innerHTML]` or `DomSanitizer.bypassSecurityTrust*` in Angular; Rich markup escaped (`markup=False`) in TUI.

**Scale/Scope**: 3 client surfaces, 3 primary Web UI routes (`/`, `/explorer`, `/tasks`), 9 daemon RPC methods, 1 Tauri sidecar manager.

---

## AGENTS.md & DESIGN.md Compliance Check

*GATE: Verified before implementation; re-verify after `/design-md` and before `/verify`.*

- [x] **AGENTS.md commands adhered to**: `uv sync`, `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/ tests/`, plus `npm --prefix web-ui run build|lint|test`, `cargo check|test`, and `buddhi scripts verify-a11y web-ui --src src`.
- [x] **Grounded in OKF docs & code graph**: Refreshed `.buddhi/graphs/tree-graph.db` and `.buddhi/docs-plan.json`; inspected `server.py`, `protocol.py`, `session_manager.py`, `web-ui/`, `desktop/`, and `docs/deepcode-audit.md`.
- [x] **Architectural constraints respected**: Shared daemon truth (FR-015), loopback-only binding, zero `temp/deepcode` coupling, clean-room `buddhi-ai` theme adaptation.
- [ ] **DESIGN.md prerequisite gate (FR-005)**: `DESIGN.md` does not yet exist in repository root. **Action**: Run `/design-md` as the first Web UI task (before implementing feature views) to codify the light/dark `oklch` tokens and verify every contrast pair via `buddhi scripts contrast --profile standard`.
- [x] **Approved dependency additions**: `@angular/cdk` + `@fontsource/{geist,geist-mono,source-serif-4}` in `web-ui/package.json` (offline self-hosted fonts required by Tauri `default-src 'self'` CSP); `serde` + `serde_json` in `desktop/src-tauri/Cargo.toml`.

---

## Architectural Lenses & System-Design Decisions

### 1. Lens Evaluation
- **Fewest-slices**: Deliver in 4 vertical slices aligned to spec priorities:
  1. Daemon seam hardening + `buddhi tui` (P1 MVP — zero Node/Rust required).
  2. `DESIGN.md` + `web-ui` theme/shell/RPC + Dashboard (P2).
  3. `web-ui` Memory & Graph Explorer + Task Trace View (P3).
  4. `desktop` Tauri v2 `sidecar.rs` + CSP + build-from-source verification (P4).
- **Risk-first**: De-risk the 3 cross-surface blockers upfront:
  1. **CORS & Origin security**: Fix `_is_allowed_origin()` prefix-matching vulnerability (`http://localhost.evil.com`), whitelist `http://tauri.localhost`, and add `CORSMiddleware` before building Angular RPC calls.
  2. **Graceful daemon shutdown**: Wire `session_manager.shutdown_requested` to `uvicorn.Server.should_exit = True` so desktop shutdown doesn't stall until force-kill.
  3. **WCAG 2.2 AA contrast on brand orange**: Resolve `--primary: oklch(0.6397 0.1720 36.4421)` text contrast in `DESIGN.md` before writing UI components.
- **Seam-quality**: All business logic remains in `src/buddhi/core/` and `src/buddhi/daemon/`. Clients speak strictly JSON-RPC 2.0 over HTTP/WS. Tauri desktop communicates via loopback HTTP/WS (`127.0.0.1:7420`), and `docs/deepcode-audit.md` §4 is annotated to reflect this superseding transport.

### 2. Nontrivial System-Design Trade-Offs

| Decision | Chosen Option | Alternative Rejected | Rationale |
| --- | --- | --- | --- |
| Desktop loopback HTTP probe (`sidecar.rs`) | `std::net::TcpStream` HTTP/1.1 client (`GET /health`, `POST /rpc`) | `reqwest` + `tokio` + TLS | Zero async/TLS crate bloat, fast `cargo check`/`build`, immune to system HTTP proxy env vars on `127.0.0.1`. |
| Brand orange (`oklch(0.6397 0.1720 36.4421)`) text contrast | Keep brand orange `--primary` fill and use dark ink `--primary-foreground` (`oklch(0.145 0 0)`, ~5.7:1 PASS) — verify with `buddhi scripts contrast` | Keep white text on raw `0.6397` orange (~3.45:1 FAIL AA) | Preserves exact visual identity from `buddhi-ai-vibe/buddhi-ai` while strictly passing WCAG 2.2 AA `4.5:1` for normal text. |
| Web UI fonts under strict Tauri CSP | Self-host `@fontsource/geist`, `@fontsource/geist-mono`, `@fontsource/source-serif-4` | Google Fonts CDN | Keeps `default-src 'self'` CSP intact and works 100% offline. |

---

## Accessibility Strategy (Standard WCAG 2.2 AA)

- **Compliance Profile**: **Standard (AA)** (WCAG 2.2 AA / EN 301 549), continuing `web-ui/A11Y-DECISIONS.md` Decision 1.
- **Contrast Floors**: Measure every light and dark fg/bg pair via `buddhi scripts contrast --profile standard` (`>= 4.5:1` normal text, `>= 3.0:1` UI/icons/focus rings) and record in `DESIGN.md`. Specifically verify `--primary` / `--primary-foreground`, `--muted-foreground` on `--background`/`--card`/`--sidebar`, and status badges (`Pending`, `Running`, `Passed`, `Escalated`, 70% Warning, 95% Flush).
- **Landmarks & Navigation**: Skip link (`<a class="skip-link" href="#main-content">`) first in tab order; `<header>`, collapsible `<nav aria-label="Primary">` (`<ul>/<li>`, `aria-current="page"`), `<nav aria-label="Breadcrumb">`, `<main id="main-content" tabindex="-1">` with a single `<h1>` per route, and route `TitleStrategy` + focus handoff on navigation.
- **Interactive Patterns (WAI-ARIA APG)**:
  - Explorer uses APG Tabs (`role="tablist"`, `role="tab"`, `role="tabpanel"`, `ArrowLeft`/`ArrowRight` roving tabindex).
  - Node & task lists use semantic `<table>` (`<caption>`, `<th scope="col">`) with `<button>` selection triggers (never clickable `<div>` or `<tr>`).
  - Mobile sidebar sheet uses focus trap + `Escape` close + focus restoration to trigger.
  - Status badges and context gauge encode state via **Color + Icon + Text** (never color alone).
- **Live Regions & Motion**: Standing `role="status"` region for loading/connection updates; `role="alert"` (never stacked with `aria-live`) for Daemon-Disconnected banner; loading skeletons set `aria-busy="true"` on container, `aria-hidden="true"` on shapes, and honor `prefers-reduced-motion`.
- **Governance & Release Gate**:
  1. Author `DESIGN.md` via `/design-md`.
  2. Update `web-ui/A11Y-DECISIONS.md` (superseding Decision 2 placeholder palette).
  3. Run `buddhi scripts verify-a11y web-ui --src src` (0 blocking violations) and record results in `web-ui/REPORT.md`.
  4. Verify with an unprimed `fresh-context` subagent before final delivery.

---

## Security Guardrails

1. **Daemon (`src/buddhi/daemon/server.py`)**:
   - Replace `_is_allowed_origin()` `startswith` check with strict regex `^(https?://(localhost|127\.0\.0\.1|tauri\.localhost)(:\d+)?|tauri://localhost)$`.
   - Attach `CORSMiddleware` with that exact `allow_origin_regex`, `allow_methods=["GET", "POST", "OPTIONS"]`, `allow_headers=["Content-Type", "Accept"]`, `allow_credentials=False`.
   - Keep `_is_allowed_host()` DNS-rebinding guard and `LOOPBACK_HOSTS` bind enforcement.
2. **Web UI (`web-ui/`)**:
   - Bind all daemon-sourced strings (`last_diff`, `last_error_summary`, `log_line`, `memory_notes`, `graph_nodes`) via Angular `{{ interpolation }}` / `[textContent]` only. Zero `[innerHTML]` or `DomSanitizer.bypassSecurityTrust*`.
   - Scroll-bound `<pre><code>` containers (`overflow-x-auto`, `max-h-*`) for large diffs/logs.
3. **TUI (`src/buddhi/tui/`)**:
   - Enforce loopback-only `--host`; render untrusted `log_line` / error strings with `markup=False` or `rich.markup.escape`.
4. **Desktop (`desktop/src-tauri/`)**:
   - Spawn sidecar directly via `Command::new("buddhi").args([...])` (never `cmd /C` or `sh -c`).
   - CSP: `default-src 'self'; connect-src 'self' ipc: http://ipc.localhost http://127.0.0.1:7420 ws://127.0.0.1:7420; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'`.
   - Capabilities: keep least-privilege `core:default` on `main` window only; no `tauri-plugin-shell`/`fs`/`http`.

---

## Project Structure

### Documentation (this feature)

```text
.buddhi/specs/019-multi-surface-clients/
├── spec.md              # Feature specification (completed)
├── plan.md              # This file (/spec-plan output)
└── tasks.md             # Created next by /spec-tasks
```

### Source Code (repository root)

```text
DESIGN.md                                    # Created via /design-md (light/dark oklch tokens + contrast matrix)
docs/deepcode-audit.md                       # Annotate §4: loopback HTTP/WS supersedes stdio framing

src/buddhi/
├── cli.py                                   # Register `buddhi tui`
├── commands/
│   └── tui.py                               # `buddhi tui [--host] [--port]`, graceful missing `[tui]` exit 1
├── core/
│   ├── tool_attention.py                    # Empty-query browse support in ToolVectorStore.search()
│   └── memory_engine.py                     # Empty-query browse + include_superseded + superseded_by metadata
├── daemon/
│   ├── server.py                            # Strict origin regex, CORSMiddleware, uvicorn should_exit wiring
│   ├── session_manager.py                   # active_tokens/active_session_id in daemon.health; include_superseded
│   └── goal_loop.py                         # Emit final `task.stream` (verify) on `escalated`
└── tui/
    ├── __init__.py
    ├── ws_client.py                         # DaemonWSClient (JSON-RPC 2.0 text frames, backoff reconnect)
    └── app.py                               # BuddhiTUIApp (8K meter, phase log, verify badge, /goal input)

web-ui/
├── package.json                             # Add @angular/cdk, @fontsource/{geist,geist-mono,source-serif-4}
├── A11Y-DECISIONS.md                        # Update Decision 2 with DESIGN.md tokens & --primary resolution
├── REPORT.md                                # Record verify-a11y gate output
└── src/
    ├── styles.css                           # oklch light/dark tokens + self-hosted fonts + @theme inline
    └── app/
        ├── app.ts / app.html / app.routes.ts / app.config.ts
        ├── core/
        │   ├── rpc/
        │   │   ├── rpc.types.ts
        │   │   ├── daemon-rpc.service.ts
        │   │   ├── daemon-rpc.service.spec.ts
        │   │   └── tauri-bridge.service.ts
        │   └── theme/
        │       ├── theme.service.ts
        │       └── theme.service.spec.ts
        ├── components/ui/                   # angular.lk Vega primitives (sidebar, button, badge, card, input, tabs, separator, skeleton, breadcrumb, progress)
        ├── layout/shell/
        │   └── shell.component.{ts,html,css}
        └── features/
            ├── dashboard/                   # Health card, LiteRT-LM badge, 8K gauge, active MCP delegations
            ├── explorer/                    # APG Tabs: Graph Explorer (nodes/edges) + A-MEM Memory Browser
            └── tasks/                       # Task Trace list, status badges, diff preview, verification logs

desktop/
├── package.json                             # Verify dev/build/check scripts
└── src-tauri/
    ├── Cargo.toml                           # Add serde, serde_json
    ├── tauri.conf.json                      # Update CSP connect-src/style-src/font-src
    ├── capabilities/default.json            # Keep least-privilege core:default
    └── src/
        ├── main.rs
        ├── lib.rs                           # Register SidecarManager, sidecar_status/restart commands, Exit hook
        └── sidecar.rs                       # State machine, AtomicU64 guard, TcpStream health/shutdown, unit tests

tests/
├── daemon/
│   └── test_daemon_cors_and_browse.py       # CORS preflight, http://tauri.localhost, empty-query browse, active_tokens
└── tui/
    ├── conftest.py                          # requires_tui marker
    ├── test_ws_client.py                    # Close codes 1000/1001/1013, backoff, text-only framing
    ├── test_tui_app.py                      # Textual run_test() pilot: 8K meter thresholds, phases, badge, /goal
    └── test_tui_cli.py                      # Missing [tui] extra -> exit code 1 + uv sync --extra tui hint
```

**Structure Decision**: Extends the existing monorepo layout (`src/buddhi/`, `web-ui/`, `desktop/`, `tests/`) established in Phase 1 without introducing new top-level packages or duplicating backend state.

---

## Verification Matrix

| Surface | Verification Command | What It Proves |
| --- | --- | --- |
| Python TUI & Daemon | `uv run pytest tests/tui/ tests/daemon/` | WS close codes, 8K meter thresholds (`5600`/`7600`), phase grouping, CORS preflight, empty-query browse, missing-extra exit 1 |
| Full Python Regression | `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy src/ tests/` | Zero regressions across all existing suites and strict typing |
| Web UI Unit Tests | `npm --prefix web-ui test` | RPC signal state machine, retry, ThemeService, Dashboard, Explorer, Task Trace, explicit UI states |
| Web UI Lint & Build | `npm --prefix web-ui run lint && npm --prefix web-ui run build` | ESLint/Prettier hygiene and production bundle (`web-ui/dist/web-ui/browser`) |
| Contrast & A11Y Gate | `uv run buddhi scripts contrast <fg> <bg>` + `uv run buddhi scripts verify-a11y web-ui --src src` | WCAG 2.2 AA contrast ratios (`DESIGN.md`) and 0 blocking static A11Y findings |
| Desktop Rust | `cargo test --manifest-path desktop/src-tauri/Cargo.toml && cargo check --manifest-path desktop/src-tauri/Cargo.toml` | `sidecar.rs` attach/spawn/timeout/shutdown unit tests and clean Rust compilation |
| Clean-Room Hygiene | `grep -rn "temp/deepcode" src/ web-ui/ desktop/` | Zero references to `temp/deepcode` |

---

## Complexity Tracking

No `AGENTS.md` compliance violations. Minimal daemon seam refinements (`server.py`, `session_manager.py`, `goal_loop.py`, `tool_attention.py`, `memory_engine.py`) are strictly additive/security-hardening and keep all existing Phase 2/3 contracts backward-compatible.
