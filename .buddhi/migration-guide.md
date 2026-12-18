# BuddhiAI CLI 2.0 — Phase-Wise Migration Guide

> **Scope:** Migrate `buddhi-cli` (v1.1.0, Python >= 3.10 static code-graph & Antigravity harness) to **BuddhiAI CLI 2.0** (local-first multi-surface coding agent, SQLite + `sqlite-vec` memory/capability substrate, Gemma 4 E4B via LiteRT-LM CLI with an 8,000-token active context budget, JSON-RPC/WS daemon, lazy-loaded `buddhi-mcp`, TUI, Angular 22 Web UI, and Tauri v2 Desktop app).
> **Read-Only Reference:** `temp/deepcode` (local shallow clone of `HKUDS/deepcode`). Extract architectural patterns, IPC schemas, and state machines only—never modify or copy files verbatim from `temp/deepcode`.

---

## 1. Current Codebase Baseline & Architectural Alignment

### 1.1 Existing `buddhi-cli` v1.1.0 Inventory
| Subsystem | Current Location | Current Role | 2.0 Disposition |
| --- | --- | --- | --- |
| CLI Entrypoint | `src/buddhi/cli.py`, `src/buddhi/commands/` | Typer CLI (`init`, `update`, `generate`, `graph`, `docs`, `mcp`, `memory`, `sdd`, `skills`, `scripts`) | **Keep & Extend** — add `daemon`, `tui`, `exec` subcommands |
| Code Graph Pipeline | `src/buddhi/graph/`, `src/buddhi/languages/` | Tree-sitter AST extraction (10 languages), Leiden clustering, blast radius | **Keep Intact** — shared by both Antigravity and Buddhi 2.0 |
| Graph Persistence | `src/buddhi/persist/sqlite_writer.py` | Atomic Schema v2 writes to `.buddhi/graphs/tree-graph.db` (`nodes`, `edges`, `communities`, `extract_cache`, `meta`) | **Keep Intact + Project** into `.buddhi/core.db` `graph_nodes`/`graph_edges` |
| MCP Server | `src/buddhi/mcp/server.py`, `src/buddhi/mcp/tools/` | FastMCP StdIO server (`buddhi_graph`, `buddhi_search`, `buddhi_read`, `buddhi_memory`, `check_contrast`, `verify_a11y`, `stage_skill`) | **Keep + Extend** — add 4 lazy-attention / delegation tools |
| OKF Memory Layer | `src/buddhi/memory/` | File-based OKF v0.2 notes under `.agents/memory/` + `MEMORY.md` index | **Keep + Sync** bidirectionally with SQLite `memory_notes` |
| Harness & Gates | `src/buddhi/scripts/` (`rtk`, `verify_a11y`, `ste_lint`, `autoharness`, `contrast`) | Deterministic verification gates and RTK output compression | **Reuse directly** as `/goal` verification commands and output filters |
| Tests | `tests/` (69 test files) | `pytest`, `ruff`, `mypy` | **Preserve 100% green** throughout migration |

### 1.2 Critical Stack Resolution (Python Core + TypeScript Web + Rust Tauri)
The PRD notes *"Core Daemon & CLI: Rust / TypeScript (matching existing `buddhi-cli` layout)"*, whereas the existing repository (`pyproject.toml`, `src/buddhi/`) is **Python >= 3.10** (`uv`, `typer`, `tree-sitter`, `igraph`, `rich`, `mcp`), and `temp/deepcode` itself uses a **Python daemon (`app_server/`, `core/`, `cli/`)** bundled as a sidecar inside a **Rust Tauri v2** desktop shell (`desktop/src-tauri/`).

To preserve the existing 10-language tree-sitter graph, Leiden clustering, RTK filters, A11Y gate, and 69-file test suite without a full rewrite:
- **Core Daemon, CLI, TUI, Code Graph, `buddhi-mcp`:** **Python >= 3.10** inside `src/buddhi/` (managed via `uv`).
- **Web UI (`web-ui/`):** **Angular 22** + **Angular Layout Kit (`angular.lk`)** (TypeScript).
- **Desktop App (`desktop/`):** **Tauri v2** (Rust, build-from-source) wrapping `web-ui/` and launching `buddhi daemon start` as a managed sidecar.

### 1.3 Dual-Database Strategy (Protecting Code Graph Compatibility)
- **`.buddhi/graphs/tree-graph.db` (Schema v2, unchanged):** Continues to be atomically replaced by `buddhi generate` / `buddhi init` and queried by `buddhi graph`, `buddhi docs`, `buddhi_search`, and `buddhi_read`.
- **`.buddhi/core.db` (New 2.0 Substrate, SQLite WAL + `sqlite-vec`):** Stores `graph_nodes`, `graph_edges`, `node_embeddings`, `memory_notes`, `recall_messages`, `session_state`, and `task_runs`.
- **Graph Projector (`src/buddhi/core/graph_sync.py`):** Projects `tree-graph.db` symbols (`file`, `class`, `function`, `method`) and edges (`calls`, `imports`, `depends_on`) into `core.db` inside a single SQLite transaction whenever `buddhi generate` completes or the daemon starts, without wiping `tool`/`skill`/`agent`/`workflow` nodes or live session state.

### 1.4 Non-Negotiable Architectural Invariants
1. **Read-Only Reference:** Zero runtime, build, or import dependencies on `temp/deepcode`.
2. **Strict 8,000-Token Budget:** Prompts sent to Gemma 4 E4B never exceed `8000` tokens. Emit memory-pressure warning at `70%` (`5600` tokens); flush & recursively summarize into `recall_messages` at `95%` (`7600` tokens).
3. **Atomic SQLite Mutations:** Every write to `graph_nodes`, `graph_edges`, `node_embeddings`, `memory_notes`, `recall_messages`, `session_state`, and `task_runs` runs inside an explicit SQLite transaction (`BEGIN IMMEDIATE ... COMMIT`).
4. **Verification Gate:** Every delegated `/goal` task executes an explicit `verify_cmd` (test suite, compiler, `ste-lint`, or `verify-a11y`) before reporting `status = 'passed'`.

---

## 2. Target Workspace Layout

```text
buddhi-cli/
├── pyproject.toml                   # Python workspace (adds daemon, core, tui extras)
├── docs/
│   └── deepcode-audit.md            # Phase 1 read-only architectural audit
├── src/buddhi/
│   ├── cli.py                       # Registers daemon, tui, exec alongside v1 commands
│   ├── commands/
│   │   ├── daemon.py                # `buddhi daemon start|stop|status`
│   │   ├── tui.py                   # `buddhi tui`
│   │   └── exec_cmd.py              # `buddhi exec --json`
│   ├── core/                        # Phase 2: SQLite + sqlite-vec + MemGPT + A-MEM
│   │   ├── db.py                    # WAL init, sqlite-vec loader, DDL migrations
│   │   ├── graph_sync.py            # tree-graph.db + skills/tools -> core.db projector
│   │   ├── embeddings.py            # Local embedding provider (768/384-dim configurable)
│   │   ├── tool_attention.py        # ToolVectorStore (Phase 1) + LazySchemaLoader (Phase 2 LRU)
│   │   ├── context_manager.py       # MemGPT 8K budget, 70% warn, 95% flush & summarize
│   │   └── memory_engine.py         # A-MEM/Mem0 notes, linking, superseding, OKF sync
│   ├── daemon/                      # Phase 3: Shared IPC daemon + LiteRT-LM + /goal loop
│   │   ├── server.py                # HTTP + WebSocket JSON-RPC 2.0 server (default :7420)
│   │   ├── protocol.py              # JSON-RPC request/response/notification schemas
│   │   ├── litert_adapter.py        # Gemma 4 E4B LiteRT-LM CLI subprocess adapter
│   │   ├── goal_loop.py             # /goal execution + verify_cmd gate + escalation digest
│   │   └── session_manager.py       # Multi-client session state & event broadcaster
│   ├── mcp/
│   │   ├── server.py                # Exposes v1 tools + 4 new 2.0 MCP tools
│   │   └── tools/
│   │       ├── attention.py         # buddhi_attention_route, buddhi_load_schema
│   │       ├── recall.py            # buddhi_memory_recall
│   │       └── delegate.py          # buddhi_delegate_task
│   ├── tui/                         # Phase 4: Terminal thin client
│   │   ├── app.py                   # Split-pane TUI (8K meter, stream log, verify badge)
│   │   └── ws_client.py             # Daemon JSON-RPC WebSocket client
│   └── ... (existing graph/, languages/, persist/, memory/, sdd/, scripts/, docgen/)
├── web-ui/                          # Phase 4: Angular 22 + angular.lk thin client
│   ├── package.json
│   ├── angular.json
│   └── src/app/
│       ├── core/rpc/                # Typed JSON-RPC HTTP/WS service + reconnect state
│       ├── features/dashboard/      # Daemon status, LiteRT-LM state, active delegations
│       ├── features/explorer/       # Memory & Graph Explorer (graph_nodes + memory_notes)
│       └── features/tasks/          # Task Trace View (status, diff preview, verify logs)
├── desktop/                         # Phase 4: Tauri v2 build-from-source wrapper
│   ├── package.json
│   └── src-tauri/
│       ├── Cargo.toml
│       ├── tauri.conf.json
│       └── src/
│           ├── main.rs
│           ├── lib.rs
│           └── sidecar.rs           # Spawns & health-checks `buddhi daemon start`
└── tests/
    ├── core/                        # Phase 2 unit tests
    ├── daemon/                      # Phase 3 daemon, adapter, /goal, MCP tests
    └── e2e/                         # Phase 5 cross-surface & delegation E2E tests
```

---

## 3. Phase-Wise Migration Instructions

### Phase 1: Reference Audit & Workspace Configuration

**Goal:** Document reusable patterns from `temp/deepcode` (read-only), scaffold the multi-surface workspace structure, and configure build/lint/test tooling with zero dependency on `temp/deepcode`.

#### Step 1.1 — Read-Only Audit of `temp/deepcode`
Inspect the following reference modules in `temp/deepcode` without modifying or copying them, and record clean-room specifications in `docs/deepcode-audit.md`:
1. **IPC & Event Stream:** Inspect `temp/deepcode/app_server/protocol/methods.py`, `notifications.py`, `models.py`, and `app_server/websocket.py`. Document JSON-RPC 2.0 framing, heartbeat/reconnect semantics, and streaming notification envelopes; explicitly omit cloud provider auth/billing methods (`provider/login/*`, telemetry).
2. **`/goal` Loop & Verification States:** Inspect `temp/deepcode/core/agent_runtime/goal_runtime.py`, `goal_verifier.py`, and `cli/tui/goal_controller.py`. Document state transitions (`pending -> running -> verify -> passed | retry | escalated`) and retry-cap guards.
3. **Headless Worker (`exec --json`):** Inspect `temp/deepcode/cli/exec_cli.py`. Document NDJSON/JSON summary output shape for machine-readable delegation.
4. **Tauri v2 Sidecar Lifecycle:** Inspect `temp/deepcode/desktop/src-tauri/src/sidecar.rs` and `tauri.conf.json`. Document sidecar spawn, startup readiness probe, and graceful shutdown sequence.

#### Step 1.2 — Scaffold Workspace & Update Dependencies
1. Create package directories: `src/buddhi/core/`, `src/buddhi/daemon/`, `src/buddhi/tui/`, `tests/core/`, `tests/daemon/`, `tests/e2e/`.
2. Update `pyproject.toml`:
   - Add optional/core dependencies for 2.0: `sqlite-vec`, `websockets` (or `fastapi` + `uvicorn`), `httpx`, `textual` (or `rich` live layout for TUI), and `pydantic>=2.0`.
   - Keep `buddhi = "buddhi:main"` and `buddhi-mcp = "buddhi.mcp.server:main"` entrypoints unchanged.
3. Initialize `web-ui/` with Angular 22 CLI and install **Angular Layout Kit (`angular.lk`)**. Configure ESLint, Prettier, and Vitest/Karma test scripts.
4. Initialize `desktop/` with Tauri v2 (`src-tauri/Cargo.toml`, `tauri.conf.json`) configured to build from source and point `frontendDist` at `../web-ui/dist/...`.
5. Update `.buddhi/.gitignore` (and `src/buddhi/util/fsutil.py` template) to ignore `core.db`, `core.db-wal`, `core.db-shm`, and `daemon.pid`.

#### Phase 1 Verification Gate
- `docs/deepcode-audit.md` exists and covers IPC, `/goal`, `exec --json`, and sidecar lifecycle.
- `uv sync && uv run pytest && uv run ruff check . && uv run mypy src/ tests/` passes with 0 regressions.
- `grep -r "temp/deepcode" src/ web-ui/ desktop/` returns 0 matches.

---

### Phase 2: SQLite Core Layer & `sqlite-vec` Memory Engine

**Goal:** Build the atomic SQLite + `sqlite-vec` storage engine, lazy tool attention, MemGPT 8K context paging, and A-MEM/Mem0 linked memory—while keeping `.buddhi/graphs/tree-graph.db` intact.

#### Step 2.1 — SQLite Initialization & Schema Migrations (`src/buddhi/core/db.py`)
1. Implement `CoreDatabase` targeting `<workspace>/.buddhi/core.db`:
   - Enable `PRAGMA foreign_keys = ON;` and `PRAGMA journal_mode = WAL;` and `PRAGMA busy_timeout = 5000;` on every connection.
   - Load `sqlite_vec` extension via `conn.enable_load_extension(True); sqlite_vec.load(conn); conn.enable_load_extension(False)`.
   - Implement versioned schema migrations (`schema_migrations` table) applying the exact PRD Section 3 DDL:
     - `graph_nodes` (`id`, `kind`, `name`, `summary`, `payload_json`, `owner_node_id`, `reliability_score`, `version`, `updated_at`)
     - `graph_edges` (`source_id`, `target_id`, `relation`, `weight`, `is_valid`)
     - `node_embeddings` (`USING vec0(node_id TEXT PRIMARY KEY, embedding FLOAT[768])` — parameterize dimension from config, default `768`, optional `384`)
     - `memory_notes` (`id`, `content`, `context_description`, `keywords_json`, `tags_json`, `linked_note_ids_json`, `source_type`, `created_at`, `updated_at`, `superseded_by`)
     - `recall_messages` (`id`, `session_id`, `role`, `content`, `token_count`, `is_evicted`, `created_at`)
     - `session_state` (`session_id`, `working_context`, `recursive_summary`, `active_token_count`, `max_token_budget`, `updated_at`)
     - `task_runs` (`id`, `parent_source`, `goal`, `verify_cmd`, `status`, `attempts`, `max_attempts`, `last_diff`, `last_error_summary`, `created_at`, `completed_at`)
   - Provide a `transaction()` context manager using `BEGIN IMMEDIATE` to guarantee atomic mutations under concurrent daemon + MCP reads/writes.

#### Step 2.2 — Code Graph & Capability Projector (`src/buddhi/core/graph_sync.py`)
1. Read `.buddhi/graphs/tree-graph.db` (`nodes`, `edges`) in read-only mode.
2. Map `file` -> `kind='file'` and `class`/`function`/`method`/`module` -> `kind='code_symbol'`. Store compact signature/location in `summary` and full metadata/snippet in `payload_json`.
3. Map `edges.kind` (`calls` -> `calls`, `imports` -> `imports`, `inherits` -> `depends_on`) into `graph_edges` with soft invalidation (`is_valid = 0` for removed edges instead of hard delete when temporal history is enabled).
4. Index `.agents/skills/*/SKILL.md` as `kind='skill'`, `.agents/agents/*.md` as `kind='agent'`, and registered MCP tools as `kind='tool'` (compact description in `summary`, full JSON schema or `SKILL.md` in `payload_json`).
5. Hook `sync_code_graph_to_core()` into `buddhi generate` and `buddhi init` (opt-in or automatic when `core.db` exists).

#### Step 2.3 — Embeddings & Lazy Tool Attention (`src/buddhi/core/embeddings.py`, `tool_attention.py`)
1. Implement `EmbeddingProvider` interface with:
   - Local provider targeting **EmbeddingGemma 2** (`768`-dim) or configurable `384`-dim local model.
   - Deterministic hash/TF-IDF fallback provider for offline unit tests and CI environments without model weights.
2. Implement `ToolVectorStore` (Phase 1):
   - `upsert_node_embedding(node_id, text)` inside a transaction.
   - `search(query, kind=None, top_k=5)` querying `node_embeddings` via `sqlite-vec` KNN (`MATCH` + `k = ?`) joined with `graph_nodes`, returning **only** `{id, kind, name, summary, reliability_score, distance}` (never `payload_json`).
3. Implement `LazySchemaLoader` (Phase 2):
   - `load_schemas(node_ids: list[str])` with an in-memory `functools.lru_cache` / bounded LRU cache keyed by `(node_id, version)` returning full `payload_json`.

#### Step 2.4 — MemGPT 8K Context Manager (`src/buddhi/core/context_manager.py`)
1. Implement `ContextManager(db, session_id, max_token_budget=8000)`:
   - Token counter (calibrated heuristic / Gemma tokenizer adapter).
   - `append_message(role, content)`: inserts into `recall_messages` and updates `session_state.active_token_count` atomically.
   - **70% Pressure Threshold (`5600` tokens):** Returns `ContextStatus(warning=True, utilization=...)` so the daemon emits a `task.stream` pressure warning and TUI highlights the 8K meter.
   - **95% Flush Threshold (`7600` tokens):** Evicts oldest non-system `recall_messages` (`is_evicted = 1`), folds them into `session_state.recursive_summary` (via summarizer callback or extractive fallback), and recalculates `active_token_count` strictly `< 8000`.
   - `build_prompt_window()`: assembles `[system + working_context + recursive_summary + non-evicted recall_messages]` with a hard assertion `total_tokens <= max_token_budget`.

#### Step 2.5 — A-MEM / Mem0 Engine & OKF Bridge (`src/buddhi/core/memory_engine.py`)
1. Implement `create_note(content, source_type, context_description, keywords, tags)`:
   - Embeds `context_description + keywords`, finds top-`k` related `memory_notes`, populates `linked_note_ids_json`, and creates `links_to` edges in `graph_edges` atomically.
2. Implement `supersede_note(old_id, new_note)` setting `superseded_by = new_note.id` (soft invalidation, preserving audit history).
3. Implement `recall(query, top_k=5, include_archival=False)`:
   - Searches active (`superseded_by IS NULL`) `memory_notes` semantically + lexically.
   - When `include_archival=True`, also queries evicted `recall_messages` (`is_evicted = 1`).
4. Add a one-way/bidirectional sync adapter reading existing `.agents/memory/` OKF v0.2 concept nodes (`src/buddhi/memory/store.py`) into `memory_notes` (`source_type='decision'`).

#### Phase 2 Verification Gate
Write and pass unit tests under `tests/core/`:
- `test_db_migrations.py`: WAL mode active, foreign keys enforced, atomic rollback on error.
- `test_tool_attention.py`: Phase 1 returns compact summaries only; Phase 2 returns full `payload_json` with LRU cache invalidation on `version` bump.
- `test_context_manager.py`: 70% (`5600`) warning triggers; 95% (`7600`) evicts to `recall_messages` (`is_evicted=1`) and updates `recursive_summary`; assembled prompt never exceeds `8000` tokens.
- `test_memory_engine.py`: note linking, `superseded_by` exclusion from default recall, archival recall retrieval, and `tree-graph.db` projection.

---

### Phase 3: LiteRT-LM Daemon & `buddhi-mcp` Server

**Goal:** Implement the Gemma 4 E4B LiteRT-LM runner, the `/goal` verification loop with escalation digest, the shared JSON-RPC 2.0 daemon, `buddhi exec --json`, and the 4 new `buddhi-mcp` tools.

#### Step 3.1 — Gemma 4 E4B Adapter (`src/buddhi/daemon/litert_adapter.py`)
1. Implement `LiteRTLMAdapter` invoking the local **LiteRT-LM CLI** binary (configurable via `BUDDHI_LITERT_BIN` and `BUDDHI_MODEL_PATH`, zero external network calls/telemetry).
2. Enforce the 8K budget before every invocation using `ContextManager.build_prompt_window()`.
3. Stream stdout tokens incrementally to an async callback so the daemon can broadcast `task.stream` notifications.
4. Provide a `MockLiteRTAdapter` (dependency-injected for deterministic unit/CI testing) and clear diagnostics if the LiteRT-LM binary or Gemma 4 E4B model file is missing.

#### Step 3.2 — `/goal` Execution & Verification Gate (`src/buddhi/daemon/goal_loop.py`)
1. Implement `GoalRunner`:
   - Creates a `task_runs` record (`status='running'`, `max_attempts=3`).
   - Loop up to `max_attempts`:
     1. **Context phase:** Retrieve relevant code graph nodes (`graph_sync`), A-MEM notes, and lazy tool schemas within 8K budget.
     2. **Reason & Tool phase:** Prompt Gemma 4 E4B to produce scoped edits on `target_files` and apply them safely.
     3. **Verify phase:** Execute `verify_cmd` (wrapped with RTK output compression from `src/buddhi/scripts/rtk/runner.py` when available, capturing full raw log on failure).
     4. If exit code == `0`: capture `git diff` into `last_diff`, mark `status='passed'`, record a `verification` memory note, and return.
     5. If exit code != `0`: compress stderr/stdout into `last_error_summary`, feed back into the next attempt (respecting 8K budget).
   - **Escalation Contract:** If `attempts >= max_attempts` without passing, mark `status='escalated'`, persist `last_diff` and a compact `last_error_summary` (capped to avoid flooding Antigravity's context), and return `{ status: 'escalated', attempts, diff_summary, verification_output }`.

#### Step 3.3 — Shared JSON-RPC 2.0 Daemon (`src/buddhi/daemon/server.py`, `protocol.py`)
1. Implement HTTP + WebSocket JSON-RPC 2.0 server bound to `127.0.0.1:7420` (configurable `--port`), writing PID/port metadata to `.buddhi/daemon.json`.
2. Expose PRD Section 4.A RPC methods:
   - `session.create` -> `{ session_id, max_token_budget: 8000 }`
   - `task.submit` -> `{ task_id, status }` (dispatches `GoalRunner` asynchronously)
   - `task.stream` (WS notification) -> `{ task_id, phase: 'context'|'reason'|'tool'|'verify', token_usage, log_line }`
   - `graph.query` -> `{ nodes: GraphNode[], edges: GraphEdge[] }`
   - `memory.search` -> `{ notes: MemoryNote[] }`
   - Additional operational endpoints for UI surfaces: `daemon.health` (LiteRT-LM availability, model status, active tasks), `task.list`, `task.get` (returns `task_runs` row + diff).
3. Add CLI commands in `src/buddhi/commands/daemon.py` (`buddhi daemon start [--port 7420]`, `status`, `stop`) and `src/buddhi/commands/exec_cmd.py` (`buddhi exec --json --goal ... --verify ...`) and register them in `src/buddhi/cli.py`.

#### Step 3.4 — `buddhi-mcp` 2.0 Tools (`src/buddhi/mcp/server.py`, `src/buddhi/mcp/tools/`)
Preserve existing v1 tools (`buddhi_graph`, `buddhi_search`, `buddhi_read`, `buddhi_memory`, `check_contrast`, `verify_a11y`, `stage_skill`) and add the 4 PRD Section 4.C tools:
1. `buddhi_attention_route(query: str, top_k: int = 5)` -> Calls `ToolVectorStore.search()` on `core.db`; returns compact JSON list of `{id, kind, name, summary}`.
2. `buddhi_load_schema(node_ids: list[str])` -> Calls `LazySchemaLoader.load_schemas(node_ids)`; returns full `payload_json` for requested IDs only.
3. `buddhi_memory_recall(query: str, include_archival: bool = False)` -> Calls `MemoryEngine.recall()`; returns active A-MEM notes and optional evicted `recall_messages`.
4. `buddhi_delegate_task(goal: str, verify_cmd: str, target_files: list[str], max_attempts: int = 3)` -> Submits to the local daemon (or runs in-process `GoalRunner` fallback if daemon is not running) with `parent_source='antigravity_mcp'`; returns `{ status: 'passed' | 'escalated', attempts, diff_summary, verification_output }`.

#### Phase 3 Verification Gate
Write and pass tests under `tests/daemon/`:
- `test_litert_adapter.py`: 8K prompt guard rejects/truncates overflow; subprocess error handling.
- `test_goal_loop.py`: passes on attempt 1; retries and passes on attempt 2; escalates with compact digest after `max_attempts=3`.
- `test_jsonrpc_daemon.py`: WebSocket `task.stream` notifications, `session.create`, `task.submit`, `graph.query`, `memory.search`.
- `test_mcp_v2_tools.py`: verifies all 4 new MCP tools and confirms `buddhi_search`/`buddhi_read`/`buddhi_graph` still work unchanged.

---

### Phase 4: Multi-Surface Clients (TUI, Web UI, Tauri v2 Desktop)

**Goal:** Build three thin clients over the shared daemon WebSocket/HTTP API with zero duplicated business logic.

#### Step 4.1 — Terminal UI (`src/buddhi/tui/`, `buddhi tui`)
1. Implement `DaemonWSClient` (`src/buddhi/tui/ws_client.py`) connecting to `ws://127.0.0.1:7420/ws` with auto-reconnect and daemon-disconnected banner.
2. Build split-pane TUI (`src/buddhi/tui/app.py`, using `textual` or `rich.live`):
   - **Header / Context Meter:** Live `used / 8000` token bar, switching to warning highlight at `>= 5600` (`70%`) and flush indicator at `>= 7600` (`95%`).
   - **Main Pane:** Streaming Gemma 4 E4B `/goal` execution log grouped by phase (`context`, `reason`, `tool`, `verify`).
   - **Status Footer:** Verification badge (`PENDING`, `RUNNING`, `PASSED`, `ESCALATED`), active session ID, and `/goal` prompt input.
3. Register `buddhi tui` in `src/buddhi/cli.py`.

#### Step 4.2 — Angular 22 + `angular.lk` Web UI (`web-ui/`)
Follow `DESIGN.md` tokens and `A11Y.md` (Standard WCAG 2.2 AA profile) throughout:
1. **Shared RPC Layer (`src/app/core/rpc/`):** Signal-based Angular 22 service managing JSON-RPC HTTP/WS calls, connection state (`loading`, `connected`, `disconnected`, `error`), and retry CTA.
2. **Dashboard View (`src/app/features/dashboard/`):**
   - Live daemon health card, LiteRT-LM Gemma 4 E4B readiness badge, active 8K context gauge, and active Antigravity MCP delegations list.
3. **Memory & Graph Explorer (`src/app/features/explorer/`):**
   - Searchable view of `graph_nodes` filtered by `kind` (`code_symbol`, `file`, `tool`, `skill`, `agent`, `workflow`) with edge inspection (`graph_edges`).
   - Interactive A-MEM `memory_notes` browser showing keywords, tags, linked note chips, and superseded lineage.
4. **Task Trace View (`src/app/features/tasks/`):**
   - List of `task_runs` with status badges (`Pending`, `Running`, `Passed`, `Escalated`), attempt counter (`attempts / max_attempts`), side-by-side diff preview (`last_diff`), and verification log output (`last_error_summary`).
5. **Explicit UI States:** Implement Loading skeletons, Connected indicator, Daemon-Disconnected banner with Retry CTA, Empty states, and Escalated/Error states across all views.

#### Step 4.3 — Tauri v2 Desktop App (`desktop/`)
1. Configure `desktop/src-tauri/tauri.conf.json` to bundle `web-ui` build output and register the daemon sidecar (`buddhi daemon start --port 7420`).
2. Implement `desktop/src-tauri/src/sidecar.rs` (guided by patterns documented in `docs/deepcode-audit.md`):
   - Spawn daemon sidecar on app startup, poll `daemon.health` until `Ready` (with startup timeout).
   - Emit Tauri lifecycle events (`sidecar:starting`, `sidecar:ready`, `sidecar:error`) to the Angular 22 frontend.
   - Terminate the sidecar gracefully on window/app exit.
3. Configure build-from-source scripts (`npm run tauri:dev`, `npm run tauri:build`) in `desktop/package.json` without relying on prebuilt third-party binaries.

#### Phase 4 Verification Gate
- `buddhi tui` renders context meter, streams a mock/live `/goal` run, and displays warning highlight when `token_usage >= 5600`.
- `web-ui/` builds cleanly (`npm run build`), unit tests pass, and `buddhi scripts verify-a11y web-ui --src src` passes WCAG 2.2 AA static checks.
- `desktop/` compiles via `cargo check` / `tauri build` from source and launches the sidecar cleanly.

---

### Phase 5: Verification, Migration Cutover & End-to-End Testing

**Goal:** Prove all PRD acceptance criteria end-to-end across Antigravity MCP, Gemma 4 E4B, and all three UI surfaces.

#### Step 5.1 — Lazy Tool Attention Token-Reduction Benchmark
- Create `tests/e2e/test_lazy_attention_savings.py`:
  - Populate `core.db` with all existing Buddhi tools + skills (~30+ nodes).
  - Measure serialized token payload of eager injection vs. `buddhi_attention_route(query, top_k=3)` + `buddhi_load_schema([top_1])`.
  - Assert a measurable per-turn schema token reduction (target >= 70%).

#### Step 5.2 — End-to-End Delegated Task Contract (`buddhi_delegate_task`)
- Create `tests/e2e/test_delegation_contract.py`:
  - **Pass path:** Seed a failing unit test in a temp workspace, invoke `buddhi_delegate_task(goal=..., verify_cmd="pytest ...", target_files=[...])` via Gemma 4 E4B (or integration fixture), verify `status == 'passed'`, non-empty `diff_summary`, and `verification_output` showing exit code 0.
  - **Escalation path:** Invoke with an unsolvable constraint and `max_attempts=2`; verify `status == 'escalated'`, `attempts == 2`, and compact `last_error_summary` within size cap.

#### Step 5.3 — Multi-Surface Live Daemon Concurrency Test
- Start one `buddhi daemon start --port 7420` instance.
- Connect simultaneously from:
  1. `buddhi tui`
  2. Angular 22 `web-ui` in browser
  3. Tauri v2 `desktop` build-from-source
  4. `buddhi-mcp` (Antigravity delegation)
- Confirm a `task.submit` from any surface streams `task.stream` events to all connected clients and persists cleanly to `.buddhi/core.db` without SQLite `SQLITE_BUSY` errors.

#### Step 5.4 — Final Release & Regression Gate
Run all verification commands via `terminal-runner` and record exit codes:
```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy src/ tests/
buddhi scripts verify-a11y web-ui --src src
buddhi scripts ste-lint docs/deepcode-audit.md .buddhi/migration-guide.md
```
Update `README.md`, `CHANGELOG.md`, and run `/document-codebase` so `.buddhi/docs/` reflects the new `core/`, `daemon/`, and `tui/` modules before bumping `pyproject.toml` to `2.0.0`.

---

## 4. Risk Register & Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| `sqlite-vec` wheel/extension availability on Windows Python 3.10–3.13 | Blocks Phase 2 vector index | Pin tested `sqlite-vec` version in `pyproject.toml`; add startup self-check and graceful diagnostic error. |
| Concurrent writes between `buddhi generate` and live daemon | SQLite lock contention | Isolate `tree-graph.db` (atomic file replace) from `core.db` (WAL + `BEGIN IMMEDIATE` + `busy_timeout=5000`). |
| LiteRT-LM CLI output format drift or missing Gemma 4 E4B weights | Breaks local inference | Encapsulate CLI invocation behind `LiteRTLMAdapter` with version probe, clear setup instructions, and mock adapter for CI. |
| 8K context overflow during large test failure outputs | Gemma 4 E4B truncation/crash | Pipe `verify_cmd` output through RTK filters (`src/buddhi/scripts/rtk/`) and enforce hard `<= 8000` token assertion in `ContextManager`. |
| Accidental coupling to `temp/deepcode` | Violates read-only rule & licensing hygiene | Keep `temp/` in `.gitignore`; add CI grep check asserting zero imports/references to `temp/deepcode`. |
