---
description: "Task list for Unified Capability Subgraph Retrieval & State Gating MCP Server"
---

# Tasks: Unified Capability Subgraph Retrieval & State Gating MCP Server

**Input**: Design documents from `.buddhi/specs/002-unified-capability-subgraph/`

**Prerequisites**: `plan.md`, `spec.md`

**Tests**: Included per `plan.md` verification plan covering SC-001 through SC-006.

**Organization**: Tasks are grouped by user story (`US1`–`US4`) so each slice can be implemented and validated independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Exact repository paths are included in every task

## Path Conventions

- Single Python package under `src/buddhi/` and test suites under `tests/`.
- Backend/CLI/MCP only — no `web-ui/` or `desktop/` UI/A11Y tasks in v1.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Create package skeletons, shared test fixtures, and configuration fields.

- [x] T001 Create `src/buddhi/capabilities/__init__.py` and `tests/fixtures/` directory skeleton matching `plan.md` layout
- [x] T002 [P] Add `capability_subgraph_mode: bool = False` and `capability_token_budget: int = 1500` to `BuddhiConfig` in `src/buddhi/config.py`
- [x] T003 [P] Create shared test helpers (`fake_stdio_mcp_server`, `seeded_capability_workspace`, `zero_egress_guard`) in `tests/fixtures/capability_fixtures.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Database schema, repository, domain models, embeddings, safety guards, and transport/security hardening that block all user stories.

**⚠️ CRITICAL**: Complete Phase 2 before starting any user story.

- [x] T004 Create checksum-verified SQLite migration `src/buddhi/storage/migrations/0002_capability_graph.sql` defining `STRICT` tables (`capability_nodes`, `capability_edges` with `PK(source_id, target_id, relation, origin)`, `capability_embeddings`, `capability_sessions`, `capability_invocation_traces`), `capability_fts` virtual table (`unicode61 remove_diacritics 2 tokenchars '_-'`), and active-scope/traversal/URI/transition indexes (no SQL triggers)
- [x] T005 [P] Define Pydantic v2 domain models (`CapabilityNode`, `CapabilityEdge`, `GatePolicy`, `GateDecision`, `SessionState`, `InvocationTrace`, `Tier1Stub`, `Tier2Payload`, `RetrievalQuery`, `RetrievalSubgraph`, `ExplainReport`, `DbCapabilityInput`, `SyncReport`) in `src/buddhi/capabilities/models.py`
- [x] T006 [P] Implement `EmbeddingProvider` protocol and pure-Python `TfidfNgramProvider` (word unigrams/bigrams + char 3–5-grams, cosine similarity, `array('f')` / sparse JSON encoding) in `src/buddhi/capabilities/embeddings.py`
- [x] T007 [P] Implement ingestion safety guards (`validate_capability_safety` enforcing symlink/Windows-junction `realpath().is_relative_to()`, dotfile exclusion, `..`/NUL/drive-letter rejection, 16 MiB content / 512-file / 64 KiB YAML frontmatter caps) and lightweight JSON Schema argument validator in `src/buddhi/capabilities/safety.py`
- [x] T008 Implement `CapabilityRepository` over `DatabaseManager` in `src/buddhi/storage/capability_repository.py` with atomic `write_tx()` node + `capability_fts` + embedding + `origin='explicit'` edge sync, `read_conn()` retrieval/neighbor/hydration queries, strict FTS5 query sanitization, deterministic scope precedence, session state CRUD, and `record_trace_and_update_transition()` (depends on T004, T005)
- [x] T009 [P] Harden `load_mcp_config` in `src/buddhi/agents_loader/mcp_config.py` to reject `url`, `oauth`, `endpoint`, `baseUrl`, `headers`, `auth`, and non-stdio transports (`http`, `https`, `sse`, `streamable-http`, `ws`, `wss`)
- [x] T010 [P] Harden `McpToolBridge` in `src/buddhi/core/tools/mcp_bridge.py` with minimal OS allowlist `_sanitized_env` (denylisting `BUDDHI_*`, `LD_PRELOAD`, `LD_LIBRARY_PATH`, `DYLD_*`, `PYTHONPATH`, `PYTHONSTARTUP`, `NODE_OPTIONS`, `*_PROXY`) and bounded subprocess stdout `StreamReader(limit=MAX_FRAME_BYTES)`
- [x] T011 [P] Extend `src/buddhi/agents_loader/parsers.py` and `src/buddhi/agents_loader/discovery.py` with `WorkflowAsset` (`parse_workflow_file`), `.agents/workflows/*.md` scanning, and `RuleAsset.metadata` frontmatter parsing
- [x] T012 [P] Update `src/buddhi/app_server/stdio.py` to skip writing responses for JSON-RPC notifications (`req.id is None`) and add optional thread/async-safe `notification_queue` with `asyncio.Lock` around stdout writes

**Checkpoint**: Foundation ready — storage, safety, embeddings, discovery, and hardened MCP bridge/stdio are in place.

---

## Phase 3: User Story 1 - Unified Capability Graph Ingestion & Lazy Subgraph Retrieval via MCP (Priority: P1) 🎯 MVP

**Goal**: Ingest `.agents/` assets and local stdio MCP tool schemas into SQLite and serve `capability_retrieve` (Tier-1 stubs via hybrid FTS5 + ISO wRRF + bipartite `owns` traversal) and `capability_hydrate` (Tier-2 full payloads with `version_hash`) through `buddhi mcp serve` with a constant meta-tool footprint (<1,000 tokens).

**Independent Test**: Run `buddhi mcp serve` over stdio against a workspace with 50+ skills/rules/tools; call `tools/list`, `capability_retrieve`, and `capability_hydrate`; confirm meta-tool footprint <1,000 tokens, ranked Tier-1 subgraph results, and on-demand Tier-2 hydration with live schema refresh.

### Tests for User Story 1

> **NOTE**: Write these tests FIRST and ensure they fail before implementing US1.

- [x] T013 [P] [US1] Write unit tests for FTS5 + TF-IDF ISO scoring, type-weighted wRRF fusion, offline fallback, and FTS5 injection hardening in `tests/unit/test_capability_scoring.py`
- [x] T014 [P] [US1] Write unit tests for 16 MiB / 512-file / 64 KiB YAML caps, symlink/junction escape rejection, dotfile filtering, remote MCP rejection, and hardened `_sanitized_env` in `tests/unit/test_capability_safety.py`
- [x] T015 [P] [US1] Write unit tests for bipartite `owns` parent traversal, cycle safety, and greedy token-budget packing (mandatory rules first, `budget_used`, `omitted_count`) in `tests/unit/test_capability_graph_traversal.py`
- [x] T016 [P] [US1] Write MCP protocol contract test verifying `tools/list` returns constant meta-tools totaling <1,000 tokens and `initialize`/`tools/call` framing in `tests/contract/test_mcp_capability_protocol.py`

### Implementation for User Story 1

- [x] T017 [US1] Implement `CapabilityIngestor` in `src/buddhi/capabilities/ingestion.py` ingesting `discover_agents_assets()`, `AGENTS.md`, frontmatter edges (`requires_skills`, `requires_agents`, `depends_on`, `applies_to_path`/`globs`, `mandatory`, `phase`), and isolated per-server `McpToolBridge.list_server_tools()` introspection (marking failed servers `status="unavailable"`), gated by workspace MCP SHA-256 trust approval (depends on T007, T008, T009, T010, T011)
- [x] T018 [US1] Implement `CapabilityRetriever` in `src/buddhi/capabilities/retrieval.py` with FTS5 BM25 + `EmbeddingProvider` cosine ISO, type-weighted wRRF, bipartite `owns` parent traversal, token-budgeted Tier-1 packing, and `explain()` diagnostics (depends on T006, T008)
- [x] T019 [US1] Implement `CapabilityGraphService` core facade (`sync_workspace`, `retrieve`, `hydrate` with mtime staleness refresh, `explain_retrieval`) in `src/buddhi/capabilities/service.py` and re-export from `src/buddhi/capabilities/__init__.py` (depends on T017, T018)
- [x] T020 [US1] Implement constant meta-tool schemas (<1,000 tokens) and RPC handlers (`capability_retrieve`, `capability_hydrate`, plus stubs for `capability_invoke`/`capability_state`) in `src/buddhi/mcp_server/capability_tools.py` (depends on T019)
- [x] T021 [US1] Extend `src/buddhi/mcp_server/server.py` to support `mode="capability"|"legacy"` (keeping `buddhi-mcp` default `mode="legacy"` for backward compatibility) and wire `AppContainer.capabilities` in `src/buddhi/core/container.py` (depends on T012, T020)
- [x] T022 [US1] Add `buddhi mcp serve [--mode capability|legacy] [--transport stdio]` and `buddhi mcp trust` commands in `src/buddhi/cli/app.py` (depends on T021)

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable via `tests/unit/test_capability_*.py` and `tests/contract/test_mcp_capability_protocol.py`.

---

## Phase 4: User Story 2 - State-Aware Gating & Dynamic Tool Dependency Expansion (Priority: P2)

**Goal**: Enforce fail-closed server-authoritative state gating on retrieval and execution (`capability_state`, `capability_invoke`), validate arguments and risk/approvals before proxying through `McpToolBridge`, and expand subgraphs with explicit dependency edges plus learned DTDR `co_occurs_with` transitions.

**Independent Test**: Seed phase-gated and completion-gated capabilities plus explicit/cycle dependency edges and historical traces; confirm `capability_invoke` blocks 100% of unsatisfied preconditions without spawning downstream MCP processes, transitions unlock execution, and DTDR boosts follow-up tools into top-5.

### Tests for User Story 2

- [x] T023 [P] [US2] Write unit tests for `StateGatingEngine` (phase allowlist transitions, active-file glob matching, prior completions, scope flags, server-authoritative `capability_state` anti-bypass) in `tests/unit/test_capability_gating.py`
- [x] T024 [P] [US2] Write end-to-end stdio integration test (`buddhi mcp serve` subprocess → `capability_state` → `capability_retrieve` → `capability_hydrate` → `capability_invoke` against `fake_stdio_mcp_server`, DTDR trace weight update, `zero_egress_guard`) in `tests/integration/test_capability_mcp_e2e.py`

### Implementation for User Story 2

- [x] T025 [US2] Implement fail-closed `StateGatingEngine` in `src/buddhi/capabilities/gating.py` enforcing phase allowlist transitions, workspace-confined `active_files`, server-authoritative `completed_capabilities`/approval flags, and structured `GateDecision` errors (depends on T005)
- [x] T026 [US2] Extend `ApprovalService.classify_risk` in `src/buddhi/core/approvals.py` to honor MCP `readOnlyHint`/`destructiveHint` + `gate_policy.risk_level`, default unannotated MCP tools to `MUTATING_WORKSPACE`, protect sensitive paths, and fail closed in headless stdio mode
- [x] T027 [US2] Integrate `StateGatingEngine` filtering and bounded DTDR expansion (explicit `requires_skill`/`requires_agent`/`depends_on` + learned `co_occurs_with` from `last_capability_id`, visited-set guarded, `max_depth <= 2`) into `src/buddhi/capabilities/retrieval.py` (depends on T018, T025)
- [x] T028 [US2] Implement `update_state()` (partitioning client-writable vs server-authoritative fields) and gated `invoke()` (live predicate re-check, JSON schema argument validation, `ApprovalService` + `HookTrustGate`, `McpToolBridge.call_tool`, `record_trace_and_update_transition`) in `src/buddhi/capabilities/service.py` (depends on T025, T026, T027)
- [x] T029 [US2] Wire full `capability_invoke` and `capability_state` handlers (binding `session_id` to the active connection) in `src/buddhi/mcp_server/capability_tools.py` (depends on T028)

**Checkpoint**: User Stories 1 and 2 work together with 100% fail-closed gating and DTDR dependency recall.

---

## Phase 5: User Story 3 - Database-Backed Capability Lifecycle & Live `.agents/` Hot-Sync (Priority: P3)

**Goal**: Support database-backed capability CRUD, versioning, enable/disable toggles, and deterministic precedence resolution via CLI alongside `<500ms` incremental `AgentsWatcher` hot-sync.

**Independent Test**: Add, update, version, and disable a DB-backed skill via `buddhi capability *` with no `.agents/` file on disk; verify retrieval/hydration reflects changes immediately; edit a `.agents/` file and confirm hot-sync updates the graph within `<500ms` under concurrent SQLite WAL access.

### Tests for User Story 3

- [x] T030 [P] [US3] Write integration tests for SQLite WAL concurrency (zero `SQLITE_BUSY`), FTS5 sync, DB-backed CRUD/versioning/enable toggles, precedence conflicts, and `buddhi capability *` CLI commands in `tests/integration/test_capability_storage_wal.py`
- [x] T031 [P] [US3] Write integration tests for `.agents/` + downstream MCP ingestion isolation (`status="unavailable"`), mid-turn edits refreshing `version_hash`, and `<500ms` `AgentsWatcher` incremental hot-sync in `tests/integration/test_capability_ingestion_hotsync.py`

### Implementation for User Story 3

- [x] T032 [US3] Extend `AgentsWatcher` in `src/buddhi/agents_loader/watcher.py` to track workspace `AGENTS.md` and emit optional `on_paths_changed: Callable[[set[Path]], Awaitable[None]]` for incremental updates
- [x] T033 [US3] Implement DB-backed capability CRUD (`upsert_db_capability`, `set_enabled`, `resolve_precedence` with conflict reporting) and path-scoped `sync_workspace(paths=...)` in `src/buddhi/capabilities/service.py` and `src/buddhi/capabilities/ingestion.py` (depends on T017, T019, T032)
- [x] T034 [US3] Create CLI module `src/buddhi/cli/capability_cmds.py` (`buddhi capability list|add|update|disable|sync|inspect|explain-retrieval`) and register `capability_app` in `src/buddhi/cli/app.py` (depends on T033)
- [x] T035 [US3] Wire `AgentsWatcher.on_paths_changed` in `src/buddhi/core/container.py` to trigger incremental `self.capabilities.sync_workspace(paths=...)` (depends on T032, T033)

**Checkpoint**: DB-backed capabilities and `<500ms` live `.agents/` hot-sync operate cleanly under concurrent WAL access.

---

## Phase 6: User Story 4 - `buddhi-cli` `AgentRunner` Integration & Dynamic Protocol Promotion (Priority: P4)

**Goal**: Integrate dynamic capability subgraph mode into `AgentRunner` with 70% context-pressure compaction, add optional `notifications/tools/list_changed` tool promotion, and add loopback-only HTTP/SSE transport (`127.0.0.1`).

**Independent Test**: Run `AgentRunner.run_turn` with `capability_subgraph_mode=True` on a 50+ `.agents/` workspace and confirm ≥85% prompt reduction and budget tightening at 70% context pressure; verify `notifications/tools/list_changed` emission/eviction and loopback `Host`/`Origin`/Bearer enforcement on `--transport http`.

### Tests for User Story 4

- [x] T036 [P] [US4] Write integration test for `AgentRunner.run_turn` dynamic capability mode vs eager mode and 70% `is_context_pressure` budget tightening / Tier-2 schema eviction in `tests/integration/test_agent_runner_capability_mode.py`
- [x] T037 [P] [US4] Expand `tests/contract/test_mcp_capability_protocol.py` with opt-in `notifications/tools/list_changed` promotion/eviction checks and loopback-only HTTP/SSE (`Host`, `Origin`, Bearer token, non-loopback bind rejection) tests

### Implementation for User Story 4

- [x] T038 [P] [US4] Gate `"testserver"` in `AuthManager.allowed_hosts()` behind an explicit test-only flag in `src/buddhi/app_server/auth.py`
- [x] T039 [US4] Implement loopback-only FastAPI HTTP/SSE transport (`POST /mcp`, `GET /mcp/sse`, strict `127.0.0.1` bind, `Authorization: Bearer` + `AuthManager` Host/Origin middleware) in `src/buddhi/mcp_server/http_transport.py` (depends on T038)
- [x] T040 [US4] Add optional `--promote-tools` session promotion registry emitting `notifications/tools/list_changed` on `capability_hydrate` and evicting stale tools on phase change or budget pressure in `src/buddhi/mcp_server/capability_tools.py` and `src/buddhi/mcp_server/server.py`, and wire `--transport http --host --port --promote-tools` in `src/buddhi/cli/app.py` (depends on T012, T029, T039)
- [x] T041 [US4] Integrate opt-in `capability_subgraph_mode` into `AgentRunner.build_system_prompt()` and `AgentRunner.run_turn()` in `src/buddhi/core/agent_runner.py` (injecting meta-tools + retrieved Tier-1 subgraph, routing `capability_invoke` through `ApprovalService`, tightening budget and evicting stale Tier-2 schemas at 70% `is_context_pressure`) (depends on T002, T028)

**Checkpoint**: All four user stories (`US1`–`US4`) are complete and independently verified.

---

## Phase 7: Polish, Benchmarks & Cross-Cutting Verification

**Purpose**: Validate quantitative success criteria (`SC-001`–`SC-006`), run full regression/lint/type checks, and capture docs/smoke validation.

- [x] T042 [P] Create benchmark suite `tests/benchmarks/test_capability_benchmarks.py` (`@pytest.mark.benchmark`) asserting SC-001 (≥85% token reduction on 50+ asset workspace), SC-002 (<100ms p95 retrieval over 500 nodes / 2,000 edges), and SC-004 (≥95% recall@5 with <10% irrelevant tool injection)
- [x] T043 Run full verification suite via `uv run pytest`, `uv run pytest tests/benchmarks/test_capability_benchmarks.py -m benchmark -v`, `uv run ruff check src tests`, and `uv run mypy src` — resolve any lint, type, or test failures
- [ ] T044 [P] Refresh OKF docs via `/document-codebase` for new `src/buddhi/capabilities/` and modified modules, and run a final security/egress audit verifying zero outbound network calls under `zero_egress_guard`

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)** → no dependencies.
- **Phase 2 (Foundational)** → depends on Phase 1; **blocks** Phases 3–6.
- **Phase 3 (US1 — P1 MVP)** → depends on Phase 2.
- **Phase 4 (US2 — P2)** → depends on Phase 2 and US1 retrieval/service/MCP scaffolding (`T018`–`T021`).
- **Phase 5 (US3 — P3)** → depends on Phase 2 and US1 ingestion/service (`T017`, `T019`).
- **Phase 6 (US4 — P4)** → depends on Phase 2 and US2 `capability_invoke`/`capability_state` (`T028`, `T029`).
- **Phase 7 (Polish & Benchmarks)** → depends on desired user stories completing.

### Parallel Opportunities
- Setup: `T002`, `T003` run in parallel with `T001`.
- Foundational: `T005`, `T006`, `T007`, `T009`, `T010`, `T011`, `T012` touch distinct files and run in parallel alongside `T004`.
- Within each User Story: all `[P]` test tasks run in parallel before implementation.
- `US3` (DB CRUD & hot-sync) and `US2` (Gating & DTDR) touch largely separate modules after `US1` lands.
- `T038` (`auth.py`) runs in parallel with `US4` test tasks `T036` and `T037`.

---

## Implementation Strategy

1. **MVP First**: Complete Phases 1 → 2 → 3 (`US1`), stop and validate `tests/unit/test_capability_*.py` and `tests/contract/test_mcp_capability_protocol.py`.
2. **Incremental Delivery**: Add `US2` (gating + DTDR) → validate → add `US3` (DB CRUD + `<500ms` hot-sync) → validate → add `US4` (`AgentRunner` + `list_changed` + HTTP/SSE) → validate → run Phase 7 benchmarks & full `AGENTS.md` checks.
