---
description: "Task list for Unified Capability Subgraph Retrieval & State Gating MCP Server (v2.0.0)"
---

# Tasks: Unified Capability Subgraph Retrieval & State Gating MCP Server (v2.0.0)

**Input**: Design documents from `.buddhi/specs/001-unified-capability-subgraph/`

**Prerequisites**: [plan.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/001-unified-capability-subgraph/plan.md) (required), [spec.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/001-unified-capability-subgraph/spec.md) (required)

**Tests**: Included for every user story to verify acceptance scenarios and all 7 measurable success criteria (`SC-001`–`SC-007`).

**Organization**: Tasks are grouped by user story (`US1`–`US5`) so each story is an independently testable increment. No UI/A11Y tasks apply (headless CLI + StdIO MCP server).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story identifier (`US1`–`US5`) from `spec.md`
- Exact repository-relative file paths are included in every task

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize clean-slate v2.0.0 package metadata, repo hygiene, directory layout, and shared test fixtures.

- [ ] T001 Replace `pyproject.toml` with lean v2.0.0 dependencies (`mcp[cli]>=1.2.0,<2.0.0`, `typer>=0.12.0`, `pyyaml>=6.0.2`, `pathspec>=0.12.0`, `rich>=13.9.0`, `tree-sitter>=0.24.0`, core language grammars, `igraph>=0.11.0`; dev: `pytest`, `pytest-asyncio`, `ruff`, `mypy`, `types-PyYAML`; scripts: `buddhi`, `buddhi-mcp`) and drop Pelican, RTK, FastAPI, Textual, and a11y/contrast dependencies
- [ ] T002 [P] Create lean v2.0.0 project manifest `AGENTS.md` documenting build, lint, typecheck, and test commands (`uv sync`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run mypy src`, `uv run pytest -m "not live_llm"`)
- [ ] T003 [P] Clean root `.gitignore` (remove dropped `rtk`/frontend/Tauri entries; keep `.buddhi/specs/` and minimal `.agents/` trackable) and create package skeleton `__init__.py` files under `src/buddhi/{core,capabilities,codegraph,memory,sdd,mcp,cli}/`
- [ ] T004 [P] Create shared pytest configuration and fixtures in `tests/conftest.py` (`isolated_buddhi_home`, `seeded_capability_db`, `v1_1_0_repo`, `mock_litert_server`, `mcp_stdio_client`)
- [ ] T005 [P] Build frozen reference fixture snapshot in `tests/fixtures/v1_1_0_catalog/` and `tests/fixtures/benchmark_tasks.json` (>=20 multi-step coding tasks with ground-truth target IDs, phases, file domains, and mandatory dependency edges)

**Checkpoint**: Clean v2.0.0 package installs via `uv sync`, `ruff`/`mypy` pass on skeleton, and shared test fixtures are ready.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Layer 0 contracts, SQLite capability graph store, stock catalog assets, and FastMCP entrypoint that MUST exist before user stories start.

**WARNING**: No user story work can begin until this phase is complete.

- [ ] T006 [P] Implement core dataclasses and enums in `src/buddhi/core/models.py` (`CapabilityNode`, `CapabilityEdge`, `CapabilityResource`, `StatePreconditions`, `ExecutionState`, `DiscoveryHit`, `SubgraphBundle`, `MigrationReport`)
- [ ] T007 [P] Implement runtime config and safety constants in `src/buddhi/core/config.py` (`BUDDHI_HOME`, `BUDDHI_CAPABILITIES_DB`, LiteRT-LM endpoint defaults, max 20 resources, 128 KiB/resource, 256 KiB body, 512 KiB total, 32 edges, `MAX_TRAVERSAL_DEPTH = 4`)
- [ ] T008 [P] Implement path/scope helpers in `src/buddhi/core/paths.py`, canonical SHA-256 hashing in `src/buddhi/core/hashing.py`, and deterministic token estimator in `src/buddhi/core/tokens.py`
- [ ] T009 [P] Implement validation and security helpers in `src/buddhi/core/security.py` (slug regex `^[a-z0-9][a-z0-9_-]{0,63}$`, Windows reserved-name blocking, POSIX relative-path sanitization, MIME allowlist, NUL rejection, secret-pattern scanning, safe FTS5 `MATCH` tokenization)
- [ ] T010 Implement SQLite3 capability graph store in `src/buddhi/capabilities/store.py` (`STRICT` tables, `WAL`, `synchronous=NORMAL`, `busy_timeout=5000`, `foreign_keys=ON`, `trusted_schema=OFF`, `BEGIN IMMEDIATE` writes with 4-attempt Windows lock retry, stable `seq_id` external-content `capabilities_fts` + sync triggers, scope precedence `repo:<id>` > `global`, resource caps, and mandatory-edge DAG cycle detection via recursive CTE)
- [ ] T011 Populate builtin v2.0.0 capability catalog under `src/buddhi/assets/catalog/` (skills, rules, workflows, subagent playbooks, tool entries adapted from `git show v1.1.0:` with dependency edges and state preconditions) and minimal bootstrap assets under `src/buddhi/assets/bootstrap/` (8 SDD slash-command skills, lean hooks, SDD templates, `buddhi-mcp.md` rule)
- [ ] T012 Implement stock catalog loader and idempotent seeder in `src/buddhi/capabilities/catalog.py` (never overwrites `user`, `migrated`, or `agent-staged` nodes)
- [ ] T013 Implement unit tests for core store schema, FTS5 sync triggers, scope precedence, and Windows lock/concurrency safety in `tests/unit/test_store_schema.py` and `tests/unit/test_token_estimator.py`
- [ ] T014 Implement CLI root `src/buddhi/cli/app.py` and FastMCP StdIO entrypoint `src/buddhi/mcp/server.py` (plus `src/buddhi/cli/cmd_mcp.py`) parsing `--root`, `--db-path`, and `--capabilities-db`

**Checkpoint**: Foundation ready — `~/.buddhi/capabilities.db` initializes, seeds idempotently, and `buddhi-mcp` starts cleanly over StdIO.

---

## Phase 3: User Story 1 - Two-Phase Lazy Capability Subgraph Retrieval via MCP (Priority: P1) MVP

**Goal**: Deliver Phase 1 compact summary discovery (`FTS5 BM25` + type-specific `wRRF`), Phase 2 cycle-safe bounded BFS subgraph loading within explicit token budgets, and dynamic database-backed `buddhi://` MCP Resources.

**Independent Test**: Seed the catalog, call `buddhi_discover_capabilities` over StdIO MCP and confirm compact summaries only, call `buddhi_load_capabilities` on the top match and confirm full body + transitive mandatory deps within budget, and read `buddhi://capability/<type>/<name>` directly from SQLite.

### Tests for User Story 1

- [ ] T015 [P] [US1] Write unit tests for FTS5 BM25 ranking, type-specific wRRF fusion, and deterministic tie-breaking in `tests/unit/test_fts_wrrf.py`
- [ ] T016 [P] [US1] Write unit tests for Phase 2 BFS traversal, cycle/depth guards, mandatory vs optional hints, and tight-budget truncation notices in `tests/unit/test_subgraph_loader.py`
- [ ] T017 [P] [US1] Write StdIO MCP contract test for `buddhi://capabilities/index`, `buddhi://capability/{type}/{name}`, and resource URIs in `tests/contract/test_mcp_resources.py`

### Implementation for User Story 1

- [ ] T018 [US1] Implement Phase 1 FTS5 + type-specific wRRF (`k=60`) ranking and Phase 2 bounded cycle-safe BFS + token-budget packer in `src/buddhi/capabilities/retrieval.py`
- [ ] T019 [US1] Implement `buddhi_discover_capabilities` and `buddhi_load_capabilities` MCP tools in `src/buddhi/mcp/tools_capabilities.py` and register them in `src/buddhi/mcp/server.py`
- [ ] T020 [US1] Implement dynamic MCP Resources (`buddhi://capabilities/index`, `buddhi://capability/{type}/{name}`, `buddhi://capability/{type}/{name}/resource/{rel_path}`, `buddhi://state/current`) with URL-decode-once validation in `src/buddhi/mcp/resources.py` and register them in `src/buddhi/mcp/server.py`
- [ ] T021 [US1] Write end-to-end two-phase StdIO MCP flow test in `tests/contract/test_mcp_two_phase_flow.py`

**Checkpoint**: US1 MVP works independently — full two-phase lazy capability retrieval and database-backed MCP Resources run end-to-end over StdIO.

---

## Phase 4: User Story 2 - State-Aware Gating & Dynamic Tool Dependency Retrieval (Priority: P2)

**Goal**: Enforce Tool Attention state preconditions (`phase`, `file_globs`, `required_prereqs`, `excluded_phases`) and Dynamic Tool Dependency Retrieval (DTDR) boosts conditioned on unfolding `ExecutionState`.

**Independent Test**: Set state to an implementation phase touching frontend files, verify strict gating returns 0% ineligible capabilities (with optional gate reasons), then transition state via `buddhi_set_state` and verify dependent review/verify capabilities rank higher automatically.

### Tests for User Story 2

- [ ] T022 [P] [US2] Write parametrized state-gating tests asserting 0% false pass-through (`SC-004`) and gate-reason transparency in `tests/unit/test_state_gating.py`
- [ ] T023 [P] [US2] Write DTDR recency-decay (`gamma=0.75`) and `transitions_to` / `requires_*` / error-outcome boosting tests in `tests/unit/test_dtdr_ranking.py`

### Implementation for User Story 2

- [ ] T024 [P] [US2] Implement `ExecutionState` session tracker (in-memory + SQLite `execution_states` snapshot persistence) in `src/buddhi/capabilities/session.py`
- [ ] T025 [P] [US2] Implement Tool Attention state-gate evaluator in `src/buddhi/capabilities/gating.py`
- [ ] T026 [US2] Integrate state gating and DTDR graph boosts into `src/buddhi/capabilities/retrieval.py` (including Phase 2 feedback appending loaded IDs to `ExecutionState.loaded_ids`)
- [ ] T027 [US2] Add `buddhi_set_state` MCP tool in `src/buddhi/mcp/tools_capabilities.py` and extend `tests/contract/test_mcp_two_phase_flow.py` to cover state transition -> follow-up discovery

**Checkpoint**: US1 and US2 work together cleanly — out-of-phase/domain capabilities are strictly gated and next-step dependencies surface dynamically.

---

## Phase 5: User Story 3 - Global Graph Initialization & Legacy `.agents/` Repo Migration via `buddhi init` (Priority: P3)

**Goal**: Provide idempotent `buddhi init` that seeds `~/.buddhi/capabilities.db`, preserves SDD slash-command workflows in a minimal `.agents/` bootstrap, safely migrates/removes legacy `v1.1.0` non-SDD files with two-phase commit and `--dry-run`, and supports `--exclude` / `--exclude-all`.

**Independent Test**: Run `buddhi init --dry-run` (assert zero disk writes), then `buddhi init` on `v1_1_0_repo` (with 1 custom skill, 1 modified rule, and 1 malformed skill). Verify global seeding, custom/modified import, legacy deletion, 8 SDD skills + malformed file preserved, `mcp_config.json` intact, and second run idempotency.

### Tests for User Story 3

- [ ] T028 [P] [US3] Write fresh-repo initialization test in `tests/integration/test_buddhi_init_fresh.py`
- [ ] T029 [P] [US3] Write legacy `v1.1.0` migration, malformed-file preservation, symlink/junction refusal, `--dry-run`, `--exclude`/`--exclude-all`, and idempotency tests (`SC-006`) in `tests/integration/test_buddhi_init_migration.py`

### Implementation for User Story 3

- [ ] T030 [US3] Implement safe `v1.1.0` `.agents/` scanner, `yaml.safe_load` parser, `.casefold()` SDD allowlist, symlink/junction guard, two-phase DB-commit-before-delete engine, and `MigrationReport` builder in `src/buddhi/capabilities/migrate.py`
- [ ] T031 [US3] Implement lean SDD scaffolding service (`create`, `setup-plan`, `setup-tasks`, `check`) in `src/buddhi/sdd/service.py` and CLI wrapper `src/buddhi/cli/cmd_sdd.py`
- [ ] T032 [US3] Implement `buddhi init` (`--repo`, `--global-db`, `--dry-run`, `--no-graph`, `--exclude`, `--exclude-all`, `--enable-embeddings`) with atomic `mcp_config.json` merge (`.bak` on malformed JSON) and `.buddhi/.gitignore` / `.agents/.gitignore` writers in `src/buddhi/cli/cmd_init.py` and register in `src/buddhi/cli/app.py`

**Checkpoint**: US3 verified — fresh repos bootstrap minimally and legacy `v1.1.0` repos migrate with zero data loss and intact SDD workflows.

---

## Phase 6: User Story 4 - Hybrid Local Retrieval with Optional LiteRT-LM CLI Embeddings (Priority: P4)

**Goal**: Add optional pluggable local embeddings via user-run `litert-lm serve` (`/v1/embeddings`) with EmbeddingGemma task prefixes, content-hash vector caching, SSRF/loopback guardrails, ISO cosine fusion in wRRF, and silent fail-open to FTS5.

**Independent Test**: Run paraphrase queries with LiteRT-LM disabled (confirm zero errors, FTS5 mode) and with `mock_litert_server` enabled (confirm cached embeddings, ISO+wRRF recall lift, and timeout/500 fail-open).

### Tests for User Story 4

- [ ] T033 [P] [US4] Write unit tests for embedding cache hit/miss, EmbeddingGemma task prefixes, SSRF loopback URL validation, finite-vector checks, and timeout/error fail-open in `tests/unit/test_embedding_provider.py`
- [ ] T034 [P] [US4] Write integration test comparing FTS5-only vs `mock_litert_server` hybrid ISO+wRRF recall lift and 503/timeout fallback in `tests/integration/test_hybrid_embeddings.py`

### Implementation for User Story 4

- [ ] T035 [US4] Implement stdlib HTTP `EmbeddingProvider` for `litert-lm serve` (`/v1/embeddings`) with `socket.getaddrinfo` loopback verification, `trust_env=False`, no redirects, connect 0.5s / read 1.5s timeouts, 1 MiB response cap, and fail-open diagnostics in `src/buddhi/capabilities/embeddings.py`
- [ ] T036 [US4] Wire ISO cosine similarity ranking and `(w_lex, w_graph)` renormalization into `src/buddhi/capabilities/retrieval.py` (including `diagnostics.mode` = `"hybrid"` | `"fts5"` and optional `fallback_note`)

**Checkpoint**: US4 verified — offline FTS5 baseline remains zero-dependency while optional LiteRT-LM CLI unlocks local hybrid ISO retrieval.

---

## Phase 7: User Story 5 - Dynamic Capability Authoring, Lifecycle Management & Lean Core MCP Tools (Priority: P5)

**Goal**: Enable validated capability mutations via MCP and `buddhi capabilities` CLI, plus clean-slate lean code-graph (`buddhi generate`, `buddhi_graph`, `buddhi_search`, `buddhi_read`) and OKF v0.2 memory (`buddhi_memory`) from the same single MCP server.

**Independent Test**: Upsert a custom skill with embedded resource (assert oversized/cyclic payloads rejected), query it immediately, run `buddhi generate`, and verify all 8 MCP tools (`buddhi_graph`, `buddhi_search`, `buddhi_read`, `buddhi_memory` + 4 capability tools) work with zero `check_contrast`/`verify_a11y` tools registered.

### Tests for User Story 5

- [ ] T037 [P] [US5] Write mutation validation tests (file/byte caps, MIME allowlist, secret scan, builtin overwrite guard, mandatory-edge cycle rejection) in `tests/unit/test_mutations_validation.py`
- [ ] T038 [P] [US5] Write StdIO MCP tool registry schema test and lean dependency footprint test (`SC-007`) in `tests/contract/test_mcp_tools_schema.py` and `tests/contract/test_packaging_footprint.py`
- [ ] T039 [P] [US5] Write CLI workflow integration test for `buddhi generate`, `buddhi sdd`, and `buddhi capabilities` plus multi-process WAL concurrency test in `tests/integration/test_sdd_and_codegraph.py` and `tests/integration/test_concurrent_sessions.py`

### Implementation for User Story 5

- [ ] T040 [P] [US5] Implement `buddhi_upsert_capability` MCP tool in `src/buddhi/mcp/tools_capabilities.py`
- [ ] T041 [P] [US5] Implement `buddhi capabilities` CLI (`list`, `search`, `show`, `add`, `remove`, `reindex`, `validate`) in `src/buddhi/cli/cmd_capabilities.py` and register in `src/buddhi/cli/app.py`
- [ ] T042 [P] [US5] Implement lean clean-slate code-graph package (`src/buddhi/codegraph/{languages,extractor,builder,store,analyze,search}.py`) with `STRICT` SQLite + `nodes_fts` and CLI `src/buddhi/cli/cmd_generate.py`
- [ ] T043 [P] [US5] Implement lean OKF v0.2 project memory package in `src/buddhi/memory/{models,store}.py`
- [ ] T044 [US5] Implement `buddhi_graph`, `buddhi_search`, `buddhi_read`, and `buddhi_memory` MCP tools in `src/buddhi/mcp/tools_code.py` and register all 8 tools in `src/buddhi/mcp/server.py`

**Checkpoint**: All 5 user stories complete — unified 8-tool lean MCP server and full CLI surface are functional and independently tested.

---

## Phase 8: Polish, Benchmarks & Verification Gates

**Purpose**: Automated measurement of `SC-001`–`SC-005`, final code hygiene, and documentation updates.

- [ ] T045 [P] Implement `SC-001` static `.agents/` token-reduction benchmark (>=75%) in `tests/benchmark/test_sc001_static_tokens.py`
- [ ] T046 [P] Implement `SC-002` per-turn token-reduction benchmark (>=70% + strict budget cap) in `tests/benchmark/test_sc002_turn_tokens.py`
- [ ] T047 [P] Implement `SC-003` Recall@5 (>=90%) and mandatory dependency inclusion (100%) benchmark across >=20 tasks in `tests/benchmark/test_sc003_recall_deps.py`
- [ ] T048 [P] Implement `SC-005` Phase 1 and Phase 2 latency benchmark (p95 < 150 ms on 120+ nodes, FTS5 mode) in `tests/benchmark/test_sc005_latency_p95.py`
- [ ] T049 Run full verification suite (`uv run ruff check src tests && uv run ruff format --check src tests && uv run mypy src && uv run pytest -m "not live_llm"`) and resolve any failures
- [ ] T050 Update `README.md` and `CHANGELOG.md` for BuddhiAI CLI v2.0.0 and wire `buddhi init` integration check on a fresh temp repo

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)**: Starts immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1; BLOCKS all user stories (`US1`–`US5`).
- **Phase 3 (`US1` — P1 MVP)**: Depends on Phase 2.
- **Phase 4 (`US2` — P2)**: Depends on `US1` retrieval/MCP tool wiring (`T018`, `T019`).
- **Phase 5 (`US3` — P3)**: Depends on Phase 2 (`store.py`, `catalog.py`, `assets/bootstrap/`).
- **Phase 6 (`US4` — P4)**: Depends on `US1` (`T018`) for wRRF integration.
- **Phase 7 (`US5` — P5)**: Depends on Phase 2; `T040`/`T044` integrate cleanly with `src/buddhi/mcp/server.py`.
- **Phase 8 (Polish & Benchmarks)**: Depends on Phases 3–7.

### Parallel Opportunities
- Within **Phase 1**: `T002`, `T003`, `T004`, `T005` run in parallel after `T001`.
- Within **Phase 2**: `T006`–`T009` run in parallel; `T011` runs in parallel with `T010`.
- After **Phase 2**: `US3` (`T028`–`T032`), `US5` code-graph/memory (`T042`, `T043`), and `US1` (`T015`–`T021`) touch distinct modules and can proceed in parallel.
- Within **Phase 8**: `T045`–`T048` benchmarks run in parallel before final `T049` gate.

### Implementation Strategy (MVP First)
1. Complete **Phase 1 + Phase 2** (Foundational).
2. Complete **Phase 3 (`US1`)** → verify two-phase retrieval & `buddhi://` resources over StdIO.
3. Add **Phase 4 (`US2`)** → verify strict state gating & DTDR.
4. Add **Phase 5 (`US3`)** → verify `buddhi init` global bootstrap & safe legacy migration.
5. Add **Phase 6 (`US4`)** → verify optional LiteRT-LM ISO hybrid retrieval & fail-open.
6. Add **Phase 7 (`US5`)** → verify mutations, CLI, lean code-graph/memory, and 8-tool MCP contract.
7. Run **Phase 8** → confirm `SC-001`–`SC-007` pass.
