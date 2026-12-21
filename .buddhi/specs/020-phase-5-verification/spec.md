# Feature Specification: Phase 5 — Verification, Migration Cutover & End-to-End Testing

**Feature Branch**: `020-phase-5-verification`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "implement Phase 5 Verification, Migration Cutover & End-to-End Testing of `.buddhi/migration-guide.md`"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Lazy Tool Attention Token-Reduction Benchmark (Priority: P1)

As a BuddhiAI CLI 2.0 maintainer, I want an automated end-to-end benchmark that compares eager schema injection against two-phase lazy attention routing (`buddhi_attention_route` + `buddhi_load_schema`) across the full catalog of Buddhi tools and skills (~30+ nodes), so I can prove the core context-efficiency invariant before cutting over to 2.0.

**Why this priority**: Lazy tool attention is the primary mechanism that keeps Gemma 4 E4B and Antigravity within strict token budgets. Measuring this directly in `tests/e2e/` provides immediate, standalone verification value with zero external dependencies.

**Independent Test**: Run `uv run pytest tests/e2e/test_lazy_attention_savings.py`. It populates a temporary `.buddhi/core.db` with all registered MCP tools and `.agents/skills/*/SKILL.md` nodes (at least 30 capability nodes), compares serialized token payload size of eager injection versus Phase 1 routing (`top_k=3`) plus Phase 2 schema load (`[top_1]`), and passes only when per-turn schema token reduction is at least `70%`.

**Acceptance Scenarios**:

1. **Given** a temp workspace with `core.db` populated via `sync_capabilities_to_core` containing all repository tools and skills (≥30 nodes), **When** the benchmark computes eager payload tokens vs. `execute_attention_route(query, top_k=3)` + `execute_load_schema([top_1])`, **Then** total token count of the lazy path is reduced by at least `70%` compared to eager injection.
2. **Given** Phase 1 results returned by `execute_attention_route`, **When** the JSON payload is inspected, **Then** no item contains `payload_json` or full `SKILL.md` bodies.
3. **Given** a specific `node_id` from Phase 1 results, **When** `execute_load_schema([node_id])` is called, **Then** only that node's full schema/content is returned.

---

### User Story 2 - End-to-End Delegated Task Contract (Priority: P1)

As an Antigravity user delegating bounded fixes to Gemma 4 E4B via `buddhi_delegate_task`, I want automated end-to-end tests covering both the passing verification path and the retry-exhaustion escalation path, so I can rely on the delegation contract to never claim success without a passing `verify_cmd` and never flood parent context on failure.

**Why this priority**: The pass/escalate delegation contract is the central runtime promise of BuddhiAI CLI 2.0 (`migration-guide.md` Invariant 4 and Step 5.2). Testing both paths end-to-end with deterministic `MockLiteRTAdapter` fixtures guarantees CI reliability without requiring local Gemma 4 E4B weights.

**Independent Test**: Run `uv run pytest tests/e2e/test_delegation_contract.py`. It executes both pass and escalation scenarios against a real temporary workspace, real `CoreDatabase`, real `GoalRunner`, and real `pytest` subprocess execution using `MockLiteRTAdapter` (plus an optional opt-in live smoke test gated by environment variable / pytest marker for real LiteRT-LM weights).

**Acceptance Scenarios**:

1. **Given** a temp workspace with a failing unit test and target source file, **When** `delegate_task_dict` runs with `verify_cmd="pytest ..."` and a deterministic `MockLiteRTAdapter` that fixes the defect, **Then** the returned dict has `status == "passed"`, a non-empty `diff_summary`, and `verification_output` confirming exit code `0`, and `task_runs` in `core.db` records `status = 'passed'`.
2. **Given** a temp workspace with an unsolvable constraint and `max_attempts=2`, **When** `delegate_task_dict` runs against a `MockLiteRTAdapter` that cannot satisfy `verify_cmd`, **Then** the returned dict has `status == "escalated"`, `attempts == 2`, and a compact `last_error_summary` bounded within a defined character/token cap.
3. **Given** a live local Gemma 4 E4B environment when the opt-in live smoke marker is enabled, **When** `pytest -m live_litert tests/e2e/test_delegation_contract.py` is run, **Then** it exercises the real `LiteRTLMAdapter`; when not enabled, the live test skips cleanly with an explicit reason instead of failing CI.

---

### User Story 3 - Multi-Surface Live Daemon Concurrency (Priority: P2)

As a user operating BuddhiAI CLI 2.0 across multiple clients simultaneously, I want an automated concurrency test that starts a single local JSON-RPC/WS daemon (`127.0.0.1` on an ephemeral port) and connects concurrent clients simulating the TUI (`DaemonWSClient`), Web UI (HTTP/WS RPC client), Desktop sidecar health/stream consumer, and `buddhi-mcp` delegation (`delegate_task_dict` hitting the running daemon), so I can verify real-time event fan-out and WAL persistence without `SQLITE_BUSY` errors.

**Why this priority**: Multi-surface concurrency proves Phases 2, 3, and 4 integrate cleanly over the shared `.buddhi/core.db` substrate and single daemon process. It is independent of the benchmark and delegation-unit contract tests.

**Independent Test**: Run `uv run pytest tests/e2e/test_multi_surface_concurrency.py`. It launches a real local daemon instance, connects multiple WebSocket listeners plus HTTP RPC clients simultaneously, submits tasks via `task.submit` and `buddhi_delegate_task`, asserts every connected WebSocket client receives `task.stream` notifications, and asserts zero `SQLITE_BUSY` or unhandled persistence errors occur in `core.db`.

**Acceptance Scenarios**:

1. **Given** a live daemon started on `127.0.0.1` with a temp workspace `.buddhi/core.db`, **When** concurrent WebSocket clients (representing TUI, Web UI, and Desktop consumers) connect and a task is submitted via `task.submit` or `delegate_task_dict`, **Then** all connected clients receive `task.stream` events for the task lifecycle phases (`context`, `reason`, `tool`, `verify`).
2. **Given** concurrent reads (`graph.query`, `memory.search`, `daemon.health`) and writes (`session.create`, `task.submit`) from multiple clients alongside a `sync_code_graph_to_core` run, **When** all operations complete, **Then** zero `SQLITE_BUSY` errors are raised and every submitted task is persisted in `task_runs`.
3. **Given** a Desktop sidecar build-from-source check, **When** optional opt-in live desktop smoke testing is skipped in headless CI, **Then** the automated WebSocket/HTTP daemon contract still covers the desktop client's RPC protocol surface.

---

### User Story 4 - Final Release Gate, Documentation Refresh & 2.0.0 Cutover (Priority: P2)

As the repository owner cutting over from `buddhi-cli` v1.1.0 to **BuddhiAI CLI 2.0.0**, I want the full verification gate executed with recorded exit codes, `.buddhi/docs/` refreshed for `core/`, `daemon/`, and `tui/`, `README.md` and `CHANGELOG.md` updated for 2.0.0, zero references to `temp/deepcode` confirmed, and `pyproject.toml` bumped to `2.0.0`, so the release is reproducible, grounded, and ready to ship.

**Why this priority**: Cutover completes the migration guide safely after Stories 1–3 prove runtime behavior. It ensures documentation, package metadata, static gates, and accessibility checks match what ships.

**Independent Test**: Run the full verification command suite via `terminal-runner` (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/ tests/`, `buddhi scripts verify-a11y web-ui --src src`, `buddhi scripts ste-lint docs/deepcode-audit.md .buddhi/migration-guide.md`, and the `temp/deepcode` reference check) and verify `pyproject.toml` version is `2.0.0`, `CHANGELOG.md` has a `2.0.0` section, `README.md` documents 2.0 commands, and `.buddhi/docs/` reflects the new modules.

**Acceptance Scenarios**:

1. **Given** all Phase 5 E2E tests are implemented, **When** `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy src/ tests/` execute, **Then** all commands exit with code `0` and zero regressions across existing v1 and Phase 1–4 tests.
2. **Given** the `web-ui/` surface and migration docs, **When** `buddhi scripts verify-a11y web-ui --src src` and `buddhi scripts ste-lint docs/deepcode-audit.md .buddhi/migration-guide.md` execute, **Then** exit codes and findings are recorded and any blocking failures are resolved.
3. **Given** all gates pass, **When** the cutover updates are applied, **Then** `pyproject.toml` reports `version = "2.0.0"`, `CHANGELOG.md` documents the `2.0.0` release entries, `README.md` covers the 2.0 CLI/daemon/TUI/Web/Desktop architecture, and `/document-codebase` refreshes `.buddhi/docs/` for `core/`, `daemon/`, and `tui/`.

---

### Edge Cases

- **Missing `sqlite-vec` or optional extras**: If a test runs in an environment without `core`/`daemon` extras installed, tests must emit a clear diagnostic or skip cleanly rather than failing with opaque import errors.
- **No `temp/deepcode` coupling**: Automated grep/scan across `src/`, `web-ui/`, and `desktop/` must confirm zero runtime, import, or build references to `temp/deepcode`.
- **Concurrent `tree-graph.db` sync during live daemon activity**: Triggering `sync_code_graph_to_core` while `task_runs` writes are active must not trigger `SQLITE_BUSY` or corrupt `core.db` WAL state.
- **Escalation summary size cap**: Large `verify_cmd` stdout/stderr failures must be compressed via RTK/truncation so `last_error_summary` never exceeds the bounded cap returned to Antigravity.
- **Windows path and port handling**: Concurrency tests must bind to `127.0.0.1` with ephemeral port `0` (or free port) and clean up daemon tasks and temp SQLite WAL/SHM files reliably on Windows.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Test suite MUST include `tests/e2e/test_lazy_attention_savings.py` populating `core.db` with all registered MCP tools and `.agents/skills/*/SKILL.md` nodes (≥30 capability nodes) and measuring serialized token payloads of eager injection vs. `execute_attention_route(query, top_k=3)` + `execute_load_schema([top_1])`.
- **FR-002**: The lazy attention benchmark MUST assert at least `70%` per-turn schema token reduction and verify Phase 1 output omits `payload_json`.
- **FR-003**: Test suite MUST include `tests/e2e/test_delegation_contract.py` exercising `delegate_task_dict` / `GoalRunner` end-to-end on a temp workspace for both `passed` (failing test fixed, exit code `0`, non-empty `diff_summary`) and `escalated` (unsolvable constraint, `attempts == max_attempts`, bounded `last_error_summary`) paths.
- **FR-004**: Automated CI tests MUST run deterministically using `MockLiteRTAdapter` without requiring Gemma 4 E4B weights or Tauri desktop binaries; optional live smoke tests MUST be opt-in via pytest marker / env var and skip cleanly when disabled.
- **FR-005**: Test suite MUST include `tests/e2e/test_multi_surface_concurrency.py` launching one local daemon process/server and connecting concurrent WebSocket and HTTP clients simulating TUI (`DaemonWSClient`), Web UI, Desktop sidecar, and `buddhi-mcp` delegation (`delegate_task_dict`).
- **FR-006**: The concurrency test MUST assert `task.stream` event delivery to all connected WebSocket clients, clean persistence of all submitted tasks in `task_runs`, and zero `SQLITE_BUSY` errors during concurrent read/write/graph-sync activity.
- **FR-007**: Cutover MUST execute and record exit codes for: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/ tests/`, `buddhi scripts verify-a11y web-ui --src src`, `buddhi scripts ste-lint docs/deepcode-audit.md .buddhi/migration-guide.md`, and zero `temp/deepcode` references in `src/`, `web-ui/`, and `desktop/`.
- **FR-008**: Cutover MUST update `README.md`, `CHANGELOG.md`, run `/document-codebase` to refresh `.buddhi/docs/` for `core/`, `daemon/`, and `tui/`, and bump `pyproject.toml` `version` from `1.1.0` to `2.0.0`.
- **FR-009**: If `tests/e2e/test_phase1_scaffold.py` or any existing test asserts version metadata or CLI output impacted by the `2.0.0` bump, those tests MUST remain green with no v1 regressions.
- **FR-010**: Accessibility gate for `web-ui/` MUST maintain WCAG 2.2 AA compliance verified by `buddhi scripts verify-a11y web-ui --src src`. (No new UI views are introduced in Phase 5.)

### Key Entities

- **Capability Node (`graph_nodes`)**: Indexed MCP tool (`kind='tool'`), skill (`kind='skill'`), or agent (`kind='agent'`) storing compact `summary` for Phase 1 routing and full `payload_json` for Phase 2 lazy loading.
- **Task Run (`task_runs`)**: Persisted `/goal` delegation record tracking `parent_source`, `goal`, `verify_cmd`, `status` (`running` | `passed` | `escalated`), `attempts`, `max_attempts`, `last_diff`, and compact `last_error_summary`.
- **Daemon Stream Event (`task.stream`)**: JSON-RPC 2.0 WebSocket notification broadcast to all connected surfaces with `{task_id, phase, token_usage, log_line}`.
- **Release Gate Receipt**: Recorded exit codes and summary outputs for pytest, ruff, mypy, `verify-a11y`, `ste-lint`, and `temp/deepcode` isolation checks.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `test_lazy_attention_savings.py` proves `≥ 70%` per-turn schema token reduction over eager injection across ≥ 30 capability nodes.
- **SC-002**: `test_delegation_contract.py` passes both `passed` and `escalated` contracts deterministically with `0` flaky failures and bounded `last_error_summary` size on escalation.
- **SC-003**: `test_multi_surface_concurrency.py` delivers `task.stream` notifications to all connected concurrent clients with `0` `SQLITE_BUSY` errors.
- **SC-004**: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy src/ tests/` all exit with code `0`.
- **SC-005**: `buddhi scripts verify-a11y web-ui --src src` passes WCAG 2.2 AA checks and zero references to `temp/deepcode` exist under `src/`, `web-ui/`, or `desktop/`.
- **SC-006**: `pyproject.toml` is bumped to `2.0.0`, `README.md` and `CHANGELOG.md` reflect 2.0.0, and `.buddhi/docs/` is refreshed for `core/`, `daemon/`, and `tui/`.

## Assumptions

- Phases 1–4 (`016-phase-1-reference`, `017-phase-2-sqlite`, `018-phase-3-litert`, `019-multi-surface-clients`) are already implemented in the repository.
- Live Gemma 4 E4B LiteRT-LM weights and interactive Tauri v2 desktop window launches are not guaranteed in headless CI; deterministic `MockLiteRTAdapter` and HTTP/WS protocol clients satisfy automated CI gates, with opt-in live markers for local validation.
- No new UI components or design-token changes are planned in Phase 5; existing `web-ui/` surfaces are verified via `buddhi scripts verify-a11y`.
- `pyproject.toml` version bump to `2.0.0` is performed only after all E2E and regression checks pass.
