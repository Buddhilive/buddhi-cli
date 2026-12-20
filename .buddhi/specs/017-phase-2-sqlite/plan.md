# Implementation Plan: Phase 2 — SQLite Core Layer & `sqlite-vec` Memory Engine

**Branch**: `017-phase-2-sqlite` | **Date**: 2026-12-20 | **Spec**: [spec.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/017-phase-2-sqlite/spec.md)

**Input**: Feature specification from `.buddhi/specs/017-phase-2-sqlite/spec.md`

## Summary

Implement the BuddhiAI CLI 2.0 SQLite + `sqlite-vec` core substrate under `src/buddhi/core/` targeting `<workspace>/.buddhi/core.db` while keeping `.buddhi/graphs/tree-graph.db` (Schema v2) and v1.1.0 workflows untouched. The layer comprises:
1. **`CoreDatabase` (`db.py`)**: WAL + `foreign_keys = ON` + `busy_timeout = 5000`, scoped `sqlite_vec` extension loading, versioned `schema_migrations`, parameterized `vec0` (`768`-dim default, `384`-dim configurable), dimension-mismatch detection, and `BEGIN IMMEDIATE` / savepoint transactions.
2. **Code Graph & Capability Projector (`graph_sync.py`)**: Read-only `tree-graph.db` snapshot projected into `graph_nodes` (`file`, `code_symbol`) and `graph_edges` (`calls`, `imports`, `depends_on`) with soft edge invalidation (`is_valid = 0`) and conditional `version` bumping, plus `.agents/skills/`, `.agents/agents/`, and MCP tool indexing; auto-invoked by `buddhi generate` and `buddhi init` **only when `.buddhi/core.db` already exists**.
3. **Embeddings & Two-Phase Lazy Tool Attention (`embeddings.py`, `tool_attention.py`)**: `EmbeddingProvider` protocol with deterministic local hash/TF-IDF fallback + optional EmbeddingGemma 2 hook, `ToolVectorStore` (Phase 1 KNN summaries only, never `payload_json`), and `LazySchemaLoader` (Phase 2 bounded LRU keyed by `(node_id, version)`).
4. **MemGPT 8K Context Paging (`context_manager.py`)**: Atomic `recall_messages` + `session_state.active_token_count`, `70%` (`5600`) pressure warning, `95%` (`7600`) oldest non-system eviction into `recursive_summary`, and hard `<= 8000` assertion in `build_prompt_window()`.
5. **A-MEM / Mem0 Engine & One-Way OKF Bridge (`memory_engine.py`)**: Linked `memory_notes` with `links_to` edges, soft `superseded_by` invalidation, archival recall over evicted `recall_messages`, and strictly read-only one-way import from `MemoryStore` (`.agents/memory/`, `scope="project"` default) with `SECRET_PATTERNS` screening.

## Technical Context

**Language/Version**: Python >= 3.10 (active dev runtime Python 3.10.11, `from __future__ import annotations`, full strict typing for `mypy src/ tests/`).

**Primary Dependencies**: Stdlib `sqlite3`, `dataclasses`, `hashlib`, `struct`, `collections`, `urllib.parse`, `threading`; `pyyaml` (`yaml.safe_load`, already in base deps); optional `core` extra `sqlite-vec` (lazy-imported only inside `CoreDatabase`). Zero runtime/build dependencies on `temp/deepcode`.

**Storage**: Dual-database layout — `.buddhi/graphs/tree-graph.db` (Schema v2, unchanged, read-only input) and `.buddhi/core.db` (new SQLite WAL + `sqlite-vec` substrate).

**Testing**: `pytest` (`tests/core/`), `ruff check .`, `ruff format --check .`, `mypy src/ tests/`.

**Target Platform**: Windows (primary dev OS — explicit `conn.close()` WAL handle cleanup required for `tmp_path` teardown), macOS, Linux.

**Project Type**: CLI / local-first Python agent harness library (`buddhi-ai`).

**Performance Goals**: Single-transaction `tree-graph.db` projection (3,000+ nodes / 10,000+ edges) in `< 1s`; sub-10ms `LazySchemaLoader` LRU hits; zero eager `payload_json` serialization in Phase 1 vector routing.

**Constraints**: Strict `<= 8000`-token prompt window; `BEGIN IMMEDIATE` atomic writes; `sqlite-vec` must remain optional for pure v1.1.0 workspaces without `.buddhi/core.db`; zero network calls in core layer or tests.

**Scale/Scope**: 7 new Python modules under `src/buddhi/core/`, 2 minimal conditional hook edits (`src/buddhi/commands/generate.py`, `src/buddhi/commands/init.py`), 6 test files under `tests/core/`.

## AGENTS.md Compliance Check

*GATE: Passed before implementation.*

- [x] **Project build & test commands adhered to**: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/ tests/` (note: install `core` extra via `uv sync --extra core` in dev to exercise `sqlite-vec` tests; v1 suites stay green without `[core]`).
- [x] **Architectural constraints respected**: Dual-database separation preserves `.buddhi/graphs/tree-graph.db` Schema v2; zero `temp/deepcode` coupling; `PRAGMA foreign_keys = ON` + WAL + `BEGIN IMMEDIATE` enforced; no UI/frontend changes (`DESIGN.md` / `A11Y.md` not impacted in Phase 2).
- [x] **No unapproved external dependencies introduced**: `sqlite-vec` and `pydantic>=2.0` are already declared in `pyproject.toml` under `[project.optional-dependencies] core`. Core domain models use stdlib `dataclasses` + `Protocol` matching `buddhi.memory.models` and `buddhi.graph.model`.
- [x] **Memory check**: `buddhi_memory(action="status")` reports 7 nodes, `0` stale nodes, valid budget.

## Architecture & Trade-Off Evaluation

### System Design Decisions

1. **FK Integrity for `memory_notes` ↔ `graph_edges` (`links_to`) & `node_embeddings`**
   - *Option A (Selected)*: Allow `kind = 'memory_note'` in `graph_nodes` and atomically upsert a lightweight mirror row in `graph_nodes` whenever `MemoryEngine.create_note()` persists a note. `ToolVectorStore.search(query, kind=None)` excludes `kind = 'memory_note'` by default.
   - *Option B (Rejected)*: Drop FK constraints on `graph_edges(source_id, target_id)` or create a separate `memory_embeddings` table. Rejected because it weakens referential integrity under `PRAGMA foreign_keys = ON` and diverges from the PRD/migration-guide 7-table schema.
2. **Core Data Models: Stdlib `dataclasses` vs. Pydantic**
   - *Option A (Selected)*: Stdlib `dataclasses` + `typing.Protocol` with `.to_dict()` helpers, matching `src/buddhi/memory/models.py` and `src/buddhi/graph/model.py`.
   - *Option B (Rejected)*: Pydantic models inside `src/buddhi/core/`. Rejected to keep Phase 2 lightweight, fast, and aligned with existing v1 models while reserving Pydantic for Phase 3 JSON-RPC wire validation.
3. **Conditional CLI Hook for `sync_code_graph_to_core()`**
   - *Option A (Selected)*: `maybe_sync_core_db(root)` checks `(root / ".buddhi" / "core.db").is_file()` **before** importing `sqlite_vec` or opening `CoreDatabase`, wrapping sync failures in a non-fatal warning.
   - *Option B (Rejected)*: Unconditionally creating `core.db` on `buddhi generate`/`init`. Rejected because pure v1.1.0 workspaces must not require `sqlite-vec` or gain unexpected `.buddhi/core.db` files.

### Three-Lens Evaluation

- **Fewest-slices**: Start with `errors.py` + `db.py` (P1 MVP), then layer `graph_sync.py` (P2), `embeddings.py` + `tool_attention.py` (P3), `context_manager.py` (P4), and `memory_engine.py` (P5). Each slice is independently testable with its own `tests/core/test_*.py`.
- **Risk-first**: De-risk the three highest-volatility constraints first:
  1. Windows SQLite WAL handle cleanup (`close()` / context manager) + `isolation_level=None` so `BEGIN IMMEDIATE` and `PRAGMA journal_mode = WAL` never collide with Python's implicit transactions.
  2. `sqlite-vec` `vec0` upsert semantics (`DELETE` + `INSERT` inside `transaction()`, never `INSERT OR REPLACE`) and strict `FLOAT[{dim}]` validation + reopen dimension-mismatch checks.
  3. Hard `<= 8000` token invariant in `ContextManager.build_prompt_window()` even under oversized single messages or repeated evictions.
- **Seam-quality**: Zero top-level `sqlite_vec` imports in `buddhi.core.__init__`; clean `EmbeddingProvider` and `TokenCounter` protocols; read-only snapshot close of `tree-graph.db` before opening the `core.db` write transaction; strict read-only `MemoryStore` consumption in OKF import.

## Module Design & Security Controls

### 1. `src/buddhi/core/errors.py`
Base `CoreError(Exception)` with subclasses: `SqliteVecNotInstalledError`, `SchemaMigrationError`, `EmbeddingDimensionMismatchError`, `GraphSyncError`, `ContextBudgetExceededError`, `MemoryNoteNotFoundError`.

### 2. `src/buddhi/core/db.py` (`CoreDatabase`)
- **Connection & PRAGMAs** (in order, on every connection with `isolation_level=None`, `timeout=5.0`, `check_same_thread=False`, `row_factory=sqlite3.Row`):
  1. `PRAGMA busy_timeout = 5000;`
  2. `PRAGMA journal_mode = WAL;`
  3. `PRAGMA synchronous = NORMAL;`
  4. `PRAGMA foreign_keys = ON;`
- **Scoped extension loading**: Lazy-import `sqlite_vec` (`# type: ignore[import-untyped]`), raising `SqliteVecNotInstalledError` on `ImportError`. Wrap `sqlite_vec.load(conn)` with `conn.enable_load_extension(True)` and unconditional `conn.enable_load_extension(False)` in `finally`.
- **DDL & Dimension Validation**: Validate `embedding_dim` (`isinstance(dim, int) and not isinstance(dim, bool) and dim in (384, 768)`). Execute migration statements individually via `conn.execute()` inside `with self.transaction():` (never `executescript()`). On reopen, parse `FLOAT\[(\d+)\]` from `sqlite_master` for `node_embeddings` and raise `EmbeddingDimensionMismatchError` on mismatch.
- **Tables**: `schema_migrations`, `graph_nodes` (`kind IN ('file', 'code_symbol', 'tool', 'skill', 'agent', 'workflow', 'memory_note')`), `graph_edges` (`relation IN ('calls', 'imports', 'depends_on', 'links_to')`, PK `(source_id, target_id, relation)`), `node_embeddings` (`vec0`), `memory_notes`, `session_state`, `recall_messages`, `task_runs`, plus targeted partial indexes on active edges, active notes, and active/evicted recall messages.
- **Transactions**: Depth-tracked `transaction()` context manager (`BEGIN IMMEDIATE` at depth 0, `SAVEPOINT sp_{depth}` for nested calls). Implements `close()` and `__enter__`/`__exit__`.

### 3. `src/buddhi/core/graph_sync.py`
- **Read-only `tree-graph.db` snapshot**: Verify path is inside `workspace_root`, URI-escape path (`urllib.parse.quote(path.resolve().as_posix(), safe="/:")`), open `file:{quoted}?mode=ro` with `uri=True`, set `PRAGMA query_only = ON`, inspect via `get_db_capabilities()`, read rows into memory, and close immediately before mutating `core.db`.
- **Node/edge projection**: Map `file -> 'file'`, `class|function|method|module -> 'code_symbol'` (`external = 0`); map `calls -> 'calls'`, `imports -> 'imports'`, `inherits -> 'depends_on'`. Upsert nodes with conditional `version = version + 1` only when content changes (two-pass or parent-first for `owner_node_id` self-FK). Soft-invalidate removed code edges (`is_valid = 0`) without deleting `tool`/`skill`/`agent`/`workflow`/`memory_note` nodes, `links_to` edges, or `session_state`.
- **Capability sync**: Discover `.agents/skills/*/SKILL.md` (`kind='skill'`), `.agents/agents/*.md` (`kind='agent'`), and MCP tools (`kind='tool'`, lazy introspection of `buddhi.mcp.server.mcp` with test override). Enforce `resolved.is_relative_to(expected_root)`, `stat().st_size <= 256 KB`, `yaml.safe_load`, and `summary` cap (`<= 500` chars).
- **CLI hook (`maybe_sync_core_db`)**: Called in `src/buddhi/commands/generate.py` (after `write_sqlite`/`write_html`) and `src/buddhi/commands/init.py` (after `write_sqlite` + `.agents/` sync). Returns `None` immediately if `.buddhi/core.db` does not exist; catches `CoreError` as a yellow warning so v1.1.0 never fails.

### 4. `src/buddhi/core/embeddings.py` & `src/buddhi/core/tool_attention.py`
- **`EmbeddingProvider` protocol**: `dimension`, `model_name`, `embed(text)`, `embed_batch(texts)`.
- **`HashTFIDFEmbeddingProvider`**: Deterministic `blake2b` signed-bucket hashing over lowercased word unigrams + char 3-grams with sublinear TF and L2 normalization (`768` default, `384` configurable).
- **`EmbeddingGemma2Provider`**: Optional local hook (`embed_fn` or `model_path`); raises `CoreError` with setup guidance when invoked unconfigured; zero network calls.
- **`ToolVectorStore` (Phase 1)**: Validates `provider.dimension == db.embedding_dim`. Upserts via `DELETE` + `INSERT` inside `transaction()`. `search(query, kind=None, top_k=5)` validates `kind` allowlist and `1 <= top_k <= 100`, binds vector blob + `k` with `?`, oversamples when filtering by `kind`, excludes `kind = 'memory_note'` when `kind is None`, and selects only `{id, kind, name, summary, reliability_score, distance}` (never `payload_json`).
- **`LazySchemaLoader` (Phase 2)**: Bounded `OrderedDict[(node_id, version), dict]` guarded by `threading.RLock`. Short-circuits empty ID lists, chunks `IN (...)` queries to `<= 500` IDs, fetches `(id, version)` first, loads `payload_json` only on cache miss, purges older versions of bumped `node_id`, and exposes `cache_stats()`.

### 5. `src/buddhi/core/context_manager.py` (`ContextManager`)
- `HeuristicTokenCounter` (`0` for empty, else `max(1, math.ceil(len(text) / 4))`), swappable via `TokenCounter` protocol.
- `append_message(role, content)` runs in one `BEGIN IMMEDIATE` transaction: inserts `recall_messages`, updates `session_state.active_token_count`, sets `warning = True` at `>= 70%` (`5600`), and at `>= 95%` (`7600`) marks oldest non-system (`role != 'system'`) messages `is_evicted = 1` until `< 70%`, folding them into `recursive_summary` via `summarizer` callback or bounded extractive fallback.
- `build_prompt_window()` assembles `[system + working_context + recursive_summary + non-evicted recall_messages]`, raises `ContextBudgetExceededError` if immutable prefix exceeds `max_token_budget`, truncates any single oversized non-system message if needed, and enforces `assert total_tokens <= max_token_budget`.

### 6. `src/buddhi/core/memory_engine.py` (`MemoryEngine`)
- `create_note(...)`: Atomically inserts `memory_notes` + mirror `graph_nodes(kind='memory_note')`, embeds `context_description + keywords`, links top-`k` related active notes into `linked_note_ids_json` and `graph_edges(relation='links_to')`, and upserts `node_embeddings`. Screens content with `SECRET_PATTERNS` from `src/buddhi/memory/security.py`.
- `supersede_note(old_id, new_note)`: Verifies `old_id` exists (`MemoryNoteNotFoundError`), persists `new_note`, sets `old_id.superseded_by = new_note.id` inside a transaction.
- `recall(query, top_k=5, include_archival=False)`: Queries active (`superseded_by IS NULL`) `memory_notes` via `node_embeddings` KNN + escaped `LIKE ... ESCAPE '\'` lexical fusion. When `include_archival=True`, also searches evicted `recall_messages` (`is_evicted = 1`).
- `import_okf_memory(workspace_root, scopes=None)`: Strictly read-only `MemoryStore(workspace_root).list_nodes(scopes=scopes or ["project"])` (never auto-imports `local`/`agent-local`/`user` scopes, never calls `init_bundle`/`save_node`/`log_mutation`). Uses deterministic `okf:<node.id>` IDs, `source_type='decision'`, and SHA-256 content digests for idempotent skip/update.

## Testing & Verification Strategy

- **Fixtures (`tests/core/conftest.py`)**: `core_db` (`768`-dim) and `core_db_384` (`384`-dim) with guaranteed `db.close()` in `finally` for Windows WAL cleanup; `sample_tree_graph_db` built via real `write_sqlite()`; `sample_capabilities_workspace`; `deterministic_embedder`.
- **Optional `sqlite-vec` handling**: `HAS_SQLITE_VEC = importlib.util.find_spec("sqlite_vec") is not None`. Mark `sqlite-vec`-dependent tests with `skipif(not HAS_SQLITE_VEC)` while keeping `test_core_package.py`, `test_missing_sqlite_vec_raises_actionable_error` (via `monkeypatch`), `test_fallback_embedder_*`, and CLI no-`core.db` tests unconditionally active. In dev verification, run `uv sync --extra core` so 100% of `tests/core/` execute (zero skips).
- **Suites**: `test_db_migrations.py` (US1/SC-001), `test_graph_sync.py` (US2/SC-004/SC-005), `test_tool_attention.py` (US3/SC-002), `test_context_manager.py` (US4/SC-003), `test_memory_engine.py` (US5/SC-004).
- **Quality Gates**: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/ tests/`, and `rg "temp/deepcode" src/ tests/` returning `0` matches.

## Project Structure

### Documentation (this feature)

```text
.buddhi/specs/017-phase-2-sqlite/
├── spec.md              # Feature specification (/specify)
├── plan.md              # This file (/spec-plan)
└── tasks.md             # Task breakdown (/spec-tasks — next step)
```

### Source Code (repository root)

```text
src/buddhi/
├── commands/
│   ├── generate.py                  # Conditional maybe_sync_core_db() hook
│   └── init.py                      # Conditional maybe_sync_core_db() hook
└── core/
    ├── __init__.py                  # Re-exports public symbols (no top-level sqlite_vec import)
    ├── errors.py                    # CoreError hierarchy
    ├── db.py                        # CoreDatabase, WAL/FK/busy_timeout, sqlite-vec, migrations, transaction()
    ├── graph_sync.py                # tree-graph.db + capabilities -> core.db projector & maybe_sync_core_db()
    ├── embeddings.py                # EmbeddingProvider, HashTFIDFEmbeddingProvider, EmbeddingGemma2Provider
    ├── tool_attention.py            # ToolVectorStore (Phase 1) + LazySchemaLoader (Phase 2 LRU)
    ├── context_manager.py           # ContextManager (8K budget, 70% warn, 95% flush & summarize)
    └── memory_engine.py             # MemoryEngine (A-MEM linking, superseding, archival recall, OKF import)

tests/core/
├── conftest.py                      # Shared DB, tree-graph, capability, and embedder fixtures
├── test_core_package.py             # Existing zero-extra smoke test (preserved)
├── test_db_migrations.py            # US1: WAL, FK, busy_timeout, migrations, 768/384 dim, rollback, missing-extra
├── test_graph_sync.py               # US2: tree-graph projection, soft invalidation, capabilities, CLI conditional hook
├── test_tool_attention.py           # US3: embeddings, Phase 1 summary-only KNN, Phase 2 versioned LRU cache
├── test_context_manager.py          # US4: atomic append, 70% warning, 95% eviction, system preservation, <= 8000 cap
└── test_memory_engine.py            # US5: note linking, superseding, archival recall, one-way OKF import
```

**Structure Decision**: Extends the existing `src/buddhi/core/` and `tests/core/` packages scaffolded in Phase 1 (`016-phase-1-reference`), keeping all 2.0 core substrate modules isolated from v1.1.0 modules except for the two guarded conditional hooks in `commands/generate.py` and `commands/init.py`.

## Complexity Tracking

| Violation / Addition | Why Needed | Simpler Alternative Rejected Because |
|----------------------|------------|--------------------------------------|
| Mirror `graph_nodes(kind='memory_note')` row for each `memory_notes` entry | Satisfies `PRAGMA foreign_keys = ON` for `graph_edges(relation='links_to')` and shares `node_embeddings` (`vec0`) | Dropping FK constraints on `graph_edges` weakens integrity; adding a second `vec0` table diverges from the 7-table schema |
| Dedicated `src/buddhi/core/errors.py` module | Prevents circular imports between `db.py`, `graph_sync.py`, `embeddings.py`, `context_manager.py`, and `memory_engine.py` | Defining exceptions inside `db.py` would force `embeddings.py` and `context_manager.py` to import `db.py` just for error types |
