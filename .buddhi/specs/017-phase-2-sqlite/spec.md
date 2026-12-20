# Feature Specification: Phase 2 — SQLite Core Layer & `sqlite-vec` Memory Engine

**Feature Branch**: `017-phase-2-sqlite`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "implement Phase 2 (SQLite Core Layer & `sqlite-vec` Memory Engine) of `.buddhi/migration-guide.md`"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Atomic SQLite + `sqlite-vec` Core Database & Migrations (Priority: P1)

As a BuddhiAI CLI 2.0 developer, I need a dedicated SQLite WAL + `sqlite-vec` core database (`.buddhi/core.db`) with versioned schema migrations and explicit `BEGIN IMMEDIATE` transaction management so that all Phase 2–4 memory, vector, graph-projection, context-paging, and task-run mutations are atomic and safe under concurrent daemon and MCP access while leaving `.buddhi/graphs/tree-graph.db` (Schema v2) completely intact.

**Why this priority**: Every other Phase 2 component (`graph_sync`, `tool_attention`, `context_manager`, `memory_engine`) and all Phase 3 daemon/MCP features depend on `CoreDatabase` as the single storage substrate.

**Independent Test**: Can be verified independently by instantiating `CoreDatabase` against a temporary workspace, confirming `PRAGMA journal_mode` returns `wal`, `PRAGMA foreign_keys` returns `1`, `PRAGMA busy_timeout` returns `5000`, `sqlite-vec` loads cleanly, all 7 core tables and `schema_migrations` exist, and forcing an exception inside `transaction()` rolls back all writes cleanly.

**Acceptance Scenarios**:

1. **Given** a workspace directory without `.buddhi/core.db`, **When** `CoreDatabase` initializes, **Then** it creates `.buddhi/core.db`, enables `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, and `PRAGMA busy_timeout = 5000`, loads `sqlite_vec`, and applies versioned DDL migrations recorded in `schema_migrations`.
2. **Given** an already-migrated `.buddhi/core.db`, **When** `CoreDatabase` re-opens the database, **Then** migrations are idempotent and no existing rows are dropped or corrupted.
3. **Given** a `node_embeddings` table created via `vec0`, **When** initialized with default config, **Then** the vector dimension is `768`, and when initialized with a configured dimension (e.g. `384`), the `vec0` schema uses that configured dimension.
4. **Given** a `transaction()` block executing multiple SQL mutations, **When** an exception is raised before exit, **Then** the `BEGIN IMMEDIATE` transaction rolls back completely and leaves zero partial writes.
5. **Given** an environment where the optional `sqlite-vec` dependency is not installed, **When** `CoreDatabase` initializes, **Then** it raises a clear, actionable diagnostic error instructing the user to install the `core` extra (e.g. `buddhi-ai[core]`).

---

### User Story 2 - Code Graph & Capability Projector (`tree-graph.db` → `core.db`) (Priority: P2)

As a BuddhiAI CLI 2.0 agent or daemon, I need a projector (`src/buddhi/core/graph_sync.py`) that projects code symbols and edges from `.buddhi/graphs/tree-graph.db` alongside local skills, agents, and MCP tools into `.buddhi/core.db` inside a single atomic transaction so that lazy routing and graph queries operate over a unified node/edge catalog without mutating `tree-graph.db` or wiping non-code nodes.

**Why this priority**: Bridges the existing v1.1.0 tree-sitter code graph (3,000+ nodes) and Antigravity harness capabilities (`.agents/skills/`, `.agents/agents/`, MCP tools) into the 2.0 substrate with zero regressions to v1 workflows.

**Independent Test**: Can be verified independently by populating a temporary `tree-graph.db` (Schema v2) plus mock `.agents/skills/*/SKILL.md` and `.agents/agents/*.md` files, running `sync_code_graph_to_core()`, and verifying projected `graph_nodes` (`file`, `code_symbol`, `skill`, `agent`, `tool`) and `graph_edges` (`calls`, `imports`, `depends_on`), soft invalidation (`is_valid = 0`) of removed edges, and preservation of existing `tool`/`skill`/`agent`/`workflow` nodes and session state.

**Acceptance Scenarios**:

1. **Given** a valid `.buddhi/graphs/tree-graph.db` opened read-only, **When** `sync_code_graph_to_core()` runs, **Then** `file` nodes map to `kind='file'` and `class`/`function`/`method`/`module` nodes map to `kind='code_symbol'`, with compact signatures/locations in `summary` and full metadata/snippets in `payload_json`.
2. **Given** edges in `tree-graph.db`, **When** projected into `core.db`, **Then** `calls` maps to `calls`, `imports` maps to `imports`, and `inherits` maps to `depends_on` inside `graph_edges`.
3. **Given** a previously projected edge that no longer exists in `tree-graph.db`, **When** `sync_code_graph_to_core()` runs again, **Then** the removed edge is soft-invalidated (`is_valid = 0`) rather than hard-deleted when temporal history is enabled, and unrelated `tool`/`skill`/`agent`/`workflow` nodes and live `session_state` remain untouched.
4. **Given** `.agents/skills/*/SKILL.md`, `.agents/agents/*.md`, and registered MCP tool definitions, **When** capability sync runs, **Then** they are indexed as `kind='skill'`, `kind='agent'`, and `kind='tool'` with compact descriptions in `summary` and full schemas or markdown bodies in `payload_json`.
5. **Given** `buddhi generate` or `buddhi init` running in a workspace where `.buddhi/core.db` does **not** exist, **When** the command completes, **Then** no `core.db` is created and `sqlite-vec` is not required; when `.buddhi/core.db` **does** already exist, `sync_code_graph_to_core()` auto-syncs the updated graph into `core.db`.

---

### User Story 3 - Local Embeddings & Two-Phase Lazy Tool Attention (Priority: P3)

As a BuddhiAI CLI 2.0 runtime, I need an `EmbeddingProvider` interface with a deterministic offline fallback plus a two-phase attention layer (`ToolVectorStore` + `LazySchemaLoader`) so that vector search returns compact node summaries first (Phase 1) and loads full `payload_json` schemas on demand with version-keyed LRU caching (Phase 2), preventing eager schema bloat inside the 8,000-token active window.

**Why this priority**: Directly enables the token-reduction contract for tool, skill, and code-symbol routing required by Phase 3 (`buddhi_attention_route`, `buddhi_load_schema`) and Phase 5 benchmarks.

**Independent Test**: Can be verified independently by indexing 30+ nodes with the deterministic fallback `EmbeddingProvider`, running `ToolVectorStore.search(query, kind=..., top_k=5)` to assert `payload_json` is omitted from Phase 1 results, and running `LazySchemaLoader.load_schemas(node_ids)` to verify cache hits on repeated lookups and automatic invalidation when a node's `version` increments.

**Acceptance Scenarios**:

1. **Given** an `EmbeddingProvider` protocol, **When** no EmbeddingGemma 2 model weights are configured, **Then** the deterministic local hash/TF-IDF fallback provider produces normalized fixed-dimension float vectors (`768` by default, configurable to `384`) suitable for offline unit tests and CI.
2. **Given** an optional EmbeddingGemma 2 local backend hook, **When** configured by the caller, **Then** `ToolVectorStore` accepts it through the same `EmbeddingProvider` protocol without changing callers or storage DDL.
3. **Given** nodes indexed via `ToolVectorStore.upsert_node_embedding(node_id, text)` inside a transaction, **When** `search(query, kind=None, top_k=5)` executes via `sqlite-vec` KNN (`MATCH` + `k = ?`), **Then** results contain only `{id, kind, name, summary, reliability_score, distance}` and never include `payload_json`.
4. **Given** a list of `node_ids`, **When** `LazySchemaLoader.load_schemas(node_ids)` is called, **Then** it returns full `payload_json` for only the requested IDs using a bounded LRU cache keyed by `(node_id, version)`, and bumping a node's `version` invalidates the stale entry.

---

### User Story 4 - MemGPT 8K Context Paging Manager (Priority: P4)

As a BuddhiAI CLI 2.0 session runtime, I need a `ContextManager` enforcing a strict `8000`-token active context budget per session so that prompts never overflow Gemma 4 E4B's context window, pressure warnings trigger at `70%` (`5600` tokens), and oldest non-system messages evict and fold into `recursive_summary` at `95%` (`7600` tokens).

**Why this priority**: Enforces Architectural Invariant #2 (strict 8,000-token budget) before Phase 3 connects the live LiteRT-LM Gemma 4 E4B adapter.

**Independent Test**: Can be verified independently by appending messages to a `ContextManager(db, session_id, max_token_budget=8000)` across the `5600`-token warning threshold and the `7600`-token flush threshold, verifying `is_evicted = 1` on evicted `recall_messages`, non-empty `session_state.recursive_summary`, and `total_tokens <= 8000` on `build_prompt_window()`.

**Acceptance Scenarios**:

1. **Given** a new `session_id`, **When** `ContextManager.append_message(role, content)` runs, **Then** it inserts the message into `recall_messages` and updates `session_state.active_token_count` atomically inside a transaction.
2. **Given** active utilization reaches `>= 70%` (`>= 5600` of `8000` tokens) and `< 95%`, **When** `append_message()` completes, **Then** the returned `ContextStatus` sets `warning=True` and reports current `utilization`.
3. **Given** active utilization reaches `>= 95%` (`>= 7600` of `8000` tokens), **When** `append_message()` completes, **Then** the oldest non-system `recall_messages` are marked `is_evicted = 1`, folded into `session_state.recursive_summary` via a summarizer callback (or deterministic extractive fallback when none is supplied), and `active_token_count` is recalculated strictly `< 8000`.
4. **Given** any session state (including after multiple evictions), **When** `build_prompt_window()` assembles `[system + working_context + recursive_summary + non-evicted recall_messages]`, **Then** it enforces a hard assertion that `total_tokens <= max_token_budget`.

---

### User Story 5 - A-MEM / Mem0 Linked Memory Engine & One-Way OKF Import Bridge (Priority: P5)

As a BuddhiAI CLI 2.0 user or agent, I need a `MemoryEngine` supporting linked A-MEM notes, soft superseding (`superseded_by`), archival recall over evicted session messages, and a one-way import adapter from `.agents/memory/` OKF v0.2 concept nodes so that durable project decisions and session learnings are searchable semantically and lexically without overwriting human-edited OKF markdown files.

**Why this priority**: Connects existing OKF v0.2 project memory (`src/buddhi/memory/store.py`) with dynamic agent memory and graph-linked recall needed by Phase 3 (`buddhi_memory_recall`).

**Independent Test**: Can be verified independently by creating related notes, superseding an old note, querying `recall()` with `include_archival=False` vs. `include_archival=True`, and importing sample OKF v0.2 `.agents/memory/` markdown files into `memory_notes` (`source_type='decision'`) while confirming the source markdown files and `MEMORY.md` remain unchanged.

**Acceptance Scenarios**:

1. **Given** `create_note(content, source_type, context_description, keywords, tags)`, **When** persisted inside a transaction, **Then** it embeds `context_description + keywords`, discovers top-`k` related `memory_notes`, stores their IDs in `linked_note_ids_json`, and creates `links_to` edges in `graph_edges`.
2. **Given** an existing note `old_id` and a replacement `new_note`, **When** `supersede_note(old_id, new_note)` runs, **Then** `old_id.superseded_by` is set to `new_note.id` (preserving audit history), and default `recall(query, include_archival=False)` excludes `old_id`.
3. **Given** evicted `recall_messages` (`is_evicted = 1`) exist in `core.db`, **When** `recall(query, top_k=5, include_archival=True)` runs, **Then** both active `memory_notes` and matching evicted `recall_messages` are returned.
4. **Given** existing OKF v0.2 concept nodes under `.agents/memory/` loaded via `MemoryStore`, **When** the one-way import adapter runs, **Then** nodes are imported into `memory_notes` with `source_type='decision'` (idempotently without duplicating unchanged nodes), and no files under `.agents/memory/` are modified.

---

### Edge Cases

- **Missing `tree-graph.db`**: `sync_code_graph_to_core()` must fail cleanly with a clear diagnostic error (or return a structured skipped result when triggered from a missing artifact) without corrupting existing `core.db` rows.
- **Concurrent read/write contention**: Multiple connections opening `.buddhi/core.db` must all configure `WAL`, `foreign_keys = ON`, and `busy_timeout = 5000`, using `BEGIN IMMEDIATE` for writes to prevent `SQLITE_BUSY` failures during short contention windows.
- **System messages during 95% eviction**: Eviction in `ContextManager` must never mark `role='system'` messages as `is_evicted = 1`.
- **Single oversized message exceeding budget**: If a single message plus system/working context exceeds `max_token_budget`, `ContextManager.build_prompt_window()` must enforce the hard `<= max_token_budget` cap (truncating or raising a structured budget error rather than returning an overflowing prompt).
- **Empty workspace or empty `memory_notes`**: `ToolVectorStore.search()` and `MemoryEngine.recall()` must return empty lists cleanly when tables have zero rows or zero embeddings.
- **Dimension mismatch on existing `node_embeddings`**: If an existing `.buddhi/core.db` was created with a different vector dimension than the active `EmbeddingProvider`, surface an explicit dimension-mismatch error rather than silently inserting corrupt vectors.
- **Pure v1.1.0 compatibility**: Workspaces without `.buddhi/core.db` running `buddhi generate`, `buddhi init`, `buddhi graph`, `buddhi docs`, `buddhi memory`, or existing MCP tools must behave identically to v1.1.0 with zero `sqlite-vec` runtime requirement.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `src/buddhi/core/db.py` MUST implement `CoreDatabase` targeting `<workspace>/.buddhi/core.db`, enabling `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, and `PRAGMA busy_timeout = 5000` on every connection, loading `sqlite_vec`, and raising an actionable error if `sqlite-vec` is not installed.
- **FR-002**: `CoreDatabase` MUST maintain a `schema_migrations` table and apply idempotent versioned DDL migrations creating `graph_nodes`, `graph_edges`, `node_embeddings` (`vec0`), `memory_notes`, `recall_messages`, `session_state`, and `task_runs` matching the schema specified in `.buddhi/migration-guide.md` Section 3 (Phase 2, Step 2.1).
- **FR-003**: `CoreDatabase.transaction()` MUST execute `BEGIN IMMEDIATE` and commit on success or roll back on error, ensuring atomic mutations across all write operations in `src/buddhi/core/`.
- **FR-004**: `node_embeddings` MUST parameterize its float vector dimension from configuration, defaulting to `768` and supporting `384`.
- **FR-005**: `src/buddhi/core/graph_sync.py` MUST read `.buddhi/graphs/tree-graph.db` in read-only mode and project `file` → `kind='file'`, `class`/`function`/`method`/`module` → `kind='code_symbol'`, and edges (`calls` → `calls`, `imports` → `imports`, `inherits` → `depends_on`) into `core.db` inside a single atomic transaction, with soft invalidation (`is_valid = 0`) for removed edges and zero deletion of `tool`/`skill`/`agent`/`workflow` nodes or `session_state`.
- **FR-006**: `src/buddhi/core/graph_sync.py` MUST index `.agents/skills/*/SKILL.md` as `kind='skill'`, `.agents/agents/*.md` as `kind='agent'`, and registered MCP tools as `kind='tool'`, storing compact descriptions in `summary` and full schemas or markdown content in `payload_json`.
- **FR-007**: `buddhi generate` and `buddhi init` MUST auto-invoke `sync_code_graph_to_core()` **only** when `.buddhi/core.db` already exists, leaving v1.1.0 workspaces without `core.db` completely untouched.
- **FR-008**: `src/buddhi/core/embeddings.py` MUST define the `EmbeddingProvider` protocol, provide a deterministic local hash/TF-IDF fallback provider (default `768`-dim, configurable to `384`-dim) for offline tests and CI, and provide an optional hook interface for a local **EmbeddingGemma 2** provider without requiring weights at runtime.
- **FR-009**: `src/buddhi/core/tool_attention.py` MUST implement `ToolVectorStore` (Phase 1) with transactional `upsert_node_embedding(node_id, text)` and `search(query, kind=None, top_k=5)` using `sqlite-vec` KNN (`MATCH` + `k = ?`) joined with `graph_nodes`, returning only `{id, kind, name, summary, reliability_score, distance}` (never `payload_json`).
- **FR-010**: `src/buddhi/core/tool_attention.py` MUST implement `LazySchemaLoader` (Phase 2) with `load_schemas(node_ids: list[str])` backed by a bounded LRU cache keyed by `(node_id, version)` returning full `payload_json` for requested IDs only.
- **FR-011**: `src/buddhi/core/context_manager.py` MUST implement `ContextManager(db, session_id, max_token_budget=8000)` with a token counter, transactional `append_message(role, content)`, `70%` (`5600` tokens) warning threshold returning `ContextStatus(warning=True, utilization=...)`, `95%` (`7600` tokens) eviction of oldest non-system `recall_messages` (`is_evicted = 1`) folded into `session_state.recursive_summary` (callback or extractive fallback), and a hard `total_tokens <= max_token_budget` assertion in `build_prompt_window()`.
- **FR-012**: `src/buddhi/core/memory_engine.py` MUST implement `create_note()`, `supersede_note()`, and `recall(query, top_k=5, include_archival=False)`, performing atomic note linking via `linked_note_ids_json` and `links_to` `graph_edges`, excluding superseded notes (`superseded_by IS NOT NULL`) by default, and including evicted `recall_messages` (`is_evicted = 1`) when `include_archival=True`.
- **FR-013**: `src/buddhi/core/memory_engine.py` MUST provide a **one-way import adapter** reading existing `.agents/memory/` OKF v0.2 concept nodes via `src/buddhi/memory/store.py` (`MemoryStore`) into `memory_notes` (`source_type='decision'`) without modifying any OKF markdown files, `MEMORY.md`, or `log.md`.
- **FR-014**: `.buddhi/graphs/tree-graph.db` (Schema v2) MUST remain completely unchanged in schema and write semantics; Phase 2 MUST NOT introduce any dependency on `temp/deepcode`.
- **FR-015**: Unit tests under `tests/core/` MUST cover migrations/WAL/rollback, graph projection & conditional CLI hook, two-phase tool attention & LRU cache invalidation, MemGPT 70%/95%/8K context invariants, and A-MEM linking/superseding/archival recall/one-way OKF import, while keeping existing v1.1.0 tests, `ruff`, and `mypy` green.

### Key Entities

- **`graph_nodes`**: Unified catalog of projected code symbols (`file`, `code_symbol`) and harness capabilities (`tool`, `skill`, `agent`, `workflow`) with compact `summary`, full `payload_json`, `reliability_score`, and `version` (for LRU cache invalidation).
- **`graph_edges`**: Directed relationships (`calls`, `imports`, `depends_on`, `links_to`) between nodes with `weight` and soft-invalidation flag `is_valid`.
- **`node_embeddings`**: `sqlite-vec` (`vec0`) virtual table indexing float embeddings (`768`-dim default, `384`-dim optional) keyed by `node_id`.
- **`memory_notes`**: A-MEM/Mem0 linked knowledge notes with `content`, `context_description`, `keywords_json`, `tags_json`, `linked_note_ids_json`, `source_type`, timestamps, and soft-superseding pointer `superseded_by`.
- **`recall_messages`**: Ordered per-session conversation messages with `token_count` and eviction marker `is_evicted`.
- **`session_state`**: Per-session active context state holding `working_context`, `recursive_summary`, `active_token_count`, and `max_token_budget` (default `8000`).
- **`task_runs`**: Persistent execution ledger table created in Phase 2 DDL for Phase 3 `/goal` runs (`parent_source`, `goal`, `verify_cmd`, `status`, `attempts`, `max_attempts`, `last_diff`, `last_error_summary`).
- **`schema_migrations`**: Version ledger tracking applied DDL migrations in `.buddhi/core.db`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `tests/core/test_db_migrations.py` passes, verifying WAL mode, foreign keys, `busy_timeout = 5000`, idempotent migrations across all 7 tables + `schema_migrations`, parameterized vector dimensions (`768` and `384`), and atomic rollback on error.
- **SC-002**: `tests/core/test_tool_attention.py` passes, verifying Phase 1 `ToolVectorStore.search()` returns zero `payload_json` fields and Phase 2 `LazySchemaLoader.load_schemas()` hits cache on unchanged `(node_id, version)` and invalidates immediately on `version` bump.
- **SC-003**: `tests/core/test_context_manager.py` passes, verifying warning triggers at `>= 5600` (`70%`), eviction + recursive summary folding triggers at `>= 7600` (`95%`) without evicting system messages, and `build_prompt_window()` never exceeds `8000` tokens.
- **SC-004**: `tests/core/test_memory_engine.py` passes, verifying `links_to` edge creation, `superseded_by` exclusion from default recall, archival recall of evicted `recall_messages`, idempotent `tree-graph.db` projection, and non-destructive one-way OKF import.
- **SC-005**: Running `buddhi generate` in a workspace without `.buddhi/core.db` does not create `core.db`; running it when `core.db` exists updates projected nodes/edges without wiping `tool`/`skill`/`agent` nodes or `session_state`.
- **SC-006**: Full verification suite (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/ tests/`) exits `0` with zero regressions across all existing v1.1.0 tests and new Phase 2 tests.

## Assumptions

- **Existing Scaffolding**: Phase 1 (`016-phase-1-reference`) already created `src/buddhi/core/`, `tests/core/`, the `core = ["sqlite-vec", "pydantic>=2.0"]` optional extra in `pyproject.toml`, and `.buddhi/.gitignore` entries for `core.db`, `core.db-wal`, and `core.db-shm`.
- **Confirmed Scope Choices**:
  - `sync_code_graph_to_core()` auto-runs in `buddhi generate` / `buddhi init` **only when `.buddhi/core.db` already exists**.
  - OKF `.agents/memory/` sync is **one-way import** (`MemoryStore` → `memory_notes` with `source_type='decision'`) in Phase 2.
  - `node_embeddings` defaults to **`768`-dim** (configurable to `384`), ships a **deterministic local hash/TF-IDF fallback** `EmbeddingProvider`, and keeps **EmbeddingGemma 2** as an optional backend hook.
- **Out of Scope for Phase 2**: Daemon HTTP/WS JSON-RPC server, LiteRT-LM Gemma 4 E4B CLI adapter, `/goal` execution loop, 4 new `buddhi-mcp` tools, TUI, Angular Web UI, and Tauri desktop sidecar (all scheduled for Phases 3–4).
