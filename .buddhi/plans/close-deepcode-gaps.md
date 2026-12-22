# Implementation Plan: Close DeepCode Parity & Runtime Gaps (`buddhi-cli`)

**Branch**: `001-adapt-deepcode-agentic` | **Reference**: [plan.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/001-adapt-deepcode-agentic/plan.md) | **Date**: 2026-12-22

## Goal

Close all **8 P0 runtime integration bugs** and **all remaining P1–P3 contract gaps** identified between the current `buddhi-cli` implementation and [plan.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/001-adapt-deepcode-agentic/plan.md), bringing CLI, Textual TUI, Angular 22 WebUI, Tauri v2 Desktop, and `buddhi-mcp` to verified end-to-end DeepCode parity.

---

## Phase A: P0 Critical Runtime Bugs & Contract Fixes

### A1. Fix WebUI Approval Decision Values & Enforce Approval Binding
- **WebUI**:
  - [approval-dialog.component.ts](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/src/app/components/approval-dialog.component.ts): Change decisions from `'deny' | 'allow_session' | 'allow_once'` to `'denied' | 'approved_session' | 'approved_once'`. Forward `turn_id`, `call_id`, and `args_hash` from the approval payload in `approval/respond`.
  - [approvals-page.component.ts](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/src/app/features/approvals/approvals-page.component.ts): Change decisions to `'denied' | 'approved_once' | 'approved_session'` and pass binding fields.
- **Backend**:
  - [approvals.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/core/approvals.py): Require `turn_id`, `call_id`, and `args_hash` when resolving an active pending approval (reject missing or mismatched binding fields with `ValueError` -> `-32602`).
  - Include `turn_id`, `call_id`, and `args_hash` in `approval.requested` notifications and `approval/list` responses.

### A2. Fix WebUI Models Page Rendering (`[object Object]`)
- [models-page.component.ts](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/src/app/features/models/models-page.component.ts): Define `ModelEntry` (`{ name: string; size?: string; backend?: string; raw?: string }`) matching [litert_manager.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/runtime/litert_manager.py#L182-L200), render `m.name` + metadata badges, and add pull/use/delete actions wired to `model/*` RPCs.

### A3. Wire Tauri Desktop <-> WebUI Auth & Sidecar Recovery
- [web-ui/package.json](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/package.json): Add `@tauri-apps/api` (`^2`).
- [ticket-auth.service.ts](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/src/app/core/auth/ticket-auth.service.ts):
  - Detect Tauri runtime (`'__TAURI_INTERNALS__' in window`).
  - When in Desktop, call `invoke('get_daemon_session')` via `@tauri-apps/api/core`, subscribe to `sidecar://state-changed` via `@tauri-apps/api/event`, exchange the returned ticket against `daemon_url`, and expose `daemonBaseUrl` for `RpcClientService`.
- [rpc-client.service.ts](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/src/app/core/rpc/rpc-client.service.ts): Derive WS URL from `daemonBaseUrl` when in Desktop (`ws://127.0.0.1:7420/ws`).
- [auth.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/app_server/auth.py): Ensure Tauri webview origins (`http://tauri.localhost`, `https://tauri.localhost`, `tauri://localhost`) are in the loopback `Origin` allowlist.
- [system-info-page.component.ts](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/src/app/features/system-info/system-info-page.component.ts): Wire `sidecar_status` and `sidecar_restart` Tauri commands into the Desktop crash recovery banner.

### A4. Fix Daemon `shutdown` RPC to Stop `uvicorn` Cleanly
- [container.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/core/container.py) & [server.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/app_server/server.py): Register an optional `request_shutdown: Callable[[], None]` hook on `AppContainer` (bound to `uvicorn.Server.should_exit = True` in `buddhi serve`).
- [core.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/app_server/handlers/core.py#L31-L33): In `shutdown`, enable drain mode and schedule `request_shutdown()` via `loop.call_later(0.05, ...)` so the RPC response flushes before `uvicorn` exits cleanly (eliminating the 35s Tauri quit hang).

### A5. Fix TUI Slash-Command ID Unwrapping
- [tui/app.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/tui/app.py#L250-L290): Read `(res.get("goal") or {}).get("id")`, `(res.get("workflow") or {}).get("id")`, and `(res.get("automation") or {}).get("id")`.

### A6. Fix `buddhi exec --detach` to Actually Run Detached Turns
- [headless.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/core/headless.py#L64-L76): When `detach=True`:
  - If the local daemon is healthy (`GET /health` + `daemon.state.json`), submit the turn via `POST /rpc` (`thread/create` + `turn/start`) and return the real `threadId`/`turnId`.
  - Otherwise, spawn a detached background worker (`subprocess.Popen` with `CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS` on Windows or `start_new_session=True` on POSIX) running the turn and return its `threadId`/`turnId`.

### A7. Fix `buddhi loop` to Execute Agent + Verification Loop
- [automation_cmds.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/cli/automation_cmds.py#L24-L53): Replace the single-shot verification call with an actual loop:
  1. Run `container.runner.run_turn(...)` with active `GoalRuntimeContext`.
  2. Call `engine.settle(goal.id)` and `engine.run_verification_pipeline(goal.id, workspace=...)`.
  3. Stop on `passed` or `escalated` (exit `0` on `passed`, `1` on `escalated`); retry while state is `retry`/`running` within `max_attempts`.

### A8. Implement Standards-Compliant MCP Protocol in `buddhi-mcp`
- [mcp_server/server.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/mcp_server/server.py): Implement MCP JSON-RPC 2.0 stdio handlers:
  - `initialize` (returns MCP `protocolVersion`, `capabilities: {"tools": {}}`, `serverInfo`)
  - `notifications/initialized`
  - `tools/list` (declares JSON Schema for `buddhi_exec`, `buddhi_goal`, `buddhi_read_file`, `buddhi_git_status`, `buddhi_list_skills`)
  - `tools/call` (executes tools with `non_tty=True` sandbox/approval gates and returns MCP `content` blocks, respecting `1 MiB` frame cap).

---

## Phase B: P1 Transport, Security & `/goal` Engine Completeness

### B1. WebSocket `30s`/`2s` Heartbeat & Real `event/replay` Recovery
- [ws_hub.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/app_server/ws_hub.py) & [server.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/app_server/server.py):
  - Add a heartbeat task per connection sending application/WS ping every `heartbeat_interval_s` (`30s`, injectable for tests) and closing the socket if no pong arrives within `heartbeat_timeout_s` (`2s`).
- [rpc_bridge.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/tui/rpc_bridge.py) & [rpc-client.service.ts](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/src/app/core/rpc/rpc-client.service.ts):
  - Process the `event/replay` result (`{ events, gap_detected }`): re-dispatch each replayed event in sequence order, advance `lastSeq`, and emit a resync signal (triggering `thread/get` + store refresh) when `gap_detected === true`.

### B2. Windows User-Only DACL on `daemon.state.json`
- [config.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/config.py#L165-L176): On `os.name == "nt"`, restrict `daemon.state.json` permissions to the current user (`icacls <path> /inheritance:r /grant:r "<USER>:(R,W)"` with safe fallback warning if unavailable).

### B3. Complete `/goal` Engine & Wire into `AgentRunner`
- [goal_engine.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/core/goal_engine.py):
  - Implement `settle(goal_id, active_subagents=0)` enforcing `MAX_HELD_CLAIMS = 3`.
  - Implement optional 3rd-tier independent reviewer stage in `run_verification_pipeline()` (via `LiteRTClient` when configured, failing closed on exception and escalating without incrementing rejections when unavailable).
- [agent_runner.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/core/agent_runner.py):
  - Bind turn-scoped `GoalRuntimeContext` when a thread has an active goal, expose `get_goal`, `update_goal`, and `propose_goal_checks` tools, and enforce `can_self_block()` (`<3` completed turns guard).

---

## Phase C: P2 CLI Surface Parity & OS Service Registration

### C1. Missing CLI Subcommands & Flags
- [cli/app.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/cli/app.py) (or split into `cli/ext_cmds.py`, `cli/model_cmds.py`):
  - Add `buddhi approval list|respond`
  - Add `buddhi plugin list|enable|disable`
  - Add `buddhi session list|show|delete`
  - Add `buddhi model describe|delete|use`
  - Add `--transcript summary|normal|verbose` to `buddhi exec`

### C2. Real OS Service Registration
- [service/installers.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/service/installers.py):
  - Execute `schtasks /Create /TN BuddhiDaemon /XML ... /F`, `/Run`, `/End`, `/Query`, `/Delete` (Windows), `launchctl load|unload|list` (macOS), and `systemctl --user daemon-reload|enable --now|stop|status|disable` (Linux).
  - Keep a `register: bool = True` seam (or `--manifest-only`) so unit tests validate manifest generation without mutating host OS services.

---

## Phase D: P2 Textual TUI Polish

- [message_log.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/tui/widgets/message_log.py) & [tui/app.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/tui/app.py):
  - Replace line-per-chunk `RichLog.write(delta)` with incremental `Markdown` / `MarkdownStream` rendering per assistant turn so streaming tokens flow smoothly with syntax highlighting.
  - Wire `ComposerInput.suggestions()` (`@file` and `/slash` completion list), `ToolCard` (collapsible tool/diff output), and `MainScreen` into `BuddhiTuiApp`.

---

## Phase E: P2/P3 Angular 22 WebUI & `angular.lk` Parity

### E1. Markdown + Shiki Rendering in Chat
- [chat-page.component.ts](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/src/app/features/chat/chat-page.component.ts): Add a local `MarkdownRenderService` using installed `marked` + `shiki` (light/dark theme synced to `ThemeService`, sanitized HTML output, zero external network fetches).

### E2. `angular.lk` Primitives, CDK FocusTrap & A11Y Polish
- [components/ui/](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/src/app/components/ui/):
  - Wire `@angular/cdk/a11y` `CdkTrapFocus` + `aria-labelledby` into `LkDialogComponent`.
  - Forward `(click)` from inner `<button>` in `LkButtonComponent` and adopt `cva`/`clsx`/`tailwind-merge`.
  - Add `LkSidebarProvider` / collapsible `LkSidebar` / `LkSidebarInset`, `LkToaster` (persistent actionable notifications), and `@lucide/angular` icons.
  - Add `aria-expanded` + `aria-controls` on the inspector toggle in `chat-page.component.ts` (closing all 3 open polish items in [REPORT.md](file:///C:/DevDojo/Buddhi/buddhi-cli/REPORT.md)).
  - Register a custom Angular `TitleStrategy` + focus-on-nav to `<main id="main-content">` in `app.config.ts`.
- Upgrade [history-page.component.ts](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/src/app/features/history/history-page.component.ts) (open/resume/delete thread) and [settings-page.component.ts](file:///C:/DevDojo/Buddhi/buddhi-cli/web-ui/src/app/features/settings/settings-page.component.ts) (backend, default model, context budget, daemon settings); remove unused `placeholder-page.component.ts`.

---

## Phase F: Verification & Release Sign-Off

1. **New/Updated Tests**:
   - Python: approval binding & decision values, `shutdown` RPC exit trigger, `buddhi exec --detach`, `buddhi loop` multi-turn retry/pass/escalate, `buddhi-mcp` `tools/list` + `tools/call`, WS heartbeat timeout, `event/replay` re-dispatch, `GoalEngine.settle()` + reviewer tier, new CLI subcommands (`approval`, `plugin`, `session`, `model describe|delete|use`, `exec --transcript`).
   - WebUI (`vitest`): Desktop Tauri auth bridge, approval decision payload, models list object rendering, `event/replay` resync, Markdown/Shiki rendering, CDK `FocusTrap` + `aria-labelledby`.
   - TUI (`Pilot`): incremental streaming markdown, `@file`/`/` suggestions, `ToolCard`, slash-command ID formatting.
   - Desktop (`cargo test` + `cargo clippy`): run from a VS Developer PowerShell / MSVC-enabled environment so `link.exe` is available.
2. **Full Gate Run**:
   - `uv run --no-sync ruff check src tests`
   - `uv run --no-sync mypy src`
   - `uv run --no-sync pytest -v`
   - `pnpm --dir web-ui test -- --run`
   - `pnpm --dir web-ui build`
   - `cargo clippy --manifest-path desktop/src-tauri/Cargo.toml --all-targets -- -D warnings`
   - `cargo test --manifest-path desktop/src-tauri/Cargo.toml`
   - `buddhi scripts verify-a11y web-ui --src src`
   - Update [REPORT.md](file:///C:/DevDojo/Buddhi/buddhi-cli/REPORT.md) and [A11Y-DECISIONS.md](file:///C:/DevDojo/Buddhi/buddhi-cli/A11Y-DECISIONS.md).
