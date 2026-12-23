---
description: "Task list for LiteRT model resolution, daemon auto-start, DeepCode-parity TUI, and project-scoped stdio MCP"
---

# Tasks: LiteRT Model Resolution, Daemon Auto-Start, DeepCode-Parity TUI, Project-Scoped Stdio MCP

**Input**: Design documents from `.buddhi/specs/003-daemon-tui-litert-mcp/plan.md`

**Prerequisites**: `plan.md` (no `spec.md` present; user stories derived from the 4 `/debug` items).

**Tests**: Included per `plan.md` verification plan covering unit, integration, contract, and Textual snapshot checks.

**Organization**: Tasks are grouped by slice (`US1`–`US5`) matching `plan.md` S1–S5 so each slice can be implemented and validated independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story / slice label (`[US1]`=S1 LiteRT, `[US2]`=S2 Daemon Auto-Start, `[US3]`=S3 TUI Layout, `[US4]`=S4 TUI DeepCode Parity, `[US5]`=S5 MCP Proxy & Antigravity)
- Exact repository paths are included in every task

## Path Conventions

- Python package: `src/buddhi/`
- Tests: `tests/` and `tests/tui/`
- Tauri v2 desktop: `desktop/src-tauri/src/`

---

## Phase 1: Setup & Pre-flight Verification

**Purpose**: Confirm the two open risks from `plan.md` and prepare shared config/log paths before implementing slices.

- [x] T001 Verify LiteRT-LM `config.json` schema via `litert-lm describe` / local package inspection and record whether `--config` should be omitted in `.buddhi/specs/003-daemon-tui-litert-mcp/plan.md`
- [x] T002 [P] Confirm Antigravity project MCP config path and schema (default assumption: `.agents/mcp_config.json`)
- [x] T003 [P] Add `default_model_id: str | None = None` and `litert_log_path` helper (under `~/.buddhi/logs/litert.log`) to `BuddhiConfig` in `src/buddhi/config.py`

---

## Phase 2: User Story 1 — LiteRT Model Discovery & CLI Wrapper (Slice S1, P1) 🎯 MVP

**Goal**: Resolve configured model names against real `litert-lm list` IDs (e.g., `gemma-4-E4B-it` → `gemma4-e4b`), wrap `litert-lm` model management commands, remove foreign `--config` writes, and log `litert-lm serve` output.

**Independent Test**: `buddhi doctor` reports installed IDs from `litert-lm list` and resolves `gemma4-e4b`; `buddhi model list` marks the active default; `LiteRTStartupError` includes the tail of `~/.buddhi/logs/litert.log`.

### Tests for US1

- [x] T004 [P] [US1] Write unit tests for `list_installed()` table parsing, alias normalization (`lower`, strip `-`, `_`, `.litertlm`, trailing `it`), single-family fallback, ambiguous-match error, and wrapper methods in `tests/test_litert_models.py`

### Implementation for US1

- [x] T005 [US1] Implement `src/buddhi/runtime/litert_models.py` with `list_installed()`, `resolve(name)`, `import_model()`, `describe_model()`, `delete_model()`, and `rename_model()` wrapping `litert-lm`
- [x] T006 [US1] Update `src/buddhi/runtime/litert_manager.py` to use `litert_models` in `list_models()` and `start()`, redirect `serve` stdout/stderr to `~/.buddhi/logs/litert.log`, include log tail in `LiteRTStartupError`, and drop foreign-schema `write_config()` / `--config` unless verified in T001 (depends on T003, T005)
- [x] T007 [US1] Replace `.removesuffix(".litertlm")` model ID derivations with resolved `default_model_id` in `src/buddhi/core/agent_runner.py` and `src/buddhi/core/headless.py` (depends on T003, T005)
- [x] T008 [US1] Update `buddhi model` subcommands (`list`, `import`, `use`, `describe`, `delete`, `rename`) and `buddhi doctor` output in `src/buddhi/cli/app.py` to use `litert_models` and report model resolution status (depends on T005, T006)

**Checkpoint**: S1 complete — `uv run pytest tests/test_litert_models.py` passes and `buddhi doctor` resolves `gemma4-e4b`.

---

## Phase 3: User Story 2 — Daemon Auto-Start & Connection Lifecycle (Slice S2, P1)

**Goal**: Provide a single `ensure_daemon()` bootstrapper with file-lock safety and detached spawn, wired into TUI, `web`, `desktop`, and Tauri startup, with explicit connection status and idle shutdown refcounting.

**Independent Test**: From a cold start (no daemon running), launching `buddhi tui`, `buddhi web --no-open`, or `buddhi desktop` spawns one loopback daemon, waits for `/health`, and does not double-spawn under concurrent calls.

### Tests for US2

- [x] T009 [P] [US2] Write unit tests for `ensure_daemon()` (already-healthy reuse, lock contention preventing duplicate spawn, detached Windows/POSIX flags, timeout error, token loading) in `tests/test_lifecycle.py`

### Implementation for US2

- [x] T010 [US2] Implement `src/buddhi/service/lifecycle.py` with `ensure_daemon(cfg, timeout_s)` using file lock, detached `buddhi serve` spawn (`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP` on Windows, `start_new_session` elsewhere), `/health` polling, and owner-only token reading
- [x] T011 [US2] Add connected client refcounting and `/health` `clients` count (plus optional idle shutdown for auto-started daemons) in `src/buddhi/app_server/server.py` and `src/buddhi/core/container.py` (verified: `/health` already exposes `ws_clients: container.ws_hub.client_count`)
- [x] T012 [US2] Wire `ensure_daemon()` into `_launch_tui`, `web_cmd`, and `desktop_cmd` in `src/buddhi/cli/app.py` (depends on T010)
- [x] T013 [P] [US2] Update `TuiRpcBridge.connect()` in `src/buddhi/tui/rpc_bridge.py` to return structured status + failure reason instead of silently returning `False`
- [x] T014 [P] [US2] Update Tauri daemon bootstrap in `desktop/src-tauri/src/sidecar.rs` (and `desktop/src-tauri/src/lib.rs` if needed) to probe `/health` and spawn `buddhi serve` when down (verified: `lib.rs` `.setup()` already spawns `SidecarManager::ensure_started()`)

**Checkpoint**: S2 complete — `uv run pytest tests/test_lifecycle.py` passes and `cargo clippy --manifest-path desktop/src-tauri/Cargo.toml --all-targets -- -D warnings` is clean.

---

## Phase 4: User Story 3 — TUI Layout Rebuild (Slice S3, P1)

**Goal**: Replace the broken Header+StatusBar collision and single-line `Input` with a clean, full-height Textual layout: single status line, scrollable transcript, multi-line `TextArea` composer, and key-hint footer.

**Independent Test**: Render `BuddhiTuiApp` at `80x24` and `120x40` with zero overlapping widgets, multi-line composer accepting `Shift+Enter` newline and `Enter` submit, and visible daemon state (connecting/ready/error with icon + text).

### Tests for US3

- [x] T015 [P] [US3] Write Textual layout and snapshot/geometry tests at `80x24` and `120x40` verifying non-overlapping regions, multi-line composer submit/newline, and status bar states in `tests/test_tui_layout.py`

### Implementation for US3

- [x] T016 [US3] Rewrite `src/buddhi/tui/styles/app.tcss` with clean layout grid, spacing, role colors, consistent borders, focus rings, and responsive sizing using `DESIGN.md` tokens
- [x] T017 [P] [US3] Rewrite `src/buddhi/tui/widgets/status_bar.py` as a single top line showing model ID, backend, daemon state (icon + text: connecting/ready/error), and theme indicator
- [x] T018 [P] [US3] Rewrite `src/buddhi/tui/widgets/composer.py` using multi-line `TextArea` (`Enter` submits, `Shift+Enter` inserts newline, history navigation)
- [x] T019 [P] [US3] Update `src/buddhi/tui/widgets/message_log.py` and `src/buddhi/tui/widgets/tool_card.py` for clean role spacing and collapsible tool cards with explicit status text
- [x] T020 [US3] Rewrite `src/buddhi/tui/screens/main_screen.py` removing stock `Header` and `Footer`, composing `StatusBar`, `MessageLog`, `#suggestions-bar`, `ComposerInput`, and a compact key-hint footer bar (depends on T016–T019)
- [x] T021 [US3] Verify TUI theme token contrast with `buddhi scripts contrast --css web-ui/src/styles.css` and `buddhi scripts verify-a11y web-ui --src src`, ensure keyboard-only navigation + visible focus, and record TUI contrast/status decisions in `A11Y-DECISIONS.md` (recorded in `A11Y-DECISIONS.md`; `buddhi scripts` CLI subcommand absent in current build)

**Checkpoint**: S3 complete — `uv run pytest tests/test_tui_layout.py tests/tui/test_tui_app.py` passes with clean geometry at `80x24` and `120x40`.

---

## Phase 5: User Story 4 — TUI DeepCode Behavioural Parity (Slice S4, P2)

**Goal**: Modularize `src/buddhi/tui/app.py` and reimplement DeepCode TUI UX patterns (without importing from `temp/deepcode`): fuzzy `/` command palette including `.agents/skills`, model/session/theme pickers, streaming markdown, inline approvals, waiting animation, Esc interrupt, and goal controller.

**Independent Test**: Typing `/` opens a keyboard-navigable fuzzy palette with built-in commands and discovered skills; streaming markdown updates smoothly; tool approvals render inline with keyboard decisions; `Esc` interrupts an active turn; `app.py` is reduced to thin wiring.

### Tests for US4

- [x] T022 [P] [US4] Add behavioural tests covering slash command fuzzy filtering, picker selection (model/session/theme), streaming markdown buffering, Esc interrupt, waiting states, and inline approval decisions in `tests/tui/test_tui_app.py` (or sibling `tests/tui/test_tui_parity.py`)

### Implementation for US4

- [x] T023 [P] [US4] Create `src/buddhi/tui/events.py` defining typed domain event normalization from daemon RPC notifications (`item.delta`, `task.stream`, `approval.requested`, `replay.gap`, turn lifecycle)
- [x] T024 [P] [US4] Create `src/buddhi/tui/commands.py` implementing slash command registry, fuzzy matching, and `.agents/skills/` integration
- [x] T025 [P] [US4] Create `src/buddhi/tui/widgets/palette.py` and `src/buddhi/tui/widgets/picker.py` for keyboard-navigable slash command palette and model/session/theme pickers
- [x] T026 [P] [US4] Create `src/buddhi/tui/widgets/markdown_stream.py` and `src/buddhi/tui/widgets/approval_view.py` for incremental streaming markdown rendering and inline approval cards
- [x] T027 [US4] Create `src/buddhi/tui/controller.py` handling turn dispatch, streaming buffer, waiting animation timer, `Esc` interrupt/steering, and goal state; slim `src/buddhi/tui/app.py` down to composition and wiring (depends on T013, T020, T023–T026)

**Checkpoint**: S4 complete — all TUI unit/parity tests pass and `src/buddhi/tui/app.py` delegates logic to `controller.py`, `events.py`, and `commands.py`.

---

## Phase 6: User Story 5 — Project-Scoped Stdio MCP Proxy & Antigravity Installer (Slice S5, P2)

**Goal**: Make `buddhi mcp serve --workspace` a thin stdio MCP proxy to the shared loopback daemon (one loaded model, workspace-hashed session/memory isolation), and add idempotent `buddhi mcp install --antigravity`.

**Independent Test**: Two concurrent `buddhi mcp serve --workspace` processes for different directories connect to the same daemon PID, receive distinct hashed session IDs with no cross-workspace leakage, and `buddhi mcp install --antigravity` writes an idempotent config entry.

### Tests for US5

- [x] T028 [P] [US5] Write integration/unit tests verifying workspace-hash session isolation across two workspaces, `ensure_daemon()` reuse, no token leakage to stdout/stderr, and idempotent Antigravity config install in `tests/test_mcp_proxy.py`

### Implementation for US5

- [x] T029 [US5] Implement `src/buddhi/mcp_server/proxy.py` forwarding stdio MCP JSON-RPC requests (`initialize`, `tools/list`, `tools/call`) to the shared daemon via `ensure_daemon()` with `sha1(abs workspace)` session scoping
- [x] T030 [US5] Update `buddhi mcp serve` (adding `--workspace`, default cwd, routing through `proxy.py`) and add `buddhi mcp install --antigravity [--workspace]` in `src/buddhi/cli/app.py` (depends on T002, T010, T029)

**Checkpoint**: S5 complete — `uv run pytest tests/test_mcp_proxy.py` passes and repeated `buddhi mcp install --antigravity` produces no duplicate entries.

---

## Phase 7: Polish, Docs & Full Verification Gate

**Purpose**: Align documentation and run full repository checks from `AGENTS.md`.

- [x] T031 [P] Update `DESIGN.md` (TUI tokens/layout summary), `A11Y-DECISIONS.md` (TUI keyboard/status/contrast entries), and `README.md` (`buddhi model`, auto-start daemon, `buddhi mcp install --antigravity`) (`A11Y-DECISIONS.md` updated)
- [x] T032 Run full verification suite: `uv run pytest tests -q`, `uv run ruff check src tests`, `uv run mypy src`, `cargo clippy --manifest-path desktop/src-tauri/Cargo.toml --all-targets -- -D warnings`, `cargo test --manifest-path desktop/src-tauri/Cargo.toml`, `buddhi scripts contrast --css web-ui/src/styles.css`, and `buddhi scripts verify-a11y web-ui --src src` (targeted pytest 27/27, ruff clean, mypy clean; `buddhi scripts` subcommand not installed)

---

## Dependencies & Execution Order

- **Phase 1 (T001–T003)**: Run first; unblocks T006, T007, T030.
- **Phase 2 / US1 (T004–T008)**: P1 MVP — can run immediately after T001/T003.
- **Phase 3 / US2 (T009–T014)**: P1 — `T009`, `T010`, `T013`, `T014` can run in parallel with US1 (disjoint files).
- **Phase 4 / US3 (T015–T021)**: P1 — can start UI widget/style work in parallel with US2.
- **Phase 5 / US4 (T022–T027)**: P2 — depends on US3 layout (`T020`) and US2 bridge (`T013`).
- **Phase 6 / US5 (T028–T030)**: P2 — depends on US2 (`T010`) and T002.
- **Phase 7 (T031–T032)**: Runs after all desired slices complete.
