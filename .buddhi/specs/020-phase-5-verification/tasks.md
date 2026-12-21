---
description: "Task list for Phase 5 — Verification, Migration Cutover & End-to-End Testing"
---

# Tasks: Phase 5 — Verification, Migration Cutover & End-to-End Testing

**Input**: Design documents from `.buddhi/specs/020-phase-5-verification/`

**Prerequisites**: [plan.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/020-phase-5-verification/plan.md) (required), [spec.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/020-phase-5-verification/spec.md) (required)

**Organization**: Tasks are grouped by user story (`US1`–`US4`) so each story is an independently testable slice.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story identifier (`US1`, `US2`, `US3`, `US4`)
- All task descriptions cite exact file paths.

---

## Phase 1: Setup (Shared E2E Configuration)

**Purpose**: Register custom pytest markers and prepare shared E2E fixture helpers.

- [x] T001 Register `live_litert` and `live_desktop` custom pytest markers under `[tool.pytest.ini_options]` in `pyproject.toml` (keep `version = "1.1.0"` until final cutover task T014).
- [x] T002 [P] Create `tests/e2e/conftest.py` with shared E2E fixtures: optional-extra skip markers (`requires_sqlite_vec`, `requires_daemon`, `requires_mcp`), Windows-safe `make_py_verify_cmd`, `find_free_port()`, `tmp_git_workspace` (with minimal valid `.buddhi/graphs/tree-graph.db` helper), and a background `uvicorn.Server` live-daemon context manager with clean shutdown and descriptor removal.

**Checkpoint**: `uv run pytest tests/e2e/test_phase1_scaffold.py` passes with zero unknown-marker warnings.

---

## Phase 2: User Story 1 — Lazy Tool Attention Token-Reduction Benchmark (Priority: P1) 🎯 MVP

**Goal**: Prove `>= 70%` per-turn schema token reduction comparing eager injection vs. `buddhi_attention_route` + `buddhi_load_schema` across `>= 30` tool/skill nodes.

**Independent Test**: `uv run pytest tests/e2e/test_lazy_attention_savings.py`

- [x] T003 [P] [US1] Implement `tests/e2e/test_lazy_attention_savings.py`: populate temp `.buddhi/core.db` via `sync_capabilities_to_core` (with real repo `.agents/skills/*/SKILL.md` + MCP tools, guaranteeing `>= 30` nodes), embed nodes via `ToolVectorStore(db, HashTFIDFEmbeddingProvider(dimension=768))`, measure eager full-payload tokens vs. `execute_attention_route(query, top_k=3)` + `execute_load_schema([top_1])` using `HeuristicTokenCounter`, assert `payload_json` and full `SKILL.md` bodies are absent from Phase 1 output, assert only `[top_1]` is returned in Phase 2, and assert `>= 70%` reduction across multiple representative queries.
- [x] T004 [US1] Run `uv run pytest tests/e2e/test_lazy_attention_savings.py` via `terminal-runner` and verify exit code `0` and recorded reduction percentage (`>= 70%`).

**Checkpoint**: US1 passes independently and proves the token-savings invariant.

---

## Phase 3: User Story 2 — End-to-End Delegated Task Contract (Priority: P1)

**Goal**: Prove `buddhi_delegate_task` (`delegate_task_dict` / `GoalRunner`) enforces the passing verification gate and bounded escalation contract deterministically, with an opt-in live Gemma 4 E4B smoke test.

**Independent Test**: `uv run pytest tests/e2e/test_delegation_contract.py`

- [x] T005 [P] [US2] Implement `tests/e2e/test_delegation_contract.py`:
  - Pass path: seed `calc.py` + failing `test_calc.py` in `tmp_git_workspace`, invoke `delegate_task_dict` with `verify_cmd = "<python> -m pytest test_calc.py -q"`, `target_files=["calc.py"]`, `force_in_process=True`, and `MockLiteRTAdapter` returning the fixing patch; assert `status == "passed"`, `attempts == 1`, non-empty `diff_summary`, passing `verification_output`, and persisted `task_runs` row.
  - Escalation path: unsolvable constraint with `max_attempts=2` and verbose failing `verify_cmd`; assert `status == "escalated"`, `attempts == 2`, `len(verification_output) <= 2000`, and persisted `task_runs` row.
  - Opt-in live test decorated with `@pytest.mark.live_litert` skipping cleanly unless `BUDDHI_LIVE_LITERT=1` and `BUDDHI_LITERT_BIN` / `BUDDHI_MODEL_PATH` are set.
- [x] T006 [US2] Run `uv run pytest tests/e2e/test_delegation_contract.py` via `terminal-runner` and verify exit code `0` (pass & escalate passed, `live_litert` cleanly skipped when unset).

**Checkpoint**: US1 and US2 both pass independently.

---

## Phase 4: User Story 3 — Multi-Surface Live Daemon Concurrency (Priority: P2)

**Goal**: Prove a single live loopback daemon serves concurrent TUI (`DaemonWSClient`), Web UI, Desktop sidecar, and `buddhi-mcp` (`delegate_task_dict` HTTP path) clients alongside `sync_code_graph_to_core` with `task.stream` fan-out and zero `SQLITE_BUSY` errors.

**Independent Test**: `uv run pytest tests/e2e/test_multi_surface_concurrency.py`

- [x] T007 [US3] Implement `tests/e2e/test_multi_surface_concurrency.py` using the live-daemon fixture from `tests/e2e/conftest.py`:
  - Start one `uvicorn.Server` wrapping `create_app` on `127.0.0.1:<free_port>` with `write_descriptor=True`.
  - Connect `DaemonWSClient` (TUI) and two raw `websockets` listeners (Web UI, Desktop).
  - Submit a task via `delegate_task_dict` (`force_in_process=False`, `adapter=None`) resolving `.buddhi/daemon.json` over HTTP `/rpc`.
  - Concurrently execute HTTP `graph.query`, `memory.search`, `daemon.health`, `session.create`, and `sync_code_graph_to_core` against the same `.buddhi/core.db`.
  - Assert all 3 WS clients received `task.stream` phases (`context`, `reason`, `tool`, `verify`), `delegate_task_dict` returned `status == "passed"`, zero `SQLITE_BUSY` or RPC exceptions occurred, `task_runs` persisted the task, and `.buddhi/daemon.json` was removed on shutdown.
- [x] T008 [US3] Run `uv run pytest tests/e2e/test_multi_surface_concurrency.py` via `terminal-runner` and verify exit code `0`.

**Checkpoint**: All three E2E test suites (`US1`, `US2`, `US3`) pass independently.

---

## Phase 5: User Story 4 — Final Release Gate, Documentation Refresh & 2.0.0 Cutover (Priority: P2)

**Goal**: Run all verification gates, confirm zero `temp/deepcode` references, refresh `.buddhi/docs/`, update `CHANGELOG.md` and `README.md`, and bump `pyproject.toml` to `2.0.0`.

**Independent Test**: All gate commands exit `0`, `pyproject.toml` version is `2.0.0`, and `uv run pytest` stays green after the bump.

- [x] T009 [US4] Run full verification gate via `terminal-runner` and record exact exit codes:
  - `uv run pytest`
  - `uv run ruff check .`
  - `uv run ruff format --check .`
  - `uv run mypy src/ tests/`
  - `buddhi scripts verify-a11y web-ui --src src`
  - `buddhi scripts ste-lint docs/deepcode-audit.md .buddhi/migration-guide.md`
  - Isolation scan confirming zero matches for `temp/deepcode` in `src/`, `web-ui/`, and `desktop/`.
- [x] T010 [US4] Resolve any lint, format, typing, test, or gate failures surfaced by T009 (if any) and re-run failing checks until green.
- [x] T011 [P] [US4] Update `CHANGELOG.md` with a `## [2.0.0] - 2026-12-21` section summarizing Phases 1–5 (SQLite + `sqlite-vec` core, LiteRT-LM daemon, `buddhi-mcp` v2 tools, TUI/Web/Desktop clients, and Phase 5 E2E verification).
- [x] T012 [P] [US4] Update `README.md` to document BuddhiAI CLI 2.0.0 commands (`buddhi daemon`, `buddhi tui`, `buddhi exec --json`), the 4 new `buddhi-mcp` tools, `web-ui/`, `desktop/`, and optional extras (`[core]`, `[daemon]`, `[tui]`, `[all]`).
- [x] T013 [US4] Run `buddhi docs build` (or `/document-codebase` refresh) via `terminal-runner` so `.buddhi/docs/` reflects the `core/`, `daemon/`, and `tui/` modules cleanly.
- [x] T014 [US4] Bump `version = "1.1.0"` to `version = "2.0.0"` in `pyproject.toml` and run `uv run pytest tests/e2e/test_phase1_scaffold.py` (or full `uv run pytest`) via `terminal-runner` to confirm zero regressions.

---

## Dependencies & Execution Order

- **Phase 1 (Setup)**: `T001` and `T002` run first (in parallel).
- **Phase 2 (US1)**: `T003` depends on `T002`; `T004` depends on `T003`.
- **Phase 3 (US2)**: `T005` depends on `T002` (can run in parallel with `T003`); `T006` depends on `T005`.
- **Phase 4 (US3)**: `T007` depends on `T002` (can run in parallel with `T003` and `T005`); `T008` depends on `T007`.
- **Phase 5 (US4)**: `T009`–`T010` depend on `T004`, `T006`, `T008`. `T011` and `T012` run in parallel after `T010`. `T013` runs after `T010`. `T014` runs strictly last after `T009`–`T013`.
