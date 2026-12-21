# Implementation Plan: Phase 5 — Verification, Migration Cutover & End-to-End Testing

**Branch**: `020-phase-5-verification` | **Date**: 2026-12-21 | **Spec**: [spec.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/020-phase-5-verification/spec.md)

**Input**: Feature specification from `.buddhi/specs/020-phase-5-verification/spec.md`

## Summary

Implement the three end-to-end verification suites under `tests/e2e/` proving BuddhiAI CLI 2.0's core invariants deterministically in CI (with optional opt-in live markers for Gemma 4 E4B and Tauri v2 desktop), run the full release regression/a11y/STE/isolation gates with recorded exit codes, refresh `.buddhi/docs/` via `/document-codebase`, update `README.md` and `CHANGELOG.md`, and bump `pyproject.toml` to `2.0.0`.

No production runtime modules (`src/buddhi/core/`, `src/buddhi/daemon/`, `src/buddhi/tui/`, `web-ui/`, `desktop/`) require architectural changes unless a Phase 5 gate exposes a concrete bug.

## Technical Context

**Language/Version**: Python >= 3.10 (managed via `uv`); existing `web-ui/` (Angular 22 / TypeScript) and `desktop/` (Tauri v2 / Rust) verified read-only via static gates.

**Primary Dependencies**: Existing repository packages only — `pytest`, `sqlite-vec` (`[core]`), `fastapi` + `uvicorn` + `websockets` + `httpx` (`[daemon]`), `mcp` (`[mcp]`), `ruff`, `mypy`, `buddhi scripts verify-a11y`, `buddhi scripts ste-lint`. Zero new runtime dependencies.

**Storage**: Temporary per-test `.buddhi/core.db` (SQLite WAL, `busy_timeout=5000`, `BEGIN IMMEDIATE`, `foreign_keys=ON`, `threading.RLock()`) and `.buddhi/graphs/tree-graph.db` (read-only snapshot).

**Testing**: `uv run pytest tests/e2e/` with shared fixtures (`tests/e2e/conftest.py` reusing `requires_sqlite_vec`, `requires_daemon`, `requires_mcp`, `make_py_verify_cmd`, `tmp_git_workspace` patterns from `tests/daemon/conftest.py`), deterministic `MockLiteRTAdapter`, and registered pytest markers (`live_litert`, `live_desktop`).

**Target Platform**: Windows (primary dev/CI host) + POSIX; loopback `127.0.0.1` ephemeral port binding and explicit WAL/connection teardown for Windows file-lock safety.

**Project Type**: CLI / Agent Harness / Local Daemon E2E verification and release cutover.

**Performance Goals**:
- Lazy attention token reduction: `>= 70%` per-turn schema token savings across `>= 30` capability nodes (`tool` + `skill`).
- Escalation summary cap: bounded `last_error_summary` (≤ 2,000 chars, matching `goal_loop.py` contract).
- Concurrency: `0` `SQLITE_BUSY` errors across simultaneous WebSocket, HTTP, MCP delegation, and `sync_code_graph_to_core` operations.

**Constraints**:
- Zero runtime/build/import references to `temp/deepcode` in `src/`, `web-ui/`, `desktop/`.
- Deterministic CI execution (no mandatory Gemma 4 E4B weights or Tauri GUI launch).
- Bump `pyproject.toml` to `2.0.0` only after all E2E and regression gates pass.

**Scale/Scope**: 3 new E2E test modules + 1 shared `tests/e2e/conftest.py`, `pyproject.toml` pytest marker registration + final `2.0.0` bump, `README.md`, `CHANGELOG.md`, and `.buddhi/docs/` refresh.

## AGENTS.md & DESIGN.md Compliance Check

*GATE: Passed before implementation.*

- [x] Project build & test commands adhered to (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/ tests/`, `buddhi scripts verify-a11y`, `buddhi scripts ste-lint`).
- [x] Architectural constraints respected (dual-DB strategy preserved; `temp/deepcode` remains read-only with 0 references; `core.db` remains WAL + `BEGIN IMMEDIATE`).
- [x] No unapproved external dependencies introduced.
- [x] `DESIGN.md` / `A11Y.md`: No new UI components or design tokens introduced in Phase 5. Existing `web-ui/` surface is gated by `buddhi scripts verify-a11y web-ui --src src` (WCAG 2.2 AA).
- [x] Grounded in live code graph (`buddhi generate`: 277 files, 4,051 nodes, 14,019 edges, 388 communities) and `buddhi docs plan` (1,501 entries, 1,150 needing regeneration).

> **Note on specialist dispatch**: `testing-specialist`, `database-specialist`, and `deployment-specialist` failed to instantiate due to a pre-existing tool-registry mismatch (`unknown component: tool "buddhi_search" not found in registry`). Grounding was completed directly from `src/buddhi/core/db.py`, `src/buddhi/core/graph_sync.py`, `src/buddhi/core/context_manager.py`, `src/buddhi/mcp/tools/attention.py`, `src/buddhi/mcp/tools/delegate.py`, `src/buddhi/daemon/server.py`, `src/buddhi/tui/ws_client.py`, `tests/daemon/conftest.py`, and `tests/daemon/test_jsonrpc_daemon.py`.

## Architectural Decisions & Trade-off Lenses

1. **Fewest-slices**: Reuse existing production APIs (`sync_capabilities_to_core`, `ToolVectorStore`, `execute_attention_route`, `execute_load_schema`, `delegate_task_dict`, `create_app`, `DaemonWSClient`, `HeuristicTokenCounter`) without introducing test-only hooks or parallel test harnesses.
2. **Risk-first**:
   - *Windows SQLite WAL & socket cleanup*: Close `CoreDatabase` explicitly in `finally` blocks, bind live daemon to `127.0.0.1` with an ephemeral free port (`socket` probe or uvicorn `Server` lifecycle), and stop server tasks cleanly before `tmp_path` teardown.
   - *Real concurrency vs. `TestClient`*: `test_multi_surface_concurrency.py` runs a real `uvicorn.Server` in a background thread/loop on `127.0.0.1:<port>` so real `websockets` (`DaemonWSClient`), HTTP `urllib`/`httpx` RPC clients, `delegate_task_dict` HTTP path, and a concurrent `sync_code_graph_to_core` writer actually contend over loopback and WAL locks.
   - *Deterministic token measurement*: Use `HeuristicTokenCounter` (`src/buddhi/core/context_manager.py`) for reproducible, dependency-free token counting comparing serialized eager catalog JSON vs. Phase 1 (`execute_attention_route`) + Phase 2 (`execute_load_schema`) JSON.
3. **Seam-quality**:
   - Register `live_litert` and `live_desktop` custom markers in `pyproject.toml` `[tool.pytest.ini_options]` so pytest emits zero unknown-marker warnings.
   - Gate `test_live_litert_delegation_smoke` behind `BUDDHI_LIVE_LITERT=1` (plus binary/model env vars), skipping cleanly by default.
   - Keep `pyproject.toml` `version = "2.0.0"` bump strictly as the final cutover step after all verification gates pass.

## Design by User Story

### US1 (P1) — `tests/e2e/test_lazy_attention_savings.py`
- Populate a temp workspace's `.buddhi/core.db` using `sync_capabilities_to_core(repo_root, db)` (indexing real repository `.agents/skills/*/SKILL.md` + registered MCP tools from `buddhi.mcp.server`, plus deterministic fallback synthetic tool schemas if `mcp` extra is unavailable so count is always `>= 30`).
- Embed every synced `tool` and `skill` node via `ToolVectorStore(db, HashTFIDFEmbeddingProvider(dimension=768))`.
- Measure **eager** token cost: `counter.count(json.dumps(all_full_payloads, ensure_ascii=False))`.
- Measure **lazy** token cost: call `execute_attention_route(query, top_k=3, root_path=tmp_path)`, verify no result contains `payload_json` (or full `SKILL.md` content), then call `execute_load_schema([top_1_id], root_path=tmp_path)`, verify only `top_1_id` is returned, and compute `counter.count(routed_raw) + counter.count(loaded_raw)`.
- Assert `(eager_tokens - lazy_tokens) / eager_tokens >= 0.70`.
- Assert across multiple representative queries (e.g., code search, accessibility verification, task delegation).

### US2 (P1) — `tests/e2e/test_delegation_contract.py`
- **Pass path**: Create a `tmp_git_workspace` containing a small Python module (`calc.py`) and failing pytest test (`test_calc.py`). Run `delegate_task_dict` with `verify_cmd = f"{sys.executable} -m pytest test_calc.py -q"`, `target_files=["calc.py"]`, `force_in_process=True`, and `MockLiteRTAdapter` emitting the fixing JSON patch. Assert:
  - `result["status"] == "passed"`
  - `result["attempts"] == 1`
  - `result["diff_summary"]` is non-empty and mentions the fix
  - `result["verification_output"]` indicates passing exit (`1 passed` or exit 0 confirmation)
  - `task_runs` row in `core.db` has `status = 'passed'` and non-empty `last_diff`
- **Escalation path**: Same workspace with an unsolvable constraint, `max_attempts=2`, and `MockLiteRTAdapter` returning non-fixing edits across both attempts while `verify_cmd` prints verbose failure output. Assert:
  - `result["status"] == "escalated"`
  - `result["attempts"] == 2`
  - `len(result["verification_output"]) <= 2000`
  - `task_runs` row in `core.db` has `status = 'escalated'` and `attempts = 2`
- **Opt-in live test** (`@pytest.mark.live_litert`): Skips unless `BUDDHI_LIVE_LITERT=1` and `BUDDHI_LITERT_BIN` / `BUDDHI_MODEL_PATH` are set; exercises `LiteRTLMAdapter` on the same passing contract when enabled.

### US3 (P2) — `tests/e2e/test_multi_surface_concurrency.py`
- Seed a temp git workspace with a minimal valid `.buddhi/graphs/tree-graph.db` (or copy schema via `sqlite_writer`) and `.buddhi/core.db`.
- Start one real `uvicorn.Server` wrapping `create_app(workspace, adapter=mock_adapter, host="127.0.0.1", port=free_port, write_descriptor=True)` on a dedicated background thread with its own event loop.
- Wait for `daemon.health` over HTTP `/rpc` (`http://127.0.0.1:<port>/rpc`).
- Simultaneously:
  1. Connect a `DaemonWSClient` (simulating `buddhi tui`) capturing `task.stream` notifications.
  2. Connect two raw `websockets` clients (simulating `web-ui` and `desktop` sidecar) capturing `task.stream` notifications.
  3. Trigger `delegate_task_dict` (with `force_in_process=False`, `adapter=None` so it resolves `.buddhi/daemon.json` and POSTs `/rpc` `task.submit` with `wait=True` to the live daemon) — representing `buddhi-mcp`.
  4. Concurrently fire HTTP reads (`graph.query`, `memory.search`, `daemon.health`), a `session.create` write, and a `sync_code_graph_to_core` run on a worker thread.
- Assert:
  - All 3 WebSocket clients received `task.stream` notifications covering `context`, `reason`, `tool`, `verify`.
  - `delegate_task_dict` returned `status == "passed"`.
  - Concurrent RPC reads/writes and `sync_code_graph_to_core` completed with `0` exceptions and `0` `SQLITE_BUSY` errors.
  - `task_runs` in `core.db` contains the persisted delegated task row.
- Cleanly set `server.should_exit = True`, join thread, close WebSocket clients, and confirm `.buddhi/daemon.json` is removed.

### US4 (P2) — Final Release Gate & 2.0.0 Cutover
Run via `terminal-runner` and record exact exit codes:
1. `uv run pytest`
2. `uv run ruff check .`
3. `uv run ruff format --check .`
4. `uv run mypy src/ tests/`
5. `buddhi scripts verify-a11y web-ui --src src`
6. `buddhi scripts ste-lint docs/deepcode-audit.md .buddhi/migration-guide.md`
7. Isolation scan: verify zero matches for `temp/deepcode` across `src/`, `web-ui/`, and `desktop/`.

After all gates pass:
- Run `/document-codebase` refresh (or `buddhi docs build` / document new `core/`, `daemon/`, `tui/` modules per project docgen flow) so `.buddhi/docs/` reflects the 2.0 modules.
- Update `CHANGELOG.md` with a `## [2.0.0] - 2026-12-21` section summarizing Phases 1–5.
- Update `README.md` with 2.0 architecture, CLI commands (`daemon`, `tui`, `exec`), `buddhi-mcp` v2 tools, `web-ui/`, and `desktop/` instructions.
- Bump `pyproject.toml` `version = "1.1.0"` → `version = "2.0.0"`.
- Re-run `uv run pytest tests/e2e/test_phase1_scaffold.py` (or full `uv run pytest`) to verify the version bump breaks nothing.

## Project Structure

### Documentation (this feature)

```text
.buddhi/specs/020-phase-5-verification/
├── spec.md              # Feature specification (/specify output)
├── plan.md              # This file (/spec-plan output)
└── tasks.md             # Task breakdown (/spec-tasks output - not created here)
```

### Files Created / Updated

```text
pyproject.toml                               # Register live_litert/live_desktop markers; final 2.0.0 bump
tests/e2e/
├── conftest.py                              # Shared E2E fixtures (free port, live daemon helper, git+graph workspace)
├── test_phase1_scaffold.py                  # Existing (keep green)
├── test_lazy_attention_savings.py           # US1: >=70% schema token reduction benchmark
├── test_delegation_contract.py              # US2: pass + escalate + opt-in live_litert smoke
└── test_multi_surface_concurrency.py        # US3: concurrent TUI/Web/Desktop/MCP + graph_sync WAL test
README.md                                    # US4: 2.0.0 commands & multi-surface overview
CHANGELOG.md                                 # US4: [2.0.0] release notes
.buddhi/docs/                                # US4: refreshed OKF docs for core/, daemon/, tui/
```

**Structure Decision**: Reuse the existing `tests/e2e/` directory (`test_phase1_scaffold.py` already lives there). Adding a small `tests/e2e/conftest.py` keeps E2E fixtures self-contained without mutating `tests/daemon/conftest.py`.

## Complexity Tracking

No architectural violations or new dependencies required.

| Trade-off | Rationale | Simpler Alternative Rejected Because |
|-----------|-----------|--------------------------------------|
| Real `uvicorn.Server` thread in `test_multi_surface_concurrency.py` | Exercises true loopback TCP, `websockets`, `DaemonWSClient`, `delegate_task_dict` HTTP path, and concurrent SQLite WAL contention | FastAPI `TestClient` runs in-process without real TCP sockets or true concurrent client interleaving |
| `HeuristicTokenCounter` for US1 benchmark | Zero external tokenizer weights, deterministic across CI OSes, matches `ContextManager` budget accounting | Model-specific tokenizer weights are not guaranteed in CI |
