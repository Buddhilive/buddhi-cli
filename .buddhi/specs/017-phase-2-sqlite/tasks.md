---

description: "Task list for Phase 2 — SQLite Core Layer & sqlite-vec Memory Engine"
---

# Tasks: Phase 2 — SQLite Core Layer & `sqlite-vec` Memory Engine

**Input**: Design documents from `.buddhi/specs/017-phase-2-sqlite/`

**Prerequisites**: [plan.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/017-phase-2-sqlite/plan.md), [spec.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/017-phase-2-sqlite/spec.md)

**Tests**: Included for every user story (`SC-001` through `SC-006`). Write each story's tests first and confirm they fail before implementing.

**Organization**: Tasks are grouped by user story (`US1`–`US5`) so each slice is independently implementable and verifiable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story label (`[US1]`–`[US5]`)
- All descriptions include exact file paths.

---

## Phase 1: Setup (Shared Environment)

**Purpose**: Ensure optional `core` extra (`sqlite-vec`) is available in the dev environment and shared pytest fixtures are ready.

- [x] T001 Verify and install the optional `core` extra (`sqlite-vec`) in the active environment (`uv sync --extra core` or equivalent offline wheel install) without altering v1 `[project.dependencies]` in `pyproject.toml`.
- [x] T002 Create `tests/core/conftest.py` with `HAS_SQLITE_VEC` detection (`importlib.util.find_spec("sqlite_vec") is not None`), `core_db` (`768`-dim) and `core_db_384` (`384`-dim) fixtures with guaranteed `close()` cleanup in `finally` for Windows WAL handles, `sample_tree_graph_db` (built via real `buddhi.persist.sqlite_writer.write_sqlite()`), and `sample_capabilities_workspace`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared error hierarchy and package exports required before all user stories.

- [x] T003 [P] Create `src/buddhi/core/errors.py` defining `CoreError` and subclasses `SqliteVecNotInstalledError`, `SchemaMigrationError`, `EmbeddingDimensionMismatchError`, `GraphSyncError`, `ContextBudgetExceededError`, and `MemoryNoteNotFoundError`.
- [x] T004 [P] Update `src/buddhi/core/__init__.py` to re-export `CoreError` subclasses and keep zero top-level `sqlite_vec` imports (preserving `tests/core/test_core_package.py`).

**Checkpoint**: Foundation ready — user story implementation can begin in priority order (`US1` → `US5`).

---

## Phase 3: User Story 1 — Atomic SQLite + `sqlite-vec` Core Database & Migrations (Priority: P1) 🎯 MVP

**Goal**: Implement `CoreDatabase` in `src/buddhi/core/db.py` with WAL, `foreign_keys = ON`, `busy_timeout = 5000`, scoped `sqlite_vec` loading, versioned migrations for all 7 tables + `schema_migrations`, parameterized `vec0` (`768`/`384`), reopen dimension-mismatch detection, and `BEGIN IMMEDIATE` / `SAVEPOINT` transactions.

**Independent Test**: `uv run pytest tests/core/test_db_migrations.py` passes with zero skips and verifies WAL, FK, `busy_timeout`, idempotency, rollback, parameterized dimensions, and actionable missing-extra error.

### Tests for User Story 1

- [x] T005 [US1] Write `tests/core/test_db_migrations.py` covering: WAL/FK/`busy_timeout=5000` pragmas, `vec_version()` check, all 7 tables + `schema_migrations`, idempotent reopen preserving rows, default `768` and configured `384` `node_embeddings` dimensions, reopen dimension-mismatch error, `BEGIN IMMEDIATE` atomic rollback, concurrent connections without `SQLITE_BUSY`, and monkeypatched missing `sqlite_vec` raising `SqliteVecNotInstalledError` with `buddhi-ai[core]` guidance.

### Implementation for User Story 1

- [x] T006 [US1] Implement `CoreDBConfig`, dimension validation (`dim in (384, 768)`), scoped lazy `sqlite_vec` loader (`enable_load_extension(True)` / `finally: enable_load_extension(False)`), and ordered PRAGMAs (`busy_timeout=5000`, `journal_mode=WAL`, `synchronous=NORMAL`, `foreign_keys=ON`) with `isolation_level=None` in `src/buddhi/core/db.py`.
- [x] T007 [US1] Implement depth-tracked `transaction()` (`BEGIN IMMEDIATE` at depth 0, `SAVEPOINT sp_{depth}` nested), individual-statement migration runner (no `executescript()`), full v1 DDL + partial indexes for `schema_migrations`, `graph_nodes` (including `kind='memory_note'`), `graph_edges`, `node_embeddings` (`vec0`), `memory_notes`, `session_state`, `recall_messages`, and `task_runs`, reopen `FLOAT[(\d+)]` dimension-mismatch check, and `close()` / `__enter__` / `__exit__` in `src/buddhi/core/db.py`.
- [x] T008 [US1] Export `CoreDBConfig` and `CoreDatabase` lazily or cleanly from `src/buddhi/core/__init__.py` without importing `sqlite_vec` at module load time.

**Checkpoint**: Run `uv run pytest tests/core/test_db_migrations.py tests/core/test_core_package.py` — US1 MVP is complete and verified.

---

## Phase 4: User Story 2 — Code Graph & Capability Projector (Priority: P2)

**Goal**: Project `.buddhi/graphs/tree-graph.db` (read-only) plus `.agents/skills/*/SKILL.md`, `.agents/agents/*.md`, and MCP tools into `core.db` atomically with soft edge invalidation and conditional `version` bumping. Hook `maybe_sync_core_db()` into `buddhi generate` and `buddhi init` only when `.buddhi/core.db` already exists.

**Independent Test**: `uv run pytest tests/core/test_graph_sync.py` passes, including CLI tests with and without pre-existing `.buddhi/core.db`.

### Tests for User Story 2

- [x] T009 [US2] Write `tests/core/test_graph_sync.py` covering: read-only `tree-graph.db` projection (`file -> file`, `class|function|method|module -> code_symbol`, `calls -> calls`, `imports -> imports`, `inherits -> depends_on`, unchanged `tree-graph.db` hash/mtime), conditional `version` bump only on content change, soft invalidation (`is_valid = 0`) of removed edges while preserving `tool`/`skill`/`agent`/`workflow`/`memory_note` nodes and `session_state`, capability indexing (skills, agents, MCP tools with `payload_json`), missing `tree-graph.db` handling, and `CliRunner` tests for `buddhi generate` / `buddhi init` both without `core.db` (no file created, works with `sqlite_vec` monkeypatched absent) and with existing `core.db`.

### Implementation for User Story 2

- [x] T010 [US2] Implement `SyncStats`, URI-escaped read-only `tree-graph.db` snapshot (`urllib.parse.quote`, `mode=ro`, `PRAGMA query_only = ON`, `get_db_capabilities()`, closed before writing `core.db`), and transactional node/edge upsert with conditional `version` bumping and soft edge invalidation (`is_valid = 0`) in `src/buddhi/core/graph_sync.py`.
- [x] T011 [US2] Implement `sync_capabilities_to_core()` in `src/buddhi/core/graph_sync.py` indexing `.agents/skills/*/SKILL.md` (`kind='skill'`), `.agents/agents/*.md` (`kind='agent'`), and MCP tools (`kind='tool'`, lazy `buddhi.mcp.server.mcp` introspection + `mcp_tools` override) with `resolved.is_relative_to(expected_root)`, `<= 256 KB` size bound, `yaml.safe_load`, and `<= 500` char `summary` cap.
- [x] T012 [US2] Implement `maybe_sync_core_db(workspace_root)` in `src/buddhi/core/graph_sync.py` (checks `(root / ".buddhi" / "core.db").is_file()` before importing `CoreDatabase` / `sqlite_vec`).
- [x] T013 [P] [US2] Add guarded `maybe_sync_core_db(root)` call (catching `CoreError` as yellow warning) after `write_html(...)` in `src/buddhi/commands/generate.py`.
- [x] T014 [P] [US2] Add guarded `maybe_sync_core_db(root)` call (catching `CoreError` as yellow warning) after `.agents/` scaffolding completes in `src/buddhi/commands/init.py`.

**Checkpoint**: Run `uv run pytest tests/core/test_graph_sync.py` — US2 is complete and verified.

---

## Phase 5: User Story 3 — Local Embeddings & Two-Phase Lazy Tool Attention (Priority: P3)

**Goal**: Provide `EmbeddingProvider` with deterministic `blake2b` hash/TF-IDF fallback (`768`/`384`-dim) and optional `EmbeddingGemma2Provider` hook, Phase 1 `ToolVectorStore` (summary-only KNN, never `payload_json`), and Phase 2 `LazySchemaLoader` (bounded thread-safe LRU keyed by `(node_id, version)`).

**Independent Test**: `uv run pytest tests/core/test_tool_attention.py` passes, verifying determinism, protocol swappability, zero `payload_json` in Phase 1 search, and LRU cache hit/invalidation on `version` bump.

### Tests for User Story 3

- [x] T015 [US3] Write `tests/core/test_tool_attention.py` covering: deterministic unit-normalized vectors (`768` and `384`), custom `EmbeddingProvider` protocol stub, `ToolVectorStore.search()` over 30+ mixed nodes with `kind` filter and exact keys `{id, kind, name, summary, reliability_score, distance}` (no `payload_json`), exclusion of `kind='memory_note'` when `kind=None`, empty-store `[]`, `LazySchemaLoader.load_schemas()` cache hits, version-bump invalidation, chunked `IN` query (>500 IDs), and bounded LRU eviction.

### Implementation for User Story 3

- [x] T016 [P] [US3] Implement `EmbeddingProvider` protocol, `serialize_f32()`, `HashTFIDFEmbeddingProvider` (deterministic `blake2b` signed buckets, word unigrams + char 3-grams, sublinear TF, L2-normalized), and `EmbeddingGemma2Provider` optional local hook (no network calls, actionable error when unconfigured) in `src/buddhi/core/embeddings.py`.
- [x] T017 [US3] Implement `ToolSearchResult`, `ToolVectorStore` (dimension match check, transactional `DELETE` + `INSERT` `vec0` upsert, allowlisted `kind` and `1 <= top_k <= 100`, parameterized `MATCH ? AND k = ?`, oversampling on `kind` filter, excluding `memory_note` by default, zero `payload_json` projection), and `LazySchemaLoader` (`OrderedDict[(node_id, version), dict]` with `RLock`, empty short-circuit, `<= 500` chunked `IN` queries, old-version purge, `cache_stats()`) in `src/buddhi/core/tool_attention.py`.

**Checkpoint**: Run `uv run pytest tests/core/test_tool_attention.py` — US3 is complete and verified.

---

## Phase 6: User Story 4 — MemGPT 8K Context Paging Manager (Priority: P4)

**Goal**: Implement `ContextManager` enforcing the strict `8000`-token budget, `70%` (`5600`) warning threshold, `95%` (`7600`) oldest non-system eviction into `recursive_summary`, and hard `<= 8000` assertion in `build_prompt_window()`.

**Independent Test**: `uv run pytest tests/core/test_context_manager.py` passes with exact boundary assertions for `5600`, `7600`, system-message preservation, and `<= 8000` window cap.

### Tests for User Story 4

- [x] T018 [US4] Write `tests/core/test_context_manager.py` covering: atomic `append_message()` updating `recall_messages` + `session_state.active_token_count`, `70%` (`>= 5600`) warning without eviction, `95%` (`>= 7600`) eviction marking oldest non-system rows `is_evicted = 1` while preserving `role='system'`, custom `summarizer` callback and extractive fallback, and `build_prompt_window()` hard `<= 8000` cap under normal, post-eviction, oversized single non-system message truncation, and oversized system-prefix `ContextBudgetExceededError`.

### Implementation for User Story 4

- [x] T019 [US4] Implement `TokenCounter` protocol, `HeuristicTokenCounter`, `ContextStatus`, `PromptMessage`, `PromptWindow`, and `ContextManager` (`append_message()` with transactional `70%` warning and `95%` eviction targeting `< 70%`, non-system filter, bounded extractive fallback + `summarizer` hook, and `build_prompt_window()` hard cap) in `src/buddhi/core/context_manager.py`.

**Checkpoint**: Run `uv run pytest tests/core/test_context_manager.py` — US4 is complete and verified.

---

## Phase 7: User Story 5 — A-MEM / Mem0 Linked Memory Engine & One-Way OKF Import (Priority: P5)

**Goal**: Implement `MemoryEngine` with atomic note linking (`linked_note_ids_json` + `graph_edges(relation='links_to')` + mirror `graph_nodes(kind='memory_note')`), soft `superseded_by`, archival recall over evicted `recall_messages`, `SECRET_PATTERNS` screening, and strictly read-only one-way OKF import from `MemoryStore` (`scope="project"` default).

**Independent Test**: `uv run pytest tests/core/test_memory_engine.py` passes, verifying linking, superseding, archival recall, secret screening, and byte-for-byte unchanged `.agents/memory/` files.

### Tests for User Story 5

- [x] T020 [US5] Write `tests/core/test_memory_engine.py` covering: `create_note()` creating mirror `graph_nodes(kind='memory_note')`, `linked_note_ids_json`, and `graph_edges(relation='links_to')`, `supersede_note()` setting `superseded_by` and raising `MemoryNoteNotFoundError` for missing `old_id`, `recall(include_archival=False)` excluding superseded notes and evicted messages, `recall(include_archival=True)` returning matching evicted `recall_messages`, escaped `LIKE` wildcards (`%`, `_`, `\`), empty-DB `[]`, secret redaction/screening against `SECRET_PATTERNS`, and idempotent non-destructive one-way OKF import (`scope="project"` default, `okf:<node.id>`, `source_type='decision'`).

### Implementation for User Story 5

- [x] T021 [US5] Implement `MemoryNote`, `RecallResult`, `ImportReport`, and `MemoryEngine` (`create_note()`, `supersede_note()`, `recall()` with KNN + escaped `LIKE ... ESCAPE '\'` fusion and optional archival `recall_messages` search, `SECRET_PATTERNS` screening/redaction from `buddhi.memory.security`, and read-only `import_okf_memory()` using `MemoryStore.list_nodes(scopes=scopes or ["project"])` with SHA-256 digest skip/update) in `src/buddhi/core/memory_engine.py`.

**Checkpoint**: Run `uv run pytest tests/core/test_memory_engine.py` — US5 is complete and verified.

---

## Phase 8: Polish & Cross-Cutting Verification

**Purpose**: Confirm zero regressions across the full v1.1.0 + Phase 2 suite, strict formatting/lint/type checks, and zero `temp/deepcode` coupling.

- [x] T022 Run full verification suite via `terminal-runner`: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy src/ tests/` (fix any typing/lint issues introduced by Phase 2).
- [x] T023 [P] Verify zero references to `temp/deepcode` across `src/` and `tests/` (`rg "temp/deepcode" src/ tests/` returns 0 matches) and confirm `git status` leaves `.buddhi/graphs/tree-graph.db` schema and `.agents/memory/` files untouched.

---

## Dependencies & Execution Order

- **Setup (Phase 1)** → **Foundational (Phase 2)** → **US1 (Phase 3, MVP)** blocks all remaining stories.
- After **US1** completes:
  - **US2 (`graph_sync.py`)**, **US3 (`embeddings.py`, `tool_attention.py`)**, and **US4 (`context_manager.py`)** can execute in parallel or sequentially (`P2 → P3 → P4`).
  - **US5 (`memory_engine.py`)** depends on **US1** + **US3** (`EmbeddingProvider`) and tests archival recall using **US4** (`ContextManager`).
- **Polish (Phase 8)** runs after all user stories pass their checkpoints.

## Notes

- Always close `CoreDatabase` instances (`with CoreDatabase(...) as db:` or `finally: db.close()`) to prevent Windows WAL file-lock errors during `tmp_path` teardown.
- Isolate `# type: ignore[import-untyped]` strictly to the lazy `sqlite_vec` import inside `src/buddhi/core/db.py`.
- Keep all tests offline and deterministic (zero network calls, zero external model weights).
