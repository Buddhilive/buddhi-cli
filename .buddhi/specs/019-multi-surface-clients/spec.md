# Feature Specification: Multi-Surface Clients (TUI, Web UI, Tauri v2 Desktop)

**Feature Branch**: `019-multi-surface-clients`
**Created**: 2026-12-21
**Status**: Draft
**Input**: Implement Phase 4 (Multi-Surface Clients (TUI, Web UI, Tauri v2 Desktop)) of `.buddhi/migration-guide.md`.

## Summary

Deliver three thin client surfaces over the existing Phase 3 loopback JSON-RPC 2.0 daemon (`http://127.0.0.1:7420`, `ws://127.0.0.1:7420/ws`) with zero duplicated business logic:

1. **Terminal UI (`src/buddhi/tui/`, `buddhi tui`)** built with Textual and `websockets`.
2. **Web UI (`web-ui/`)** built with Angular 22, Tailwind CSS v4, and `angular.lk` Vega primitives, matching the color theme, typography, light/dark mode toggle, and collapsible sidebar + header shell layout from `C:\DevDojo\Buddhi\buddhi-ai-vibe\buddhi-ai` while binding strictly to the `buddhi-cli` local daemon architecture.
3. **Desktop App (`desktop/`)** built from source with Tauri v2, wrapping `web-ui/dist/web-ui/browser` and managing the `buddhi daemon start --port 7420` sidecar lifecycle.

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Terminal UI Thin Client (Priority: P1)

As a developer working in the terminal, I want to run `buddhi tui` to connect to the local daemon, watch live `/goal` execution grouped by phase, monitor the 8,000-token context budget, and submit new `/goal` prompts without leaving the shell.

**Why this priority**: Standalone MVP slice requiring no Node.js or Rust toolchain. Proves end-to-end streaming over the Phase 3 WebSocket JSON-RPC daemon immediately.

**Independent Test**: Start the daemon (or connect to a mock WS server emitting `task.stream` and `server.warning`), launch `buddhi tui` (or run Textual headless pilot tests), submit a goal, and verify the context meter, phase-grouped log, warning highlight at `>= 5600` tokens, flush indicator at `>= 7600` tokens, and verification badge updates.

**Acceptance Scenarios**:

1. **Given** a healthy daemon on `127.0.0.1:7420`, **When** the user runs `buddhi tui`, **Then** the TUI connects to `ws://127.0.0.1:7420/ws`, creates/attaches a session via `session.create`, and renders the split-pane layout (context meter header, phase-grouped streaming log, verification badge footer, and `/goal` input box).
2. **Given** an active `/goal` task streaming `task.stream` notifications, **When** `token_usage` reaches `5600` (`70%`) or `7600` (`95%`), **Then** the context meter switches to a warning state at `>= 5600` and displays a flush indicator at `>= 7600`.
3. **Given** the daemon stops or is unreachable, **When** `buddhi tui` is running or starts, **Then** the TUI displays a daemon-disconnected banner and retries connection with backoff without crashing.
4. **Given** the optional `[tui]` extra (`textual`, `websockets`) is not installed, **When** the user runs `buddhi tui`, **Then** the CLI prints an actionable hint (`uv sync --extra tui`) and exits with code `1`.

---

### User Story 2 — Angular 22 Web UI Shell, Theming & Dashboard (Priority: P2)

As a developer using a browser, I want an Angular 22 workspace styled with the same color theme, Geist typography, light/dark toggle, and collapsible sidebar + header layout as `buddhi-ai-vibe/buddhi-ai`, showing live daemon health, LiteRT-LM Gemma 4 E4B readiness, active 8K context usage, and active Antigravity MCP delegations.

**Why this priority**: Establishes the shared RPC service, design tokens, accessibility contract, and primary landing view that all subsequent Web UI features and the Tauri v2 desktop app reuse.

**Independent Test**: Run `npm --prefix web-ui run build` and `npm --prefix web-ui test`, then open the app against a live or mocked daemon and verify theme toggling, sidebar collapse, responsive layout, daemon health card, LiteRT-LM badge, 8K gauge, and disconnected-banner retry flow.

**Acceptance Scenarios**:

1. **Given** a running daemon on `127.0.0.1:7420`, **When** the user opens the Web UI dashboard, **Then** it connects over HTTP/WS JSON-RPC, shows a `Connected` indicator, renders daemon health, LiteRT-LM Gemma 4 E4B readiness, active 8K context gauge, and active MCP delegation tasks.
2. **Given** the user toggles the color mode (`light` / `dark` / `system`), **When** the mode changes, **Then** the UI applies the `buddhi-ai-vibe/buddhi-ai` `oklch` light/dark palette tokens (`--background`, `--card`, `--primary: oklch(0.6397 0.1720 36.4421)`, `--sidebar`, `--border`, `--ring`) while maintaining WCAG 2.2 AA contrast.
3. **Given** the daemon is stopped or refuses connection, **When** the user opens the Web UI, **Then** a daemon-disconnected banner with a keyboard-operable `Retry` button appears instead of a blank screen or uncaught error.
4. **Given** keyboard-only navigation, **When** the user presses `Tab`, `Enter`, and `Escape`, **Then** the skip link, sidebar toggle, navigation links, mode toggle, and retry button are all reachable with visible focus rings.

---

### User Story 3 — Memory & Graph Explorer and Task Trace View (Priority: P3)

As a developer auditing agent behavior, I want to search `graph_nodes` by kind and inspect `graph_edges`, browse A-MEM `memory_notes` (including keywords, tags, linked note chips, and superseded lineage), and inspect `task_runs` with status badges, attempt counters, diff previews, and verification logs.

**Why this priority**: Gives developers visibility into the Phase 2 SQLite substrate and Phase 3 `/goal` verification artifacts without modifying core daemon logic.

**Independent Test**: Seed `core.db` with sample graph nodes, edges, linked/superseded memory notes, and task runs across `pending`/`running`/`passed`/`escalated` states; navigate to `/explorer` and `/tasks` in the Web UI and verify filtering, edge inspection, superseded lineage display, diff preview, and empty/error states.

**Acceptance Scenarios**:

1. **Given** populated `graph_nodes` and `graph_edges` returned by `graph.query`, **When** the user searches and filters by `kind` (`code_symbol`, `file`, `tool`, `skill`, `agent`, `workflow`), **Then** matching nodes render and selecting a node displays its connected edges.
2. **Given** A-MEM notes returned by `memory.search`, **When** the user browses notes, **Then** keywords, tags, linked note chips, and superseded lineage (`superseded_by`) are clearly displayed.
3. **Given** task runs returned by `task.list` and `task.get`, **When** the user selects a task, **Then** the view shows status badge (`Pending`, `Running`, `Passed`, `Escalated`), attempt counter (`attempts / max_attempts`), diff preview (`last_diff`), and verification log output (`last_error_summary`).
4. **Given** no matching records or a failed RPC call, **When** any view loads, **Then** it renders an explicit Loading skeleton, Empty state, or Error/Escalated state rather than stale or blank content.

---

### User Story 4 — Tauri v2 Desktop App & Managed Sidecar (Priority: P4)

As a developer who prefers a standalone desktop app, I want a build-from-source Tauri v2 wrapper that bundles the Angular 22 Web UI, starts (or reuses) `buddhi daemon start --port 7420`, surfaces lifecycle events to the UI, and stops the daemon cleanly on exit.

**Why this priority**: Packages the validated Web UI and daemon into a single native desktop experience without introducing any prebuilt third-party binaries or new backend logic.

**Independent Test**: Run `cargo check --manifest-path desktop/src-tauri/Cargo.toml` and `npm --prefix desktop run build` (from source). Verify sidecar lifecycle tests cover reusing an already-healthy daemon, spawning with a 45s health-poll timeout, emitting `sidecar:starting` / `sidecar:ready` / `sidecar:error`, and graceful `shutdown` + kill fallback.

**Acceptance Scenarios**:

1. **Given** no daemon is running on `127.0.0.1:7420`, **When** the desktop app starts, **Then** `sidecar.rs` spawns `buddhi daemon start --port 7420`, emits `sidecar:starting`, polls `GET http://127.0.0.1:7420/health` (45s startup timeout), and emits `sidecar:ready` once healthy.
2. **Given** a healthy daemon is already listening on `127.0.0.1:7420`, **When** the desktop app starts, **Then** `sidecar.rs` detects readiness without spawning a duplicate process and emits `sidecar:ready` (and does not kill the externally started daemon on exit).
3. **Given** the daemon fails to start or times out, **When** the startup deadline expires, **Then** `sidecar.rs` kills any child it spawned and emits `sidecar:error` so the Web UI shows an actionable error + retry state.
4. **Given** the desktop app spawned the daemon, **When** the user closes the window or exits the app, **Then** `sidecar.rs` sends JSON-RPC `shutdown` and falls back to killing the child process after a grace period.

---

### Edge Cases

- **Duplicate daemon launch**: Desktop app detects an existing healthy `http://127.0.0.1:7420/health` and attaches rather than failing on port collision.
- **WebSocket backpressure (`1013`) or daemon stopping (`1001`)**: Both TUI and Web UI reconnect with backoff; on normal shutdown (`1000`), clients stop reconnecting and show a disconnected state.
- **Binary WebSocket frame**: Clients send UTF-8 JSON text frames only (daemon rejects binary frames with close code `1003`).
- **Missing `[tui]` optional extras**: `buddhi tui` fails cleanly with exit code `1` and prints `uv sync --extra tui`.
- **Large diffs or verification logs**: Task Trace View scrolls within bounded containers and avoids breaking page layout or horizontal overflow on mobile/narrow viewports.
- **Context pressure thresholds**: Token meter transitions deterministically at `5600` (`70%` warning) and `7600` (`95%` flush) relative to `max_token_budget = 8000`.
- **Reference repo isolation**: Zero runtime imports, build dependencies, or code copying from `temp/deepcode` or `C:\DevDojo\Buddhi\buddhi-ai-vibe\buddhi-ai`.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (TUI Client)**: `src/buddhi/tui/ws_client.py` MUST connect to `ws://127.0.0.1:7420/ws` (configurable `--host`/`--port`), speak JSON-RPC 2.0 text frames, auto-reconnect with backoff on transient disconnect (`1001`/`1013`/network error), and surface connection state changes.
- **FR-002 (TUI Layout & Budget Meter)**: `src/buddhi/tui/app.py` MUST implement a Textual split-pane layout with a live `used / 8000` context meter header (warning highlight at `>= 5600`, flush indicator at `>= 7600`), phase-grouped streaming log (`context`, `reason`, `tool`, `verify`), verification badge footer (`PENDING`, `RUNNING`, `PASSED`, `ESCALATED`), active session ID, and `/goal` input box.
- **FR-003 (TUI CLI Registration)**: `src/buddhi/cli.py` MUST register `buddhi tui` via `src/buddhi/commands/tui.py`, printing `uv sync --extra tui` and exiting with code `1` when optional `[tui]` dependencies are missing.
- **FR-004 (Web UI Design System & Parity)**: `web-ui/` MUST adopt the color theme (`oklch` light/dark variables, orange primary `oklch(0.6397 0.1720 36.4421)`), typography (`Geist`, `Geist Mono`, `Source Serif 4`), `angular.lk` Vega primitives, and collapsible `lk-sidebar-provider` + `lk-sidebar-inset` + header (sidebar trigger, breadcrumb, mode toggle) layout modeled on `C:\DevDojo\Buddhi\buddhi-ai-vibe\buddhi-ai`, adapted strictly to the `buddhi-cli` daemon architecture (omitting in-browser WebLLM, IndexedDB chat DB, RAG workers, and PWA cloud/sponsor links).
- **FR-005 (DESIGN.md Prerequisite)**: A repository `DESIGN.md` codifying the Web UI light/dark tokens and measured contrast ratios MUST be created (via `/design-md`) before implementing the Phase 4 Web UI feature views.
- **FR-006 (Web UI RPC Service)**: `web-ui/src/app/core/rpc/` MUST provide a signal-based Angular 22 service handling HTTP `/health`, `/rpc`, and WebSocket `/ws` JSON-RPC 2.0 calls, reactive connection state (`loading`, `connected`, `disconnected`, `error`), live `task.stream` / `server.warning` ingestion, and manual retry.
- **FR-007 (Web UI Dashboard)**: `web-ui/src/app/features/dashboard/` MUST display daemon health, LiteRT-LM Gemma 4 E4B readiness badge, active 8K context gauge, and active Antigravity MCP delegations list.
- **FR-008 (Web UI Memory & Graph Explorer)**: `web-ui/src/app/features/explorer/` MUST provide searchable `graph_nodes` filtered by `kind` (`code_symbol`, `file`, `tool`, `skill`, `agent`, `workflow`) with `graph_edges` inspection, plus an A-MEM `memory_notes` browser displaying keywords, tags, linked note chips, and superseded lineage.
- **FR-009 (Web UI Task Trace View)**: `web-ui/src/app/features/tasks/` MUST list `task_runs` with status badges (`Pending`, `Running`, `Passed`, `Escalated`), attempt counter (`attempts / max_attempts`), diff preview (`last_diff`), and verification log output (`last_error_summary`).
- **FR-010 (Explicit UI States)**: Every Web UI view MUST implement explicit Loading skeletons, Connected indicator, Daemon-Disconnected banner with Retry CTA, Empty state, and Escalated/Error states.
- **FR-011 (Accessibility — Standard WCAG 2.2 AA)**: All Web UI views and components MUST satisfy **WCAG 2.2 AA / EN 301 549** (`a11y` skill Standard profile): `>= 4.5:1` normal text contrast, `>= 3.0:1` UI/focus contrast, semantic landmarks (`header`, `nav`, `main`, single `h1`, skip link), full keyboard operability, visible focus rings, accessible names on icon-only controls, and `aria-live` status announcements for connection/verification state changes.
- **FR-012 (Tauri v2 Sidecar Lifecycle)**: `desktop/src-tauri/src/sidecar.rs` MUST check `GET http://127.0.0.1:7420/health`, reuse an already-healthy daemon without owning it, or spawn `buddhi daemon start --port 7420` with a 45s startup poll timeout; emit `sidecar:starting`, `sidecar:ready`, and `sidecar:error` events; and send JSON-RPC `shutdown` (with forced kill fallback) on app exit for spawned processes.
- **FR-013 (Tauri v2 Config & Security)**: `desktop/src-tauri/tauri.conf.json` MUST point `frontendDist` at `../../web-ui/dist/web-ui/browser`, keep `beforeBuildCommand` as `npm --prefix ../web-ui run build`, and update CSP `connect-src` to allow `'self' ipc: http://ipc.localhost http://127.0.0.1:7420 ws://127.0.0.1:7420` (and no external origins).
- **FR-014 (Build-From-Source Desktop Scripts)**: `desktop/package.json` MUST expose working build-from-source scripts (`dev`, `build`, `check`) without relying on prebuilt third-party binaries.
- **FR-015 (Shared Daemon Truth)**: Neither TUI, Web UI, nor Desktop MAY duplicate SQLite queries, context-paging logic, or `/goal` verification logic outside the daemon API.

### Key Entities

- **Session (`session_id`)**: Active daemon session with `max_token_budget` (`8000`) and live token usage.
- **TaskRun (`task_runs`)**: Delegated or user-submitted `/goal` task with `id`, `parent_source`, `goal`, `verify_cmd`, `status` (`pending | running | passed | escalated`), `attempts`, `max_attempts`, `last_diff`, and `last_error_summary`.
- **TaskStreamEvent (`task.stream`)**: Live WS notification `{ task_id, phase: 'context'|'reason'|'tool'|'verify', token_usage, log_line }`.
- **GraphNode / GraphEdge**: Projected code symbols, files, tools, skills, agents, and workflows (`graph.query`).
- **MemoryNote (`memory_notes`)**: A-MEM note with `content`, `context_description`, `keywords`, `tags`, `linked_note_ids`, and optional `superseded_by` lineage (`memory.search`).
- **SidecarState**: Desktop sidecar lifecycle state (`stopped`, `starting`, `ready`, `stopping`, `crashed`) and ownership flag (`spawned_by_desktop`).

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `buddhi tui` renders the context meter, streams a live/mock `/goal` run grouped by phase, triggers the warning highlight at `token_usage >= 5600`, triggers the flush indicator at `>= 7600`, and passes unit/pilot tests under `tests/`.
- **SC-002**: `npm --prefix web-ui run build`, `npm --prefix web-ui run lint`, and `npm --prefix web-ui test` exit with code `0`.
- **SC-003**: `buddhi scripts verify-a11y web-ui --src src` passes WCAG 2.2 AA static checks with 0 blocking violations.
- **SC-004**: `DESIGN.md` exists and documents all light/dark tokens matching `buddhi-ai-vibe/buddhi-ai` with verified contrast ratios (`>= 4.5:1` text, `>= 3.0:1` UI).
- **SC-005**: `cargo check --manifest-path desktop/src-tauri/Cargo.toml` exits with code `0`, and `sidecar.rs` lifecycle behavior (reuse, spawn, timeout, shutdown) is covered by Rust unit tests or documented integration verification.
- **SC-006**: Existing Python checks (`uv run pytest`, `uv run ruff check .`, `uv run mypy src/ tests/`) remain 100% green, and `grep` confirms zero runtime imports/references to `temp/deepcode`.

---

## Assumptions

- Phase 3 daemon (`src/buddhi/daemon/server.py`, `protocol.py`, `session_manager.py`) is the single runtime backend for all three surfaces.
- The reference repo `C:\DevDojo\Buddhi\buddhi-ai-vibe\buddhi-ai` is read-only visual/layout inspiration; `buddhi-cli/web-ui/` keeps its own clean Angular 22 + `npm` workspace.
- In-browser WebLLM/LiteRT-LM workers, IndexedDB chat/usage persistence, RAG worker pipelines, PWA update chips, and Sponsor links from `buddhi-ai-vibe/buddhi-ai` are **out of scope** for Phase 4.
- Tauri v2 desktop communicates with the daemon over loopback HTTP/WS (`127.0.0.1:7420`), superseding the piped-stdio note in `docs/deepcode-audit.md` §4 (which should be noted or updated during implementation).
- Multi-surface concurrency E2E tests and token-reduction benchmarks belong to Phase 5 (`tests/e2e/`).
