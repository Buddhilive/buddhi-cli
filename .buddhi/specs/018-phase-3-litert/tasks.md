---
description: "Task list for Phase 3 — LiteRT-LM Daemon & buddhi-mcp Server"
---

# Tasks: Phase 3 — LiteRT-LM Daemon & `buddhi-mcp` Server

**Input**: Design documents from `.buddhi/specs/018-phase-3-litert/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md)

**Tests**: Required per `spec.md` (`SC-001`–`SC-005`) and `plan.md` test strategy. Write tests first inside each user story and verify they fail before implementing.

**Organization**: Tasks are grouped by phase and user story so each story is an independently testable slice.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story label (`US1`, `US2`, `US3`, `US4`)
- Exact file paths are included in every task

---

## Phase 1: Setup (Shared Test Infrastructure & Package Exports)

**Purpose**: Establish lazy daemon exports and shared pytest fixtures before modifying core modules.

- [x] T001 Create lazy `__getattr__` package exports in `src/buddhi/daemon/__init__.py` (no top-level FastAPI/Uvicorn imports)
- [x] T002 [P] Create `tests/daemon/conftest.py` with optional-extra skip markers (`HAS_SQLITE_VEC`, `HAS_DAEMON`, `HAS_MCP`), Windows-safe `tmp_workspace` (initialized git repo + `.buddhi/core.db` closed in `finally:`), and cross-platform `sys.executable -c ...` `verify_cmd` fixture helpers

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Minimal, backward-compatible extensions to existing core/security/RTK modules required by all user stories.

**⚠️ CRITICAL**: Complete Phase 2 before starting User Stories 1–4.

- [x] T003 [P] Add `self._lock = threading.RLock()` and a `lock` context property to `CoreDatabase` in `src/buddhi/core/db.py`, acquiring it inside `transaction()` and `close()` so `asyncio.to_thread` workers never interleave cursors
- [x] T004 [P] Add reusable `redact_secrets(text: str) -> str` helper in `src/buddhi/memory/security.py` using existing `SECRET_PATTERNS` plus common `PASSWORD=`/`TOKEN=`/`SECRET=` env-assignment patterns
- [x] T005 [P] Extend `run_command_filtered(...)` in `src/buddhi/scripts/rtk/runner.py` with optional `timeout: float | None = None` (returning `exit_code=124` and saving partial output to raw log on timeout) and `allow_shell_fallback: bool = True` (resolving executables via `shutil.which` without `shell=True` when `False`)
- [x] T006 [P] Define JSON-RPC 2.0 envelopes (`JsonRpcRequest`, `JsonRpcError`, `JsonRpcResponse`, `JsonRpcNotification`), `DaemonDescriptor`, `TaskStreamParams`, `ServerWarningParams`, `PHASE3_METHODS`, `DRAIN_ALLOWED_METHODS`, error codes, and WS limits/close codes in `src/buddhi/daemon/protocol.py`

**Checkpoint**: Thread-safe `CoreDatabase`, `redact_secrets()`, timeout-safe RTK runner, and JSON-RPC protocol contracts are ready.

---

## Phase 3: User Story 1 — Local LiteRT-LM Adapter & `/goal` Verification Loop (Priority: P1) 🎯 MVP

**Goal**: Deliver the standalone local Gemma 4 E4B subprocess adapter (with `MockLiteRTAdapter`), `8000`-token window guard, strictly confined atomic patch application, RTK-compressed `verify_cmd`, `verification` memory notes, and capped escalation digest.

**Independent Test**: `uv run pytest tests/daemon/test_litert_adapter.py tests/daemon/test_goal_loop.py`

### Tests for User Story 1 (write first, ensure they fail)

- [x] T007 [P] [US1] Write adapter tests in `tests/daemon/test_litert_adapter.py` covering `8000`-token hard cap, async `on_token` streaming order, missing `BUDDHI_LITERT_BIN`/`BUDDHI_MODEL_PATH` fail-fast diagnostics, and `MockLiteRTAdapter` call capture/event gating
- [x] T008 [P] [US1] Write `/goal` loop tests in `tests/daemon/test_goal_loop.py` covering pass-on-attempt-1 (with `git diff` + `verification` memory note), retry-and-pass-on-attempt-2 (RTK compression + raw log), escalation at `max_attempts=3` (edits preserved, `last_error_summary <= 2000` chars), path-traversal/undeclared-file rejection, symlink/unmatched-search abort, missing binary, and `verify_cmd` timeout

### Implementation for User Story 1

- [x] T009 [US1] Implement `LiteRTError`, `ModelAdapter` protocol, `LiteRTLMAdapter` (stdin prompt, `shell=False`, stripped proxy/secret env vars, timeout, `1 MiB` stdout cap), and `MockLiteRTAdapter` (scripted responses, chunked streaming, `asyncio.Event` gate, `calls` history) in `src/buddhi/daemon/litert_adapter.py`
- [x] T010 [US1] Implement `EditPatch`, `GoalResult`, `PatchValidator` (strict `target_files` canonical allowlist, Windows reserved/drive/UNC/NUL/symlink checks, in-memory patch verification, atomic `NamedTemporaryFile` + `fsync` + `os.replace` writes), and structured patch parser in `src/buddhi/daemon/goal_loop.py`
- [x] T011 [US1] Implement `GoalRunner` in `src/buddhi/daemon/goal_loop.py` orchestrating `context -> reason -> tool -> verify` phases, `ContextManager(max_token_budget=8000)` with `70%` warning emission, `run_command_filtered(..., timeout=120.0, allow_shell_fallback=False)` via `asyncio.to_thread`, `redact_secrets()` on error summaries and event logs, `git diff` capture, `task_runs` persistence, `verification` memory note creation via `MemoryEngine`, and capped escalation digest

**Checkpoint**: User Story 1 passes `tests/daemon/test_litert_adapter.py` and `tests/daemon/test_goal_loop.py` independently (MVP complete).

---

## Phase 4: User Story 2 — Shared Local JSON-RPC 2.0 Daemon & Lifecycle CLI (Priority: P2)

**Goal**: Expose the 9 Phase 3 JSON-RPC 2.0 methods over HTTP/WebSocket on `127.0.0.1:7420`, broadcast `task.stream`/`server.warning` notifications with backpressure/frame guards (`1001`, `1003`, `1013`), manage atomic `.buddhi/daemon.json`, and wire `buddhi daemon start|status|stop`.

**Independent Test**: `uv run pytest tests/daemon/test_jsonrpc_daemon.py`

### Tests for User Story 2 (write first, ensure they fail)

- [x] T012 [US2] Write daemon & CLI lifecycle tests in `tests/daemon/test_jsonrpc_daemon.py` covering all 9 RPC methods (`initialize`, `shutdown`, `daemon.health`, `session.create`, `task.submit`, `task.list`, `task.get`, `graph.query`, `memory.search`), cloud method `-32601` rejection, `.buddhi/daemon.json` creation/removal, live WS `task.stream`/`server.warning` notifications, binary-frame `1003`, client-cap/outbox-overflow `1013`, shutdown close `1001`, drain-mode `-32000`, `Host`/`Origin` guards, stale PID cleanup, and port-conflict error

### Implementation for User Story 2

- [x] T013 [US2] Implement `ClientConnection` (bounded `1024`-frame / `8 MiB` outbox triggering close `1013`) and `SessionManager` (owning `CoreDatabase`, `HashTFIDFEmbeddingProvider(dimension=768)`, `ToolVectorStore`, `LazySchemaLoader`, `MemoryEngine`, `ModelAdapter`, normal/slow semaphores `8`/`4`, drain flag, WS registry, and all 9 RPC handlers) in `src/buddhi/daemon/session_manager.py`
- [x] T014 [US2] Implement FastAPI app factory `create_app(...)` and `run_daemon(...)` in `src/buddhi/daemon/server.py` with loopback-only bind (`127.0.0.1`), `Host`/`Origin` validation, `4 MiB` body cap, `POST /rpc`, `GET /health`, `WS /ws` (`1003`/`1013`/`1001` + `30s` heartbeat), atomic `.buddhi/daemon.json` (with `instance_id` UUID4), and graceful lifespan shutdown closing `CoreDatabase`
- [x] T015 [US2] Implement `buddhi daemon start|status|stop` in `src/buddhi/commands/daemon.py` (lazy `[daemon]` import check, pre-bind port check, `daemon.health` `pid`/`workspace`/`instance_id` verification before shutdown/kill, stale descriptor cleanup, `trust_env=False` local HTTP client)
- [x] T016 [US2] Register `daemon_app` (`name="daemon"`) in `src/buddhi/cli.py`

**Checkpoint**: User Stories 1 and 2 pass independently; daemon starts, serves all 9 RPCs, broadcasts WS events, and stops cleanly.

---

## Phase 5: User Story 3 — `buddhi-mcp` v2 Tools (Priority: P3)

**Goal**: Preserve all 7 existing v1 MCP tools unchanged and expose `buddhi_attention_route`, `buddhi_load_schema`, `buddhi_memory_recall`, and `buddhi_delegate_task` (daemon HTTP first with `trust_env=False`, automatic in-process `GoalRunner` fallback).

**Independent Test**: `uv run pytest tests/daemon/test_mcp_v2_tools.py`

### Tests for User Story 3 (write first, ensure they fail)

- [x] T017 [US3] Write MCP v2 tests in `tests/daemon/test_mcp_v2_tools.py` verifying all 11 registered tools (7 v1 + 4 v2), compact summaries from `buddhi_attention_route` (no `payload_json`), LRU-cached `buddhi_load_schema`, `buddhi_memory_recall` (superseded excluded, archival gated by flag), `buddhi_delegate_task` daemon-present vs daemon-absent in-process fallback, and graceful error strings when `sqlite-vec` is missing (without breaking v1 tools)

### Implementation for User Story 3

- [x] T018 [P] [US3] Implement `execute_attention_route` and `execute_load_schema` in `src/buddhi/mcp/tools/attention.py` using `CoreDatabase`, `HashTFIDFEmbeddingProvider(dimension=768)`, `ToolVectorStore`, and `LazySchemaLoader` (closing DB per call on Windows and catching `CoreError`/`ImportError`)
- [x] T019 [P] [US3] Implement `execute_memory_recall` in `src/buddhi/mcp/tools/recall.py` using `CoreDatabase`, `HashTFIDFEmbeddingProvider(dimension=768)`, and `MemoryEngine.recall(..., include_archival=...)`
- [x] T020 [P] [US3] Implement `execute_delegate_task` in `src/buddhi/mcp/tools/delegate.py` trying local daemon JSON-RPC `task.submit` first (`trust_env=False`, stdlib `urllib` fallback when `httpx` absent) and falling back to in-process `GoalRunner` with `parent_source='antigravity_mcp'`
- [x] T021 [US3] Register the 4 new lazy-imported `@mcp.tool` wrappers and `_get_workspace_root(cwd)` helper in `src/buddhi/mcp/server.py` while leaving all 7 existing v1 tools untouched

**Checkpoint**: User Stories 1, 2, and 3 pass independently; all 11 MCP tools are registered and functional.

---

## Phase 6: User Story 4 — Headless Worker CLI (`buddhi exec --json`) (Priority: P4)

**Goal**: Add `buddhi exec` emitting machine-readable NDJSON events (`--json`), terminal result summary matching `docs/deepcode-audit.md` §3.2 (`--json-result`), secret-redacted output, stderr diagnostics separation, and exit codes `0`, `1`, `130`.

**Independent Test**: `uv run pytest tests/daemon/test_exec_cmd.py`

### Tests for User Story 4 (write first, ensure they fail)

- [x] T022 [US4] Write CLI tests in `tests/daemon/test_exec_cmd.py` using Typer `CliRunner` covering `--json` NDJSON lines, stderr isolation, `--json-result` schema keys (alone and combined with `--json`), and exit codes `0` (pass), `1` (fail/escalated/error), and `130` (`KeyboardInterrupt`)

### Implementation for User Story 4

- [x] T023 [US4] Implement `exec_cmd` in `src/buddhi/commands/exec_cmd.py` supporting `--goal`, `--verify`, `--files`, `--max-attempts`, `--json`, `--json-result`, and `--workspace`, reusing daemon-first / in-process `GoalRunner` delegation and applying `redact_secrets()` to emitted stdout lines
- [x] T024 [US4] Register `exec_cmd` (`name="exec"`) in `src/buddhi/cli.py`

**Checkpoint**: All four user stories (US1–US4) work and pass tests independently.

---

## Phase 7: Polish, Verification & Cross-Cutting Gates

**Purpose**: Confirm zero regressions, zero `temp/deepcode` coupling, clean lint/format/types, and update docs if needed.

- [x] T025 Run full verification gates via `terminal-runner`: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy src/ tests/`
- [x] T026 Verify zero `temp/deepcode` references inside `src/buddhi/` and confirm `buddhi --help` works cleanly without optional `[daemon]`/`[core]` imports failing
- [x] T027 Run `/code-review` or quick diff audit before committing; note that full `.buddhi/docs/` refresh (`/document-codebase`) runs as part of Phase 5 release cutover (or after implementation merges)

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — **blocks all user stories**.
- **Phase 3 (US1 — P1 MVP)**: Depends on Phase 2.
- **Phase 4 (US2 — P2 Daemon)**: Depends on Phase 2 and `GoalRunner`/`ModelAdapter` from US1 (`T009`, `T011`).
- **Phase 5 (US3 — P3 MCP v2)**: Depends on Phase 2 and `GoalRunner` from US1 (`T011`); `T018`, `T019`, `T020` can run in parallel.
- **Phase 6 (US4 — P4 `buddhi exec`)**: Depends on US1 (`T011`) and reuses daemon client helper from US2/US3.
- **Phase 7 (Polish & Gates)**: Depends on all desired stories being complete.

### Parallel Opportunities
- **Phase 2**: `T003`, `T004`, `T005`, `T006` touch separate files and can run in parallel.
- **Phase 3 (US1)**: `T007` and `T008` test files can be written in parallel.
- **Phase 5 (US3)**: `T018` (`attention.py`), `T019` (`recall.py`), and `T020` (`delegate.py`) can be implemented in parallel before `T021` wires them into `src/buddhi/mcp/server.py`.

---

## Implementation Strategy

1. **MVP First**: Complete Phases 1–3 (`T001`–`T011`), stop, and run `uv run pytest tests/daemon/test_litert_adapter.py tests/daemon/test_goal_loop.py`.
2. **Incremental Delivery**: Add US2 (daemon + CLI), then US3 (`buddhi-mcp` v2), then US4 (`buddhi exec --json`), validating each checkpoint independently before advancing.
3. **Final Verification**: Run Phase 7 (`T025`–`T027`) via `terminal-runner` and report real exit codes.
