# Quick Plan: Fix BuddhiAI CLI 2.0 Migration Gaps & Release Gates

- **Slug:** `fix-migration-gaps`
- **Baseline:** `.buddhi/migration-report-2.md`, `.buddhi/migration-guide.md`, `docs/deepcode-audit.md`
- **Target Release:** `2.0.0` (includes deterministic Antigravity MCP authoring, full DeepCode 2.0 daemon/CLI/TUI parity, LiteRT-LM CLI hardening, and all release gates)

---

## 1. Architecture & Trade-Off Decisions

1. **Unified Deterministic MCP Tool (`buddhi_manage_artifact`) vs. Separate Tools:**
   - Expose one tool `buddhi_manage_artifact(kind, action, name, content, description, cwd)` in `src/buddhi/mcp/server.py` covering `skill`, `workflow`, `rule`, and `agent` (`add`, `update`, `remove`, `list`), while keeping `stage_skill` intact for AutoHarness self-learning. Keeps the MCP surface compact for lazy tool attention while giving Antigravity deterministic CRUD + immediate `core.db` sync.
2. **In-Memory Ring Buffer vs. SQLite Table for `event/replay`:**
   - Use a bounded in-memory `collections.deque(maxlen=512)` keyed by monotonic `seq: int` in `SessionManager` rather than a new SQLite `daemon_events` table. `task.stream` emits high-frequency token chunks; keeping replay in memory avoids SQLite WAL write contention with `ContextManager`/`task_runs` while cleanly serving `1013` backpressure and transient WS reconnects.
3. **SQLite Schema Migration v2 (Table Rebuild for `CHECK` Constraints):**
   - SQLite does not support `ALTER TABLE ... ALTER CONSTRAINT`. Migration `2` in `src/buddhi/core/db.py` will rebuild `graph_nodes` (adding `'rule'` to `kind`) and `task_runs` (adding `'paused'` and `'cleared'` to `status`) inside an explicit `BEGIN IMMEDIATE` transaction with `PRAGMA foreign_keys = OFF` toggled around the rebuild + `PRAGMA foreign_key_check` verification, preserving all existing rows and indexes.

---

## 2. Ordered Implementation Plan

### Step 1 — Database Schema Migration v2 & Capability Sync (`core/`)
- **[`src/buddhi/core/db.py`](../../src/buddhi/core/db.py)** (`L63-L168`, `L250-L280`):
  - Update `_initial_schema_statements()` so fresh DBs include `'rule'` in `graph_nodes.kind` and `'paused'`, `'cleared'` in `task_runs.status`.
  - Add Migration `2` (`"add_rule_kind_and_goal_states"`) in `_initialize_schema()` to safely migrate existing v1 `core.db` files via table rebuild + `PRAGMA foreign_key_check`, idempotently recorded in `schema_migrations`.
- **[`src/buddhi/core/graph_sync.py`](../../src/buddhi/core/graph_sync.py)** (`L76-L86`, `L143-L244`):
  - Add `workflows_synced: int = 0` and `rules_synced: int = 0` to `SyncStats`.
  - Extend `sync_capabilities_to_core()` to scan `.agents/workflows/*.md` (`kind='workflow'`, `id='workflow:<name>'`) and `.agents/rules/*.md` (`kind='rule'`, `id='rule:<name>'`).
  - Add `sync_single_artifact_to_core(workspace_root, db, kind, name, path)` and `remove_artifact_from_core(db, kind, name)` for atomic single-node upsert/delete + `ToolVectorStore` embedding update.

### Step 2 — Deterministic Antigravity MCP Authoring (`mcp/`)
- **New [`src/buddhi/mcp/tools/artifacts.py`](../../src/buddhi/mcp/tools/artifacts.py)**:
  - Implement `execute_manage_artifact(kind, action, name=None, content=None, description=None, root_path=None) -> str`.
  - Deterministic target paths:
    - `skill` -> `.agents/skills/<slug>/SKILL.md`
    - `workflow` -> `.agents/workflows/<slug>.md`
    - `rule` -> `.agents/rules/<slug>.md`
    - `agent` -> `.agents/agents/<slug>.md`
  - **Security invariants:**
    - Enforce slug regex `^[a-z0-9][a-z0-9_-]{0,63}$` and reject `WINDOWS_RESERVED` names (reusing `buddhi.memory.security.WINDOWS_RESERVED`).
    - Reject symlinks anywhere along `.agents/` -> target; verify resolved path `is_relative_to(allowed_root)`.
    - Parse frontmatter strictly with `yaml.safe_load`; cap file size at `256 KiB`; reject raw secrets via `SECRET_PATTERNS`; write atomically (`tempfile.mkstemp` + `fsync` + `os.replace`).
  - On `add`/`update`/`remove`, immediately sync `.buddhi/core.db` (`sync_single_artifact_to_core` / `remove_artifact_from_core`) and invalidate `LazySchemaLoader` cache via `clear_schema_loader_cache(ws_root)`.
- **[`src/buddhi/mcp/server.py`](../../src/buddhi/mcp/server.py)** (`L454-L526`):
  - Register `@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False)) def buddhi_manage_artifact(...)`.
  - Update `buddhi_attention_route` `kind` annotation (`L464`) to include `'rule'`.
  - Keep `stage_skill` (`L376-L443`) unchanged for AutoHarness.

### Step 3 — LiteRT-LM CLI Hardening & Embedding Factory (`daemon/`, `core/`)
- **[`src/buddhi/daemon/litert_adapter.py`](../../src/buddhi/daemon/litert_adapter.py)** (`L73-L200`):
  - Add `BUDDHI_LITERT_ARGS` support parsed via `shlex.split` (`shell=False`, rejecting shell metacharacters `&&`, `||`, `;`, `|`, `` ` ``, `$(`), substituting `{model}` or defaulting to `["--model", raw_model]`.
  - Add `probe_version(timeout=5.0) -> tuple[bool, str]` running `[exe, "--version"]` (fallback `--help`) with `_sanitized_child_env()`, cached for `daemon.health`.
- **[`src/buddhi/core/embeddings.py`](../../src/buddhi/core/embeddings.py)** (`L115-L153`):
  - Add `create_embedding_provider(dimension: int = DEFAULT_EMBEDDING_DIM) -> EmbeddingProvider` reading `BUDDHI_EMBEDDING_BACKEND` (`"hash"` default, `"gemma2"` using `BUDDHI_EMBEDDING_MODEL_PATH`).
  - Replace hardcoded `HashTFIDFEmbeddingProvider(dimension=768)` in `session_manager.py:100`, `exec_cmd.py:124`, `mcp/tools/attention.py:55`, `mcp/tools/recall.py:33`, and `mcp/tools/delegate.py:114`.

### Step 4 — DeepCode 2.0 Parity: WS Heartbeat, `event/replay`, `/goal` Controls, `exec --detach` & TUI
- **[`src/buddhi/daemon/protocol.py`](../../src/buddhi/daemon/protocol.py)** (`L33-L60`):
  - Rename/expand `PHASE3_METHODS` -> `DAEMON_RPC_METHODS` adding `event/replay`, `goal.status`, `goal.pause`, `goal.resume`, `goal.reopen`, `goal.clear`, `goal.checks`; add `event/replay` and `goal.status` to `DRAIN_ALLOWED_METHODS`.
- **[`src/buddhi/daemon/server.py`](../../src/buddhi/daemon/server.py)** (`L345-L374`):
  - Implement real WS heartbeat in `_ws_writer`: on `heartbeat_interval_s` timeout, emit `server.ping` and require activity/pong within `WS_HEARTBEAT_TIMEOUT_S`, closing stale sockets with `WS_CLOSE_GOING_AWAY` (`1001`).
- **[`src/buddhi/daemon/session_manager.py`](../../src/buddhi/daemon/session_manager.py)** & **[`src/buddhi/daemon/goal_loop.py`](../../src/buddhi/daemon/goal_loop.py)**:
  - Add monotonic `seq` + `deque(maxlen=512)` event ring buffer (`broadcast_raw` stamps `seq`, secret-redacted) and handle `event/replay(since_seq, limit)`.
  - Add cooperative pause/resume (`asyncio.Event`), `reopen`, `clear`, and two-step `goal.checks` (`show|add|confirm|dismiss|clear`) state in `SessionManager` + `GoalRunner`.
- **[`src/buddhi/commands/exec_cmd.py`](../../src/buddhi/commands/exec_cmd.py)** (`L60-L204`):
  - Add `--detach` (submits `wait=False` to running daemon or spawns detached child process with `CREATE_NEW_PROCESS_GROUP` / `start_new_session=True`, prints `{"threadId", "turnId", "status": "running", "detached": true}`, exits `0`) and `--transcript summary|normal|verbose`.
- **[`src/buddhi/tui/app.py`](../../src/buddhi/tui/app.py)** (`L29-L56`, `L366-L398`) & **[`src/buddhi/tui/ws_client.py`](../../src/buddhi/tui/ws_client.py)**:
  - Extend `parse_goal_input()` -> `parse_goal_command()` supporting `/goal [show|status|set|start|pause|resume|reopen|clear]` and `/goal checks [show|add <cmd>|confirm|dismiss|clear]` while keeping `/goal <text> [--verify ...] [--files ...]` backward-compatible.
  - Track `last_seq` in `DaemonWSClient` and invoke `event/replay` automatically after reconnect.

### Step 5 — Web UI Fixes, A11Y Gate, STE-100 & Release Hygiene
- **[`web-ui/eslint.config.js`](../../web-ui/eslint.config.js)** (`L20-L35`): Change `prefix: 'app'` to `prefix: ['app', 'lk']` for component and directive selectors.
- **[`web-ui/src/app/features/tasks/diff-parser.ts`](../../web-ui/src/app/features/tasks/diff-parser.ts)** (`L22-L23`): Replace `Array<{ line: string; text: string }>` with `{ line: string; text: string }[]`.
- **[`web-ui/src/app/core/rpc/rpc.types.ts`](../../web-ui/src/app/core/rpc/rpc.types.ts)** (`L4-L6`), **[`explorer.component.ts`](../../web-ui/src/app/features/explorer/explorer.component.ts)** (`L7`), **[`task-trace.component.ts`](../../web-ui/src/app/features/tasks/task-trace.component.ts)** (`L22`): Add `'rule'` to `GraphNodeKind` / `NODE_KINDS`, and `'paused'`, `'cleared'` to `TaskStatus` / `STATUS_OPTIONS`.
- **[`web-ui/REPORT.md`](../../web-ui/REPORT.md)**: Update run date and gate summary after UI changes, add `guide-modals` in `§3` for `web-ui/src/app/components/ui/sidebar/sidebar.ts:131`, and run fresh-context A11Y verification.
- **[`.buddhi/migration-guide.md`](../migration-guide.md)**: Rewrite the `24` `ste-lint` violations (semicolons, long sentences, passive voice, synonym rotation) to `0` violations.
- **Lockfile & Desktop Hygiene**: Run `uv lock` (in networked shell) to align `uv.lock` with `pyproject.toml`; verify `desktop/src-tauri/Cargo.lock` is clean and run `cd desktop && npm run check` in an MSVC-enabled shell.

---

## 3. Testing & Verification Plan

### New / Updated Tests
- **`tests/core/test_db_migrations.py`:** Test v1 -> v2 upgrade preserving existing rows, `'rule'` node insertion, `'paused'`/`'cleared'` task statuses, and idempotent re-open.
- **`tests/core/test_graph_sync.py`:** Test `.agents/workflows/*.md` and `.agents/rules/*.md` indexing + single-artifact upsert/remove.
- **`tests/daemon/test_mcp_v2_tools.py`:** Test `buddhi_manage_artifact` CRUD for all 4 kinds (`skill`, `workflow`, `rule`, `agent`), path traversal/symlink/secret rejection, and immediate `buddhi_attention_route` discoverability.
- **`tests/daemon/test_litert_adapter.py`:** Test `BUDDHI_LITERT_ARGS` parsing, shell-metacharacter rejection, `probe_version()`, and `create_embedding_provider()`.
- **`tests/daemon/test_jsonrpc_daemon.py` & `tests/daemon/test_goal_loop.py`:** Test WS heartbeat timeout disconnect, `event/replay` after sequence gap, and `goal.{status,pause,resume,reopen,clear,checks}` transitions.
- **`tests/daemon/test_exec_cmd.py`:** Test `--detach` JSON output + exit code `0` and `--transcript` modes.
- **`tests/tui/test_tui_app.py`:** Test `/goal show|status|pause|resume|reopen|clear|checks` parsing/dispatch and `DaemonWSClient` reconnect replay.
- **`web-ui` Vitest (`explorer.component.spec.ts`, `task-trace.component.spec.ts`):** Test `'rule'` kind filter and `'paused'`/`'cleared'` status filter.

### Final Verification Gate Commands (via `terminal-runner`)
```sh
uv run --no-sync pytest
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy src/ tests/
.venv\Scripts\buddhi.exe scripts verify-a11y web-ui --src src
.venv\Scripts\buddhi.exe scripts ste-lint docs/deepcode-audit.md .buddhi/migration-guide.md
# In web-ui/:
npm run lint && npm run build && npm test
# In desktop/ (MSVC shell):
npm run check
```
