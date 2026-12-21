# Implementation Plan: BuddhiAI CLI 2.0 Migration Gap & Bug Remediation

- **Slug:** `v2-migration-fixes`
- **Baseline Audit:** `.buddhi/migration-report.md`
- **Execution Path:** Keeps the `/goal` execution loop (`src/buddhi/daemon/goal_loop.py`, matching `docs/deepcode-audit.md`).
- **UI Reference:** Adapts `angular.lk` layout & component idioms from `C:\DevDojo\Buddhi\buddhi-ai-vibe\buddhi-ai` into `web-ui/` in compliance with `DESIGN.md` and `A11Y.md`.

---

## 1. Architecture & Reference Summary (`angular.lk` from `buddhi-ai`)

In `C:\DevDojo\Buddhi\buddhi-ai-vibe\buddhi-ai`, `angular.lk` primitives live in `src/app/components/ui/` (configured via `components.json`, using `src/app/lib/utils/cn.ts` + `class-variance-authority` + `@angular/cdk` + `@lucide/angular`):
- **Shell & Sidebar (`chat-shell.component.ts`, `chat-sidebar.component.ts`, `components/ui/sidebar/sidebar.ts`):**
  - `<lk-sidebar-provider>` wraps the sidebar and `<main lkSidebarInset>` and provides `LkSidebarService` (`Cmd+B`/`Ctrl+B` toggle, persistence, mobile `<lk-sheet>` drawer below desktop breakpoint, and `<lk-tooltip-provider>`).
  - `<lk-sidebar collapsible="icon">` composes `<lk-sidebar-header>`, `<lk-sidebar-content>`, `<lk-sidebar-group>`, `lkSidebarMenu`, `lkSidebarMenuItem`, `lkSidebarMenuButton`, `<lk-sidebar-footer>`, and `<lk-sidebar-rail>`.
- **Header (`chat-header.component.ts`):**
  - `<lk-sidebar-trigger class="-ml-1" />` + `<lk-separator orientation="vertical" />` + `<lk-breadcrumb>` (`lkBreadcrumbList`, `lkBreadcrumbItem`, `lkBreadcrumbLink`, `lkBreadcrumbSeparator`, `lkBreadcrumbPage`) + `<span lkBadge>` + `<button lkButton>` + `<lk-icon [icon]="..." />`.
- **Feature Views (`usage-page.component.ts`, `system-info-page.component.ts`):**
  - `<div lkCard>` (`lkCardHeader`, `lkCardTitle`, `lkCardDescription`, `lkCardContent`), `<span lkBadge>`, `<button lkButton>`, `<lk-skeleton>`, and `<lk-icon>` (accessible wrapper setting `aria-hidden="true"` by default unless `label` is supplied).

`buddhi-cli/web-ui/` already has `components.json`, `cn.ts`, `@buddhilive/cli`, `@lucide/angular`, `@angular/cdk`, `class-variance-authority`, `clsx`, and `tailwind-merge` installed — only the `src/app/components/ui/` primitives and `src/app/services/sidebar.service.ts` need to be added and wired.

---

## 2. Ordered Implementation Steps

### Step 1 — Core, Graph Sync & MCP Fixes (Python)
1. **Fix ternary precedence in capability sync (`src/buddhi/core/graph_sync.py:154,187`):**
   - Change `str(meta.get("description") or body.splitlines()[0] if body else "")` to `str(meta.get("description") or (body.splitlines()[0] if body else ""))`.
2. **Reuse workspace-keyed `LazySchemaLoader` across MCP calls (`src/buddhi/mcp/tools/attention.py:66-69`):**
   - Add module-level `_SCHEMA_LOADERS: dict[Path, LazySchemaLoader] = {}`, `_LOADER_LOCK = threading.Lock()`, and `clear_schema_loader_cache()` for test isolation.
   - Inside `with CoreDatabase(ws_root, embedding_dim=768) as db:`, bind `loader.db = db` under lock while calling `loader.load_schemas(node_ids)` so LRU hits and `(node_id, version)` invalidation persist across MCP calls without leaking SQLite handles on Windows.

### Step 2 — Daemon Startup Sync, `/goal` Context Enrichment & Dynamic Version
1. **Dynamic package version (`src/buddhi/__init__.py:11`, `src/buddhi/daemon/server.py:160`, `src/buddhi/daemon/session_manager.py:345`):**
   - Update fallback version in `src/buddhi/__init__.py:11` from `"1.0.0"` to `"2.0.0"`.
   - Replace `"2.0.0-phase4"` (`server.py:160`) and `"2.0.0-phase3"` (`session_manager.py:345`) with `buddhi.__version__`.
2. **Daemon startup graph projection (`src/buddhi/daemon/server.py:139-160`):**
   - Inside `lifespan(_app: FastAPI)` before `yield`, run via `asyncio.to_thread(...)`:
     - If `(ws_root / ".buddhi" / "graphs" / "tree-graph.db").is_file()`, call `sync_code_graph_to_core(ws_root, db=manager.db, include_capabilities=True)`.
     - Else call `sync_capabilities_to_core(ws_root, manager.db)`.
     - Catch `GraphSyncError` / `CoreError` and log a warning so startup fails open.
3. **`GoalRunner` Context phase enrichment (`src/buddhi/daemon/goal_loop.py:29-31,306-322,377-391,465-481`, `src/buddhi/daemon/session_manager.py:293-300`):**
   - Add optional `vector_store: ToolVectorStore | None = None` and `schema_loader: LazySchemaLoader | None = None` to `GoalRunner.__init__` (defaults `None` preserve caller/test compatibility).
   - Add `_build_enriched_context(self, goal: str) -> str` (guarded by `self.db.lock`, fail-open on `CoreError`/`ValueError`):
     1. Query `vector_store.search(goal, top_k=5)` for compact `{kind} {name}: {summary}` lines (capped ~800 chars).
     2. Load up to 2–3 top matched schemas via `schema_loader.load_schemas(...)` (capped ~1,200 chars).
     3. Query `memory_engine.recall(goal, top_k=3, include_archival=False)` with `redact_secrets` (capped ~800 chars).
     4. Cap combined enrichment proportionally to `max_token_budget` (`<= 2800` chars) so `ContextManager.build_prompt_window()` stays strictly `<= 8000` tokens.
   - Run `_read_target_context` and `_build_enriched_context` via `asyncio.to_thread(...)` in Attempt 1's Context phase.
   - Pass `vector_store=self.vector_store` and `schema_loader=self.schema_loader` from `SessionManager._run_goal` (`session_manager.py:293-300`) and in-process fallback callers (`mcp/tools/delegate.py:114-120`, `commands/exec_cmd.py:124-130`).

### Step 3 — TUI & Tauri v2 Desktop Fixes
1. **TUI (`src/buddhi/tui/app.py:241,294`, `src/buddhi/tui/ws_client.py:49,58`):**
   - Escape `detail` in `#disconnected-banner` via `escape(detail)` (`app.py:294`) and set `markup=False` on `#disconnected-banner` (`app.py:241`).
   - Remove unused `sleep_fn` parameter and `self._sleep_fn` attribute from `DaemonWSClient` (`ws_client.py:49,58`).
2. **Tauri v2 Desktop (`desktop/src-tauri/tauri.conf.json`, `desktop/src-tauri/Cargo.toml`, `desktop/package.json`):**
   - Add `"withGlobalTauri": true` inside `"app"` in `desktop/src-tauri/tauri.conf.json:11`.
   - Bump `"version"` from `"2.0.0-alpha.0"` to `"2.0.0"` in `tauri.conf.json:4`, `Cargo.toml:3`, and `desktop/package.json:4`.
   - Add `"tauri:dev": "tauri dev"` and `"tauri:build": "tauri build"` scripts to `desktop/package.json:5-10`.

### Step 4 — Angular 22 Web UI (`angular.lk` Adoption, UI Fixes & Cleanup)
1. **Install/add `angular.lk` UI primitives into `web-ui/`:**
   - Scaffold via `npx @buddhilive/cli add sidebar button card badge breadcrumb separator skeleton sheet tooltip icon input` (or adapt the exact minimal set from `buddhi-ai-vibe/buddhi-ai/src/app/components/ui/` + `src/app/services/sidebar.service.ts` if offline), reusing `web-ui/src/app/lib/utils/cn.ts`.
2. **Refactor `ShellComponent` (`web-ui/src/app/layout/shell/shell.component.ts`):**
   - Wrap layout in `<lk-sidebar-provider>` + `<lk-sidebar collapsible="icon">` (with `<lk-sidebar-header>`, `<lk-sidebar-content>`, `lkSidebarMenu`/`lkSidebarMenuButton`, `<lk-sidebar-footer>`, `<lk-sidebar-rail>`, and built-in mobile `<lk-sheet>` drawer) + `<main lkSidebarInset>`.
   - Replace raw Unicode glyphs (`◉`, `◈`, `▤`, `☰`, `☾`, `☀`) with `<lk-icon>` + `@lucide/angular` (`LucideLayoutDashboard`, `LucideCompass`, `LucideListChecks`, `LucideMoon`, `LucideSun`, `LucideMonitor`, `LucideRefreshCw`, `LucideAlertTriangle`, `LucideCheckCircle2`, `LucideCircle`, `LucideLoader2`).
   - Use `<lk-sidebar-trigger>`, `<lk-separator orientation="vertical">`, `<lk-breadcrumb>`, `<span lkBadge>`, and `<button lkButton>` in the `4rem` header.
   - Implement `OnDestroy` to call `this.tauri.dispose()`, and display `tauri.sidecarState()` / `tauri.sidecarDetail()` status in desktop mode when starting or errored.
3. **Fix RPC reconnect & Dashboard state (`daemon-rpc.service.ts:69-77`, `dashboard.component.ts:174-184`):**
   - In `DaemonRpcService.connect()`, call `this.scheduleReconnect()` when the initial connection fails (and cancel timer in `ngOnDestroy`).
   - In `DashboardComponent`, stop calling `rpc.retry()` redundantly while `ShellComponent` is already loading/connecting; display active (`pending`/`running`) and Antigravity MCP (`parent_source === 'antigravity_mcp'`) delegations cleanly using `lkCard` and `lkBadge`.
4. **Add side-by-side diff & loading skeletons (`task-trace.component.ts:45,108-118`, `explorer.component.ts:103,211`):**
   - Replace `<p aria-busy="true">Loading ...</p>` in `ExplorerComponent` and `TaskTraceComponent` with `<lk-skeleton>` blocks inside `[aria-busy="true"]` containers.
   - Add a pure unified-diff parser in `TaskTraceComponent` (or sibling helper `diff-parser.ts`) rendering a semantic side-by-side diff table (old line / new line columns with `tabular-nums`, falling back cleanly on narrow viewports) while preserving `{{ interpolation }}` (zero `[innerHTML]`).
5. **Dead-code cleanup in `web-ui/`:**
   - Delete unused Phase 1 boilerplate `web-ui/src/app/app.html` and `web-ui/src/app/app.css`.
   - Replace default `ng new` `web-ui/README.md` with concise BuddhiAI CLI Web UI docs.

### Step 5 — Packaging, Mypy, Formatting & Docs Hygiene
1. **`pyproject.toml`:**
   - Pin `sqlite-vec` in `core` extras (`"sqlite-vec>=0.1.9,<0.2.0"`).
   - Add `[tool.mypy]` config to resolve duplicate `conftest.py` without breaking pytest flat imports:
     ```toml
     [tool.mypy]
     mypy_path = ["src"]
     explicit_package_bases = true
     namespace_packages = true

     [[tool.mypy.overrides]]
     module = ["conftest", "textual.*", "fastapi.*", "uvicorn.*", "websockets.*", "sqlite_vec.*"]
     ignore_missing_imports = true
     ```
2. **Fix 2 pre-existing test type errors & dead test code:**
   - `tests/daemon/test_daemon_cors_and_browse.py:133`: change `mem.supersede_note(old_note.id, new_note.id)` -> `mem.supersede_note(old_note.id, new_note)`.
   - `tests/e2e/test_multi_surface_concurrency.py:76,158`: remove unused `all_done = asyncio.Event()` and `all_done.set()`.
3. **Format & Docs:**
   - Run `ruff format .` to format the 5 flagged Python files (`ste_lint.py`, `tui/app.py`, `tui/ws_client.py`, `test_daemon_cors_and_browse.py`, `test_tui_app.py`).
   - Update `README.md` (lines `101`, `104`, `139`) with `tauri:dev`/`tauri:build` and updated `.buddhi/.gitignore` details.
   - Fix the 24 `ste-lint` violations in `.buddhi/migration-guide.md` (lines 3, 22, 32, 36, 111, 153, 187–188, 227–235, 237, 274–275, 292–293, 322, 326).

---

## 3. Target Files Summary

| Area | Files to Edit / Create / Delete |
| --- | --- |
| Python Core & MCP | `src/buddhi/__init__.py`, `src/buddhi/core/graph_sync.py`, `src/buddhi/mcp/tools/attention.py`, `src/buddhi/mcp/tools/delegate.py` |
| Python Daemon & TUI | `src/buddhi/daemon/goal_loop.py`, `src/buddhi/daemon/server.py`, `src/buddhi/daemon/session_manager.py`, `src/buddhi/commands/exec_cmd.py`, `src/buddhi/tui/app.py`, `src/buddhi/tui/ws_client.py`, `src/buddhi/scripts/ste_lint.py` (format) |
| Desktop (Tauri v2) | `desktop/package.json`, `desktop/src-tauri/Cargo.toml`, `desktop/src-tauri/tauri.conf.json` |
| Web UI (`angular.lk`) | `web-ui/src/app/components/ui/**` (new), `web-ui/src/app/services/sidebar.service.ts` (new), `web-ui/src/app/layout/shell/shell.component.ts`, `web-ui/src/app/core/rpc/daemon-rpc.service.ts`, `web-ui/src/app/features/dashboard/dashboard.component.ts`, `web-ui/src/app/features/explorer/explorer.component.ts`, `web-ui/src/app/features/tasks/task-trace.component.ts`, `web-ui/README.md`; **delete** `web-ui/src/app/app.html`, `web-ui/src/app/app.css` |
| Config & Docs | `pyproject.toml`, `README.md`, `.buddhi/migration-guide.md` |
| Tests | `tests/core/test_graph_sync.py`, `tests/daemon/test_goal_loop.py`, `tests/daemon/test_jsonrpc_daemon.py`, `tests/daemon/test_mcp_v2_tools.py`, `tests/daemon/test_daemon_cors_and_browse.py`, `tests/tui/test_tui_app.py`, `tests/e2e/test_multi_surface_concurrency.py`, `tests/e2e/test_phase1_scaffold.py`, `web-ui/src/app/core/rpc/tauri-bridge.service.spec.ts` (new), `web-ui/src/app/core/rpc/daemon-rpc.service.spec.ts`, `web-ui/src/app/app.spec.ts`, `web-ui/src/app/features/**/*.spec.ts` |

---

## 4. Testing & Verification Plan

### 4.1 New Regression & Contract Tests
- **Python (`tests/`):**
  - `tests/core/test_graph_sync.py`: `test_capability_sync_preserves_frontmatter_description_when_body_empty`
  - `tests/daemon/test_goal_loop.py`: `test_goal_runner_context_phase_enriches_prompt_with_graph_and_memory_within_8k`
  - `tests/daemon/test_jsonrpc_daemon.py`: `test_daemon_startup_syncs_tree_graph_and_reports_release_version`
  - `tests/daemon/test_mcp_v2_tools.py`: `test_load_schema_reuses_lru_cache_across_calls`
  - `tests/tui/test_tui_app.py`: `test_tui_disconnected_banner_escapes_rich_markup_brackets`
  - `tests/e2e/test_phase1_scaffold.py`: `test_sqlite_vec_pinned_and_desktop_manifests_aligned_to_v2`
- **Web UI (`web-ui/src/**/*.spec.ts`):**
  - `tauri-bridge.service.spec.ts`: no-op outside Tauri; subscribes to `sidecar:*`, updates signals, invokes `onReady`, unsubscribes on `dispose()`.
  - `daemon-rpc.service.spec.ts`: initial `connect()` failure schedules reconnect and cancels on `ngOnDestroy()`.
  - `app.spec.ts`: renders `lk-sidebar-provider` / sidecar status, calls `tauri.dispose()` on destroy, keeps icons `aria-hidden="true"`.
  - `dashboard.component.spec.ts`: no redundant `rpc.retry()` during initial load; filters active/MCP delegations.
  - `explorer.component.spec.ts`: renders `[aria-busy="true"]` skeleton placeholders while queries are pending.
  - `task-trace.component.spec.ts`: renders loading skeleton and side-by-side diff columns for unified `last_diff`.

### 4.2 Final Verification Matrix (via `terminal-runner`)

| # | Gate | Command | Pass Criteria |
| --- | --- | --- | --- |
| 1 | Reference Isolation | `rg -i "temp/deepcode|deepcode" src/ web-ui/src/ desktop/src-tauri/src/ pyproject.toml` | 0 matches |
| 2 | Python Format | `.venv\Scripts\ruff.exe format --check .` | Exit `0` |
| 3 | Python Lint | `.venv\Scripts\ruff.exe check .` | Exit `0` |
| 4 | Python Typecheck | `.venv\Scripts\mypy.exe src/ tests/` | Exit `0`, 0 errors across `src/` and `tests/` |
| 5 | Python Tests | `.venv\Scripts\pytest.exe` (direct, outside RTK wrapper) | Exit `0`, `>= 389` passed, 0 failed |
| 6 | Web UI Lint | `npm --prefix web-ui run lint` | Exit `0` |
| 7 | Web UI Unit Tests | `npm --prefix web-ui test` | Exit `0`, all Vitest suites pass |
| 8 | Web UI Build | `npm --prefix web-ui run build` | Exit `0`, outputs `web-ui/dist/web-ui/browser` |
| 9 | A11Y Static Gate | `.venv\Scripts\buddhi.exe scripts verify-a11y web-ui --src src` | Exit `0`, 0 errors |
| 10 | STE-100 Lint Gate | `.venv\Scripts\buddhi.exe scripts ste-lint docs/deepcode-audit.md .buddhi/migration-guide.md` | Exit `0`, 0 hard violations |
| 11 | Desktop Rust Check *(MSVC shell)* | `cargo check --manifest-path desktop/src-tauri/Cargo.toml --offline` & `cargo test --manifest-path desktop/src-tauri/Cargo.toml --offline` | Exit `0` (requires MSVC `link.exe` on `PATH`) |
