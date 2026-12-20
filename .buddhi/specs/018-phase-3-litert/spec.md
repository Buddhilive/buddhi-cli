# Feature Specification: Phase 3 — LiteRT-LM Daemon & `buddhi-mcp` Server

**Feature Branch**: `018-phase-3-litert`

**Created**: 2026-12-20

**Status**: Draft

**Input**: Implement Phase 3 (LiteRT-LM Daemon & `buddhi-mcp` Server) of `.buddhi/migration-guide.md`, building on Phase 1 (`docs/deepcode-audit.md`) and Phase 2 (`src/buddhi/core/`).

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Execute a `/goal` Task Under the 8K Budget with Verification Gate (Priority: P1)

A developer or agent delegates a coding goal (`goal`, `verify_cmd`, `target_files`, `max_attempts`) to `GoalRunner`, which uses the local Gemma 4 E4B LiteRT-LM subprocess adapter within the strict 8,000-token context budget, applies scoped search/replace edits only to `target_files`, verifies changes using `verify_cmd` (compressed via the RTK runner), and returns either a `passed` result or a compact `escalated` digest after exhausting retries.

**Why this priority**: This is the standalone MVP slice. Without a safe, verified, 8K-bounded local inference and retry loop, neither the daemon, `buddhi exec --json`, nor `buddhi_delegate_task` delivers value.

**Independent Test**: Run `GoalRunner` directly in unit tests with an injected `MockLiteRTAdapter` and real `verify_cmd` subprocesses in a temporary workspace to prove pass-on-attempt-1, retry-and-pass-on-attempt-2, and escalation-with-compact-digest after `max_attempts=3`.

**Acceptance Scenarios**:

1. **Given** a valid workspace, `.buddhi/core.db`, and a passing patch returned on attempt 1, **When** `GoalRunner` executes the goal, **Then** it persists a `task_runs` row with `status = 'passed'`, `attempts = 1`, non-empty `last_diff`, records a `verification` memory note, and returns the pass digest.
2. **Given** attempt 1 fails `verify_cmd` with non-zero exit code, **When** `GoalRunner` retries on attempt 2, **Then** it compresses the failure output via `run_command_filtered`, injects the summary into `ContextManager` without exceeding `8000` tokens, applies the corrected patch, and marks `status = 'passed'`, `attempts = 2` when attempt 2 passes.
3. **Given** `verify_cmd` fails on every attempt up to `max_attempts` (default `3`), **When** the loop terminates, **Then** `GoalRunner` marks `status = 'escalated'`, leaves working-tree edits intact for inspection, persists `last_diff` and a capped `last_error_summary`, and returns `{status: 'escalated', attempts, diff_summary, verification_output}`.
4. **Given** the model output attempts to edit a file outside `target_files` or containing path traversal (`..`), **When** `GoalRunner` validates the patch, **Then** it rejects the edit without modifying disk and feeds the rejection back as an error within the attempt budget.
5. **Given** the `LiteRTLMAdapter` is invoked when the LiteRT-LM binary (`BUDDHI_LITERT_BIN`) or model file (`BUDDHI_MODEL_PATH`) is missing, **When** the adapter runs, **Then** it fails fast with an actionable diagnostic message (no silent hang, no external network call).

---

### User Story 2 - Share State & Stream Events via Local JSON-RPC 2.0 Daemon (Priority: P2)

A user or client (CLI, future TUI, Web UI, Tauri desktop app, or `buddhi-mcp`) starts `buddhi daemon start [--port 7420]`, checks status via `buddhi daemon status`, stops it cleanly via `buddhi daemon stop`, and connects over HTTP or WebSocket (`127.0.0.1:7420`) using JSON-RPC 2.0 to create sessions, submit tasks, query the code graph and memory notes, check health, and receive real-time `task.stream` and `server.warning` notifications.

**Why this priority**: Enables multi-surface thin clients and concurrent access to `.buddhi/core.db` without duplicating business logic or causing SQLite lock contention.

**Independent Test**: Start the daemon in-process/on an ephemeral localhost port, send JSON-RPC requests over HTTP and WebSocket, verify `session.create`, `task.submit`, `task.list`, `task.get`, `graph.query`, `memory.search`, `daemon.health`, `initialize`, `shutdown`, and assert live `task.stream` / `server.warning` notifications arrive for connected WebSocket clients.

**Acceptance Scenarios**:

1. **Given** `buddhi daemon start --port 7420` runs in a workspace, **When** the server binds successfully, **Then** it writes `.buddhi/daemon.json` with PID, host, port, and workspace path, and `daemon.health` returns readiness status including LiteRT-LM availability and active task count.
2. **Given** a client sends `session.create` over JSON-RPC 2.0, **When** processed, **Then** the daemon initializes a `session_state` row and returns `{session_id, max_token_budget: 8000}`.
3. **Given** a client is connected to the WebSocket endpoint and submits a task via `task.submit`, **When** `GoalRunner` advances through `context`, `reason`, `tool`, and `verify` phases, **Then** the daemon broadcasts `task.stream` notifications containing `{task_id, phase, token_usage, log_line}` to all connected clients.
4. **Given** `ContextManager.append_message` reports `warning = True` (`>= 5600` tokens / `70%` of `8000`), **When** running a task, **Then** the daemon broadcasts a `server.warning` notification alongside `task.stream` indicating context pressure.
5. **Given** `buddhi daemon stop` is run, **When** the daemon receives shutdown, **Then** it stops accepting new tasks, notifies WebSocket clients with close code `1001`, removes `.buddhi/daemon.json`, closes `CoreDatabase`, and exits cleanly.

---

### User Story 3 - Use Lazy-Attention, Recall, and Delegation Tools via `buddhi-mcp` (Priority: P3)

An external agent host (such as Antigravity) connects to the existing StdIO `buddhi-mcp` server and invokes the 4 new v2 tools (`buddhi_attention_route`, `buddhi_load_schema`, `buddhi_memory_recall`, `buddhi_delegate_task`) while all 7 existing v1 tools (`buddhi_graph`, `buddhi_search`, `buddhi_read`, `buddhi_memory`, `check_contrast`, `verify_a11y`, `stage_skill`) continue working unchanged.

**Why this priority**: Connects the new SQLite + `sqlite-vec` memory/attention substrate and local Gemma 4 E4B delegation directly into Antigravity's existing MCP workflow.

**Independent Test**: Invoke each of the 4 new MCP tool handlers directly and through the FastMCP server registry against a seeded `.buddhi/core.db` (both with a running daemon and with no daemon running to verify in-process fallback).

**Acceptance Scenarios**:

1. **Given** `.buddhi/core.db` contains embedded `tool`, `skill`, and `code_symbol` nodes, **When** `buddhi_attention_route(query, top_k=5)` is called, **Then** it returns a compact JSON list containing only `{id, kind, name, summary, reliability_score, distance}` and strictly omits `payload_json`.
2. **Given** node IDs returned by `buddhi_attention_route`, **When** `buddhi_load_schema(node_ids)` is called, **Then** it uses `LazySchemaLoader` to return full `payload_json` only for the requested IDs.
3. **Given** active `memory_notes` and evicted `recall_messages`, **When** `buddhi_memory_recall(query, include_archival=False|True)` is called, **Then** it returns ranked active notes (excluding superseded notes) and includes evicted archival messages only when `include_archival=True`.
4. **Given** a running daemon on `127.0.0.1:7420`, **When** `buddhi_delegate_task(goal, verify_cmd, target_files, max_attempts=3)` is called, **Then** it submits the task to the daemon with `parent_source='antigravity_mcp'` and returns `{status, attempts, diff_summary, verification_output}`.
5. **Given** no daemon is listening on `127.0.0.1:7420`, **When** `buddhi_delegate_task` is called, **Then** it automatically runs `GoalRunner` in-process against `.buddhi/core.db` with `parent_source='antigravity_mcp'` and returns the same result contract.

---

### User Story 4 - Run Headless Delegated Tasks via `buddhi exec --json` (Priority: P4)

A CI script or developer runs `buddhi exec --goal "<goal>" --verify "<cmd>" [--files f1,f2] [--json] [--json-result]`, receiving machine-readable NDJSON events and/or a terminal JSON result object on stdout, diagnostics on stderr, and deterministic exit codes (`0`, `1`, `130`).

**Why this priority**: Provides scriptable, non-interactive delegation without requiring an active TUI or MCP host.

**Independent Test**: Invoke `buddhi exec` via Typer's `CliRunner` / subprocess with a mock adapter or failing/passing `verify_cmd`, verifying stdout NDJSON formatting, terminal result schema, stderr separation, and exit codes.

**Acceptance Scenarios**:

1. **Given** `--json` is passed, **When** a task executes, **Then** stdout emits one valid JSON event per line (NDJSON) and all human diagnostics go to stderr.
2. **Given** `--json-result` is passed (alone or combined with `--json`), **When** the task finishes, **Then** the final stdout line is a JSON object with `type: "result"`, `status`, `stopReason`, `finalText`, `sessionId`, `turnId`, `model`, `effort`, `workspace`, and `exitCode`.
3. **Given** the task passes verification, **When** `buddhi exec` exits, **Then** exit code is `0`; on verification failure, escalation, or error, exit code is `1`; on `KeyboardInterrupt`, exit code is `130`.

---

### Edge Cases

- **Context budget hard cap**: Prompts exceeding `8000` tokens after context assembly must never be dispatched to the LiteRT-LM subprocess; `ContextManager.build_prompt_window()` enforces the ceiling.
- **Oversized `verify_cmd` failure output**: Multi-megabyte test output is compressed through RTK (`run_command_filtered`), the raw log is saved under `.buddhi/rtk/raw/`, and `last_error_summary` is capped (e.g., `<= 2000` chars) before escalation or retry injection.
- **Edit patch safety**: Reject edits targeting undeclared files, absolute paths escaping the workspace root, or `..` traversal. Reject unmatched search blocks cleanly without partial file corruption.
- **Binary WebSocket frames & backpressure**: Reject binary WebSocket frames with close code `1003`. Bound connected clients (`<= 32`) and per-client outbox queue (`<= 1024` frames / `8 MiB`); disconnect slow clients with close code `1013` instead of dropping messages silently.
- **Port conflict & stale `daemon.json`**: `buddhi daemon start` reports a clear error if the requested port is already bound. `buddhi daemon status` and `stop` handle stale PID metadata gracefully and clean up orphaned `.buddhi/daemon.json`.
- **Missing `.buddhi/core.db` or `sqlite-vec` in `buddhi-mcp`**: V1 tools (`buddhi_graph`, `buddhi_search`, `buddhi_read`, `buddhi_memory`, etc.) continue functioning even if `sqlite-vec` is not installed; the 4 new v2 tools return a clear diagnostic error string without crashing the StdIO server.
- **No `verify_cmd` command found / timeout**: `GoalRunner` treats command-not-found or timeout as a failed verification attempt with a concise error summary, never hanging indefinitely.

---

## Requirements *(mandatory)*

### Functional Requirements

#### LiteRT-LM Adapter (`src/buddhi/daemon/litert_adapter.py`)
- **FR-001**: System MUST implement `LiteRTLMAdapter` invoking a local LiteRT-LM CLI binary configured via `BUDDHI_LITERT_BIN` and `BUDDHI_MODEL_PATH`, making zero external network or telemetry calls.
- **FR-002**: System MUST enforce the `8000`-token budget via `ContextManager.build_prompt_window()` before every model invocation.
- **FR-003**: System MUST support incremental async token streaming via a callback so the daemon can emit `task.stream` notifications.
- **FR-004**: System MUST provide a dependency-injectable `MockLiteRTAdapter` for deterministic CI/unit testing and fail with clear, actionable diagnostics when the binary or model file is unavailable.

#### `/goal` Execution & Verification Loop (`src/buddhi/daemon/goal_loop.py`)
- **FR-005**: System MUST implement `GoalRunner` persisting lifecycle state (`pending`, `running`, `passed`, `failed`, `escalated`) and attempt counts in `.buddhi/core.db` `task_runs`.
- **FR-006**: System MUST execute each attempt through four phases: `context`, `reason`, `tool`, and `verify`, emitting phase updates and token utilization to an optional event callback.
- **FR-007**: System MUST restrict file mutations strictly to declared `target_files` (resolved inside the workspace root) using structured search/replace patches (full-file replace permitted only for new or small files).
- **FR-008**: System MUST execute `verify_cmd` using `buddhi.scripts.rtk.runner.run_command_filtered` (with timeout protection) and record the full raw log path on failure.
- **FR-009**: On `verify_cmd` exit code `0`, `GoalRunner` MUST capture `git diff` into `last_diff`, mark `status = 'passed'`, persist a `verification` memory note via `MemoryEngine`, and return the pass digest.
- **FR-010**: On `attempts >= max_attempts` (default `3`) without passing, `GoalRunner` MUST mark `status = 'escalated'`, leave working-tree edits intact, cap `last_error_summary`, and return `{status: 'escalated', attempts, diff_summary, verification_output}`.

#### Shared JSON-RPC 2.0 Daemon (`src/buddhi/daemon/protocol.py`, `session_manager.py`, `server.py`)
- **FR-011**: System MUST implement a local HTTP + WebSocket JSON-RPC 2.0 server bound to `127.0.0.1:7420` (configurable via `--port`), persisting runtime metadata (PID, host, port, workspace) to `.buddhi/daemon.json` and removing it on shutdown.
- **FR-012**: System MUST expose the Phase 3 JSON-RPC 2.0 method set: `initialize`, `shutdown`, `daemon.health`, `session.create`, `task.submit`, `task.list`, `task.get`, `graph.query`, and `memory.search` (deferring `thread/*`, `turn/*`, `approval/respond`, and `event/replay` to later phases).
- **FR-013**: System MUST broadcast `task.stream` notifications (`{task_id, phase, token_usage, log_line}`) and `server.warning` notifications (when active context reaches `>= 70%` / `5600` tokens) over WebSocket to all connected clients.
- **FR-014**: System MUST enforce WebSocket text-only JSON frames (close code `1003` on binary frames), cap concurrent clients at `32`, bound outbox queues (`1024` frames / `8 MiB`, close code `1013` on overflow), and send close code `1001` on daemon shutdown.
- **FR-015**: System MUST omit all cloud-only endpoints (`provider/login/*`, `mcp/oauth/*`, billing, dictation, external telemetry).

#### CLI Commands (`src/buddhi/commands/daemon.py`, `src/buddhi/commands/exec_cmd.py`, `src/buddhi/cli.py`)
- **FR-016**: System MUST register `buddhi daemon start [--port 7420]`, `buddhi daemon status`, and `buddhi daemon stop` in `src/buddhi/cli.py`.
- **FR-017**: System MUST register `buddhi exec` supporting `--goal`, `--verify`, `--files`, `--max-attempts`, `--json` (NDJSON stdout), and `--json-result` (final result object matching `docs/deepcode-audit.md` Section 3.2), with exit codes `0` (pass), `1` (fail/error/escalated), and `130` (interrupt).

#### `buddhi-mcp` v2 Tools (`src/buddhi/mcp/server.py`, `src/buddhi/mcp/tools/`)
- **FR-018**: System MUST preserve all 7 existing v1 MCP tools unchanged (`buddhi_graph`, `buddhi_search`, `buddhi_read`, `buddhi_memory`, `check_contrast`, `verify_a11y`, `stage_skill`).
- **FR-019**: System MUST expose 4 new v2 MCP tools:
  - `buddhi_attention_route(query: str, top_k: int = 5)` — compact Phase 1 summaries only (never `payload_json`).
  - `buddhi_load_schema(node_ids: list[str])` — Phase 2 LRU-cached full `payload_json` for requested IDs only.
  - `buddhi_memory_recall(query: str, include_archival: bool = False)` — active A-MEM notes plus optional evicted `recall_messages`.
  - `buddhi_delegate_task(goal: str, verify_cmd: str, target_files: list[str], max_attempts: int = 3)` — submits to the local daemon when running, or runs `GoalRunner` in-process as a fallback when no daemon is listening, with `parent_source='antigravity_mcp'`.

#### Embeddings Default & Zero Reference Coupling
- **FR-020**: Daemon and MCP v2 tools MUST default to the offline deterministic `HashEmbeddingProvider` (`dimension=768`) when no local EmbeddingGemma weights are configured.
- **FR-021**: Implementation under `src/buddhi/` MUST contain zero imports or runtime references to `temp/deepcode`.

### Key Entities

- **`TaskRun`**: Persisted record in `task_runs` (`id`, `parent_source`, `goal`, `verify_cmd`, `status`, `attempts`, `max_attempts`, `last_diff`, `last_error_summary`, `created_at`, `completed_at`).
- **`GoalResult`**: Compact outcome envelope returned by `GoalRunner` and `buddhi_delegate_task` (`task_id`, `status`, `attempts`, `diff_summary`, `verification_output`).
- **`EditPatch`**: Validated file mutation scoped to a declared target path (`path`, `search`, `replace`, or `content` for new/small files).
- **`DaemonDescriptor`**: Runtime metadata written to `.buddhi/daemon.json` (`pid`, `host`, `port`, `workspace`, `started_at`).
- **`JsonRpcMessage`**: Standard JSON-RPC 2.0 request, success response, error response, or notification envelope.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `tests/daemon/test_litert_adapter.py` passes, proving `8000`-token budget enforcement, streaming callback delivery, and missing-binary/model diagnostics.
- **SC-002**: `tests/daemon/test_goal_loop.py` passes, proving pass-on-attempt-1, retry-and-pass-on-attempt-2 with RTK compression, target-file confinement, and capped escalation digest at `max_attempts=3`.
- **SC-003**: `tests/daemon/test_jsonrpc_daemon.py` passes, proving all 9 RPC methods (`initialize`, `shutdown`, `daemon.health`, `session.create`, `task.submit`, `task.list`, `task.get`, `graph.query`, `memory.search`), live `task.stream` / `server.warning` WS notifications, and binary-frame rejection (`1003`).
- **SC-004**: `tests/daemon/test_mcp_v2_tools.py` passes, proving all 4 new MCP v2 tools (including daemon-absent in-process fallback for `buddhi_delegate_task`) and confirming all 7 v1 tools remain registered and functional.
- **SC-005**: `buddhi exec --json --json-result` produces valid NDJSON lines and a conforming terminal result object with exact exit codes (`0`, `1`, `130`).
- **SC-006**: Existing test suite, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy src/ tests/` pass with 0 regressions.
- **SC-007**: `grep` confirms 0 references to `temp/deepcode` inside `src/buddhi/`.

---

## Assumptions

- **Stack**: Python >= 3.10 using existing optional extras in `pyproject.toml` (`[daemon]`: `fastapi`, `uvicorn`, `websockets`, `httpx`, `pydantic>=2.0`; `[core]`: `sqlite-vec`, `pydantic>=2.0`; `[mcp]`: `mcp[cli]`).
- **Phase 2 reuse**: Directly reuses `CoreDatabase`, `ContextManager`, `ToolVectorStore`, `LazySchemaLoader`, `MemoryEngine`, and `HashEmbeddingProvider` from `src/buddhi/core/`, and `run_command_filtered` from `src/buddhi/scripts/rtk/runner.py`.
- **Scope boundary**: No frontend, TUI, or Tauri v2 desktop changes in Phase 3 (deferred to Phase 4). Therefore `DESIGN.md` tokens and WCAG 2.2 AA UI checks do not apply to this phase.
- **Deferred RPC methods**: `thread/*`, `turn/*`, `approval/respond`, and `event/replay` from `docs/deepcode-audit.md` are deferred until Phase 4/5.
- **Rollback behavior**: Working-tree edits remain on disk when a goal escalates so the caller can inspect `diff_summary`; silent `git checkout` rollback is not performed.
