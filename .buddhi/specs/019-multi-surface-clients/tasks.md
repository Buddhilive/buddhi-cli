---
description: "Task list for Phase 4: Multi-Surface Clients (TUI, Web UI, Tauri v2 Desktop)"
---

# Tasks: Multi-Surface Clients (TUI, Web UI, Tauri v2 Desktop)

**Input**: Design documents from `.buddhi/specs/019-multi-surface-clients/`
**Prerequisites**: [spec.md](spec.md), [plan.md](plan.md)
**Format**: `[ID] [P?] [Story?] Description`
- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks in the same phase)
- **[Story]**: User story identifier (`[US1]`, `[US2]`, `[US3]`, `[US4]`)

---

## Phase 1: Setup (Shared Infrastructure & Dependencies)

**Purpose**: Ensure dependencies and `DESIGN.md` prerequisite are in place before feature work starts.

- [ ] T001 Install/verify Python `[tui]` optional extras (`textual`, `websockets`) via `uv sync --extra tui` (and keep `pyproject.toml` extras intact)
- [ ] T002 [P] Add `@angular/cdk` (`^22.3`), `@fontsource/geist`, `@fontsource/geist-mono`, and `@fontsource/source-serif-4` to `web-ui/package.json` and install dependencies
- [ ] T003 [P] Add `serde = { version = "1", features = ["derive"] }` and `serde_json = "1"` to `desktop/src-tauri/Cargo.toml`
- [ ] T004 [P] Create `DESIGN.md` (via `/design-md`) codifying `buddhi-ai-vibe/buddhi-ai` `oklch` light/dark tokens (`--primary: oklch(0.6397 0.1720 36.4421)` with dark `--primary-foreground` for AA contrast), Geist/Geist Mono/Source Serif 4 typography, and measured `buddhi scripts contrast --profile standard` matrix
- [ ] T005 Update `web-ui/A11Y-DECISIONS.md` to supersede Decision 2 placeholder palette with `DESIGN.md` tokens, documenting the `--primary` foreground choice, SPA focus handoff, and live-region strategy (depends on T004)

---

## Phase 2: Foundational (Daemon Seam Hardening — Blocking Prerequisites)

**Purpose**: Harden loopback CORS/Origin security, wire graceful shutdown, and expose browse/lineage/token fields needed by all three clients.

- [ ] T006 Write daemon seam contract tests in `tests/daemon/test_daemon_cors_and_browse.py` covering CORS `OPTIONS` preflight, `http://tauri.localhost` origin, prefix-spoof rejection (`http://localhost.evil.com`), empty-query browse for `graph.query`/`memory.search`, `include_superseded` lineage, `active_tokens` in `daemon.health`, and final `task.stream` on `escalated`
- [ ] T007 [P] Update `src/buddhi/core/tool_attention.py` so `ToolVectorStore.search()` supports empty-query browse ordered by `updated_at DESC, name ASC LIMIT ?` while honoring `kind` filter
- [ ] T008 [P] Update `src/buddhi/core/memory_engine.py` so `MemoryEngine.recall()` supports empty-query browse, optional `include_superseded=False`, and includes `superseded_by`, `created_at`, and `updated_at` in metadata
- [ ] T009 Update `src/buddhi/daemon/server.py` to replace `_is_allowed_origin()` `startswith` check with strict regex `^(https?://(localhost|127\.0\.0\.1|tauri\.localhost)(:\d+)?|tauri://localhost)$`, attach FastAPI `CORSMiddleware` (`GET`, `POST`, `OPTIONS`, `allow_credentials=False`), and wire `session_manager.shutdown_requested` to `uvicorn.Server.should_exit = True`
- [ ] T010 [P] Update `src/buddhi/daemon/session_manager.py` to include `active_tokens` and `active_session_id` in `_health_sync()` and forward `include_superseded` in `memory.search`
- [ ] T011 [P] Update `src/buddhi/daemon/goal_loop.py` to emit a final `task.stream` (`verify` phase) event when a task transitions to `escalated`
- [ ] T012 Run `uv run pytest tests/daemon/test_daemon_cors_and_browse.py` and confirm all foundational daemon seam checks pass

**Checkpoint**: Daemon foundation ready — US1 (TUI), US2/US3 (Web UI), and US4 (Desktop) can now proceed.

---

## Phase 3: User Story 1 — Terminal UI Thin Client (Priority: P1) MVP

**Goal**: Deliver `buddhi tui` as a standalone Textual split-pane client over `ws://127.0.0.1:7420/ws` with live 8K context meter, phase-grouped streaming log, verification badge, `/goal` input, and auto-reconnect.

**Independent Test**: Run `uv run pytest tests/tui/` covering close codes (`1000`/`1001`/`1013`), text-only frames, 8K meter thresholds (`<5600`, `>=5600`, `>=7600`), phase grouping, verification badge transitions, disconnected banner, `/goal` submit, and missing-`[tui]`-extra exit code `1`.

### Tests for User Story 1

- [ ] T013 [P] [US1] Create `tests/tui/conftest.py` with `requires_tui` skip marker mirroring `tests/daemon/conftest.py`
- [ ] T014 [P] [US1] Write `tests/tui/test_ws_client.py` testing `DaemonWSClient` text-only framing, `1000` stop vs `1001`/`1013`/network backoff reconnect, `session.create` handshake, and `task.stream`/`server.warning` dispatch
- [ ] T015 [P] [US1] Write `tests/tui/test_tui_app.py` with Textual `app.run_test()` pilot verifying 8K meter thresholds (`5599`, `5600`, `7599`, `7600`, `8000`), phase grouping (`context`/`reason`/`tool`/`verify`), verification badge transitions, disconnected banner, and `/goal` submission
- [ ] T016 [P] [US1] Write `tests/tui/test_tui_cli.py` asserting `buddhi tui` exits with code `1` and prints `uv sync --extra tui` when `textual`/`websockets` import fails

### Implementation for User Story 1

- [ ] T017 [P] [US1] Implement `DaemonWSClient` in `src/buddhi/tui/ws_client.py` (UTF-8 text JSON-RPC 2.0 frames, correlation futures, exponential backoff `0.5s`–`15s`, notification/state callbacks)
- [ ] T018 [US1] Implement `BuddhiTUIApp`, `parse_goal_input()`, context meter header (`5600` warn / `7600` flush), disconnected banner, phase-grouped streaming log (`markup=False`), task metadata pane, `/goal` input bar, and verification badge footer in `src/buddhi/tui/app.py` (depends on T017)
- [ ] T019 [US1] Implement `tui_cmd` (`--host`, `--port`, loopback enforcement, lazy import guard with `uv sync --extra tui` hint) in `src/buddhi/commands/tui.py` and register `buddhi tui` in `src/buddhi/cli.py`
- [ ] T020 [US1] Run `uv run pytest tests/tui/` and confirm US1 passes independently

**Checkpoint**: US1 MVP complete and independently verified.

---

## Phase 4: User Story 2 — Angular 22 Web UI Shell, Theming & Dashboard (Priority: P2)

**Goal**: Deliver the `buddhi-ai-vibe/buddhi-ai`-styled Angular 22 shell (`oklch` light/dark theme, Geist fonts, `angular.lk` Vega collapsible sidebar + header), shared signal-based RPC + Tauri bridge services, and Dashboard view under WCAG 2.2 AA.

**Independent Test**: Run `npm --prefix web-ui test`, `npm --prefix web-ui run lint`, and `npm --prefix web-ui run build` verifying theme toggle, shell landmarks, keyboard navigation, RPC signal state machine + retry, and Dashboard states.

### Tests for User Story 2

- [ ] T021 [P] [US2] Write `web-ui/src/app/core/rpc/daemon-rpc.service.spec.ts` testing `loading`/`connected`/`disconnected`/`error` transitions, `retry()`, `task.stream` / `server.warning` signal updates, and WS close codes (`1000` stop vs `1001`/`1013` reconnect)
- [ ] T022 [P] [US2] Write `web-ui/src/app/core/theme/theme.service.spec.ts` testing `light`/`dark`/`system` toggle, `.dark` class update, and `localStorage` persistence
- [ ] T023 [P] [US2] Write `web-ui/src/app/features/dashboard/dashboard.component.spec.ts` testing daemon health card, LiteRT-LM readiness badge, 8K gauge thresholds, active MCP delegations, loading skeleton, empty state, and disconnected retry CTA

### Implementation for User Story 2

- [ ] T024 [US2] Update `web-ui/src/styles.css` with `DESIGN.md` `oklch` light/dark variables, `@custom-variant dark`, `@theme inline`, and self-hosted `@fontsource/geist`, `@fontsource/geist-mono`, and `@fontsource/source-serif-4` imports (remove Phase 1 `--shell-*` overrides)
- [ ] T025 [P] [US2] Create `web-ui/src/app/core/rpc/rpc.types.ts` mirroring daemon JSON-RPC envelopes, `DaemonHealth`, `TaskRun`, `TaskStreamEvent`, `ServerWarningEvent`, `GraphNode`, `GraphEdge`, `MemoryNote`, and `ConnectionState`
- [ ] T026 [US2] Implement signal-based `DaemonRpcService` in `web-ui/src/app/core/rpc/daemon-rpc.service.ts` (HTTP `/health` & `/rpc`, native WS `/ws` text-only, `contextPressure` computed signal, backoff reconnect, `retry()`, typed RPC methods)
- [ ] T027 [P] [US2] Implement runtime-guarded `TauriBridgeService` in `web-ui/src/app/core/rpc/tauri-bridge.service.ts` listening for `sidecar:starting`, `sidecar:ready`, and `sidecar:error` when `__TAURI_INTERNALS__` is present
- [ ] T028 [P] [US2] Implement signal-based `ThemeService` in `web-ui/src/app/core/theme/theme.service.ts` (`light` | `dark` | `system`, `matchMedia`, `localStorage`)
- [ ] T029 [P] [US2] Scaffold/add `angular.lk` Vega UI primitives under `web-ui/src/app/components/ui/` (`sidebar`, `button`, `badge`, `card`, `input`, `tabs`, `separator`, `skeleton`, `breadcrumb`, `progress`)
- [ ] T030 [US2] Implement `ShellComponent` (`web-ui/src/app/layout/shell/shell.component.{ts,html,css}`) with skip link, collapsible `lk-sidebar-provider`, `<nav aria-label="Primary">`, header (trigger, breadcrumb, connection pill, mode toggle), standing `role="status"` live region, `role="alert"` disconnected banner with `Retry` button, and `<main id="main-content">`
- [ ] T031 [US2] Implement `DashboardComponent` (`web-ui/src/app/features/dashboard/`) with daemon health card, LiteRT-LM Gemma 4 E4B readiness badge, 8K context gauge (color + icon + text), active MCP delegations list, and explicit Loading/Connected/Disconnected/Empty states
- [ ] T032 [US2] Wire `web-ui/src/app/app.ts`, `app.routes.ts` (lazy routes `/`, `/explorer`, `/tasks`, route `TitleStrategy`, focus handoff on `NavigationEnd`), and extend `web-ui/src/app/app.spec.ts` for landmarks, sidebar toggle, mode toggle, and `aria-live` region
- [ ] T033 [US2] Run `npm --prefix web-ui test`, `npm --prefix web-ui run lint`, and `npm --prefix web-ui run build` and verify US2 passes independently

**Checkpoint**: Web UI shell, theming, RPC layer, and Dashboard working and verified.

---

## Phase 5: User Story 3 — Memory & Graph Explorer and Task Trace View (Priority: P3)

**Goal**: Deliver the Explorer (`/explorer` with APG-tabbed Graph & A-MEM Memory views) and Task Trace View (`/tasks` with status badges, attempt counter, diff preview, and verification logs), all XSS-safe and WCAG 2.2 AA compliant.

**Independent Test**: Run `npm --prefix web-ui test` and `uv run buddhi scripts verify-a11y web-ui --src src` verifying filtering, edge inspection, superseded note lineage, diff/log rendering, and explicit Loading/Empty/Error/Escalated states.

### Tests for User Story 3

- [ ] T034 [P] [US3] Write `web-ui/src/app/features/explorer/explorer.component.spec.ts` testing APG tab switching, Graph search + `kind` filter, node selection displaying `graph_edges`, Memory `keywords`/`tags`/linked chips/`superseded_by` lineage, and Loading/Empty/Error states
- [ ] T035 [P] [US3] Write `web-ui/src/app/features/tasks/task-trace.component.spec.ts` testing status filter/badges (`Pending`/`Running`/`Passed`/`Escalated`), `attempts / max_attempts`, `last_diff` & `last_error_summary` rendering, and Loading/Empty/Escalated states

### Implementation for User Story 3

- [ ] T036 [P] [US3] Implement `ExplorerComponent` (`web-ui/src/app/features/explorer/`) with WAI-ARIA APG Tabs (`Graph` / `Memory`), semantic `<table>` (`<caption>`, `<th scope="col">`) + `<button>` selection for `graph_nodes` & `graph_edges`, and A-MEM `memory_notes` list with keywords, tags, linked-note chips, archival & superseded toggles, and XSS-safe interpolation only
- [ ] T037 [P] [US3] Implement `TaskTraceComponent` (`web-ui/src/app/features/tasks/`) with status filter, semantic `<table>` of `task_runs`, status badges (color + icon + text), attempt counter, phase-grouped live `task.stream` log, and bounded scrollable `<pre><code>` containers for `last_diff` and `last_error_summary`
- [ ] T038 [US3] Verify all Web UI routes pass `npm --prefix web-ui test`, `npm --prefix web-ui run lint`, `npm --prefix web-ui run build`, and `uv run buddhi scripts verify-a11y web-ui --src src` (0 blocking findings)

**Checkpoint**: Full Web UI (US2 + US3) complete and verified.

---

## Phase 6: User Story 4 — Tauri v2 Desktop App & Managed Sidecar (Priority: P4)

**Goal**: Package `web-ui/dist/web-ui/browser` in a build-from-source Tauri v2 desktop app managing the `buddhi daemon start --port 7420` sidecar with strict loopback CSP.

**Independent Test**: Run `cargo test --manifest-path desktop/src-tauri/Cargo.toml` and `cargo check --manifest-path desktop/src-tauri/Cargo.toml` verifying attach-if-healthy, spawn + poll, timeout -> error, generation guard, and graceful shutdown + kill fallback.

### Implementation & Tests for User Story 4

- [ ] T039 [P] [US4] Update `desktop/src-tauri/tauri.conf.json` CSP (`default-src 'self'; connect-src 'self' ipc: http://ipc.localhost http://127.0.0.1:7420 ws://127.0.0.1:7420; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'`) and verify `desktop/src-tauri/capabilities/default.json` remains least-privilege (`core:default` on `main`)
- [ ] T040 [US4] Implement `desktop/src-tauri/src/sidecar.rs` (`SidecarManager`, `SidecarPhase`, `AtomicU64` generation guard, `std::net::TcpStream` `GET /health` & `POST /rpc` `shutdown`, attach-if-healthy vs direct `Command::new("buddhi").args(...)` spawn with `CREATE_NO_WINDOW` on Windows, 45s poll, `sidecar:starting`/`ready`/`error` events, graceful shutdown + kill fallback) with `#[cfg(test)]` unit tests using ephemeral `TcpListener`
- [ ] T041 [US4] Wire `SidecarManager`, `sidecar_status` and `sidecar_restart` commands, background `.setup()` start, and `RunEvent::Exit` shutdown hook in `desktop/src-tauri/src/lib.rs`
- [ ] T042 [US4] Run `cargo test --manifest-path desktop/src-tauri/Cargo.toml` and `cargo check --manifest-path desktop/src-tauri/Cargo.toml` and verify US4 passes independently

**Checkpoint**: All four user stories (US1–US4) complete and independently verified.

---

## Phase 7: Polish, Governance & Final Verification

**Purpose**: Cross-cutting docs, A11Y governance record, clean-room hygiene, and full regression checks.

- [ ] T043 [P] Annotate `docs/deepcode-audit.md` §4 noting loopback HTTP/WS (`127.0.0.1:7420`) supersedes piped-stdio sidecar framing in Phase 4
- [ ] T044 [P] Record `buddhi scripts verify-a11y web-ui --src src` results in `web-ui/REPORT.md` and run an unprimed `fresh-context` A11Y verification check
- [ ] T045 Verify clean-room hygiene (`grep -rn "temp/deepcode" src/ web-ui/ desktop/` returns 0 matches) and zero `[innerHTML]`/`bypassSecurityTrust` calls in `web-ui/src/`
- [ ] T046 Run full Python regression suite (`uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy src/ tests/`) and record exit codes

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational Daemon Seams)** — BLOCKS user stories touching daemon CORS/browse/shutdown.
- **US1 (TUI — P1)**: Depends on Phase 1 (`T001`) + Phase 2 (`T011` recommended for `escalated` event). Independent of Node/Rust.
- **US2 (Web UI Shell & Dashboard — P2)**: Depends on Phase 1 (`T002`, `T004`, `T005`) + Phase 2 (`T009`, `T010`).
- **US3 (Web UI Explorer & Tasks — P3)**: Depends on US2 (`ShellComponent`, `DaemonRpcService`, `DESIGN.md` tokens) + Phase 2 (`T007`, `T008`, `T010`).
- **US4 (Tauri v2 Desktop — P4)**: Depends on Phase 1 (`T003`), Phase 2 (`T009` for graceful `uvicorn` exit), and built `web-ui/dist/web-ui/browser` from US2/US3 for full bundling (`cargo check`/`test` can run independently).
- **Phase 7 (Polish & Governance)**: Depends on US1–US4 completion.

## Parallel Opportunities

- Phase 1: `T002`, `T003`, `T004` can run in parallel.
- Phase 2: `T007`, `T008`, `T010`, `T011` touch separate files and can run in parallel after `T006`.
- US1: `T013`–`T016` tests and `T017` can run in parallel.
- US2: `T021`–`T023` tests, `T025`/`T027`/`T028`/`T029` modules can run in parallel.
- US3: `T034`/`T035` tests and `T036`/`T037` feature components can run in parallel.
- Phase 7: `T043` and `T044` can run in parallel.
