# BuddhiAI CLI 2.0 — Migration Audit Report

- **Audit Date:** 2026-12-21
- **Baseline Plan:** `.buddhi/migration-guide.md`
- **Repository:** `buddhi-cli` (`pyproject.toml` version `2.0.0`)
- **Overall Verdict:** **Substantially Complete — Conditional Pass**

The core BuddhiAI CLI 2.0 architecture (SQLite WAL + `sqlite-vec` substrate, lazy tool attention, MemGPT 8K context paging, A-MEM/Mem0 linked memory, LiteRT-LM adapter, `/goal` loop, JSON-RPC 2.0 HTTP/WS daemon, 4 new `buddhi-mcp` tools, Textual TUI, Angular 22 Web UI, Tauri v2 Desktop shell, E2E tests, and regenerated OKF docs) is implemented with zero `temp/deepcode` coupling and a strong test suite (`383` passing tests). However, **4 high/critical gaps**, **11 medium gaps/bugs**, **3 failing release-gate checks**, and **7 unwanted/dead code items** remain before a clean 2.0.0 release.

---

## 1. Verification Gate Summary

| Gate / Check | Command | Exit Code | Result & Notes |
| --- | --- | --- | --- |
| Reference Isolation | Case-insensitive search for `temp/deepcode` / `deepcode` in `src/`, `web-ui/src/`, `desktop/src-tauri/src/`, `pyproject.toml` | `0` | **PASS** — 0 matches. |
| Python Unit & E2E Tests | `.venv\Scripts\pytest.exe` (+ direct `tests/rtk/`) | `0`* | **PASS*** — `383 passed, 11 skipped` (7 tests in `tests/rtk/` fail only when nested inside `buddhi scripts rtk run` due to `disabled_by_env`; direct `pytest tests/rtk/` passes `37/37`). |
| Ruff Lint | `.venv\Scripts\ruff.exe check .` | `0` | **PASS** — `All checks passed!` |
| Ruff Format | `.venv\Scripts\ruff.exe format --check .` | `1` | **FAIL** — 5 files require formatting (`602` formatted). |
| Mypy (Full Gate) | `.venv\Scripts\mypy.exe src/ tests/` | `2` | **FAIL** — Duplicate module `conftest` (`tests/core/conftest.py` vs `tests/daemon/conftest.py`) blocks checking. |
| Mypy (`src/` only) | `.venv\Scripts\mypy.exe src/` | `0` | **PASS** — `Success: no issues found in 164 source files`. |
| Web UI Build | `npm run build` (in `web-ui/`) | `0` | **PASS** — Bundle generated at `web-ui/dist/web-ui` (`300.54 kB` raw). |
| Web UI Tests | `npm test` (in `web-ui/`) | `0` | **PASS** — `6` test files, `8` tests passed (Vitest 5.1.2). |
| A11Y Static Gate | `.venv\Scripts\buddhi.exe scripts verify-a11y web-ui --src src` | `0` | **PASS (with 1 warning)** — `0` errors; `1` self-reported independence ceiling warning. |
| STE-100 Lint Gate | `.venv\Scripts\buddhi.exe scripts ste-lint docs/deepcode-audit.md .buddhi/migration-guide.md` | `1` | **FAIL** — `docs/deepcode-audit.md`: `0` violations; `.buddhi/migration-guide.md`: `24` violations (`23` hard). |
| Desktop Rust Check | `cargo check --offline --target-dir target` (in `desktop/src-tauri/`) | `101` | **BLOCKED (Env)** — Offline crate cache works, but MSVC `link.exe` is not available in this shell environment. |

---

## 2. Phase-by-Phase Compliance Audit

### Phase 1: Reference Audit & Workspace Configuration — **PASS (Minor Hygiene Notes)**
- **Clean-room audit (`docs/deepcode-audit.md`):** Complete (`270` lines). Covers JSON-RPC 2.0/WS IPC (`L17-L106`), `/goal` state machine (`L110-L176`), `exec --json` (`L180-L220`), and Tauri v2 sidecar lifecycle (`L224-L270`), while explicitly excluding cloud auth/OAuth/billing/telemetry (`L43-L51`). Passes `ste-lint` with `0` violations.
- **Workspace scaffold & gitignore:** `src/buddhi/{core,daemon,tui}/`, `tests/{core,daemon,e2e}/`, `web-ui/`, and `desktop/` exist. `.buddhi/.gitignore` (`L1-L8`) and `src/buddhi/util/fsutil.py` (`L17-L29`, `L53-L57`) ignore `core.db`, `core.db-wal`, `core.db-shm`, `daemon.pid`, and `daemon.json`.
- **Dependencies (`pyproject.toml`):** Bumped to `2.0.0`, preserves `buddhi` and `buddhi-mcp` entrypoints, and adds `[core]`, `[daemon]`, `[tui]`, `[all]` optional extras.
  - *Minor gap:* `sqlite-vec` is unpinned (`pyproject.toml:70`), whereas Risk Register §4 recommends pinning a tested version for Windows Python 3.10–3.13 stability.

### Phase 2: SQLite Core Layer & `sqlite-vec` Memory Engine — **PASS (1 Bug, 1 Sync Hook Gap)**
- **SQLite & migrations (`src/buddhi/core/db.py`):** Enables `WAL`, `foreign_keys = ON`, `busy_timeout = 5000` (`L222-L226`), safely loads `sqlite_vec` (`L42-L60`), runs versioned `schema_migrations` for all 7 required tables (`graph_nodes`, `graph_edges`, `node_embeddings` with configurable 768/384 dims, `memory_notes`, `session_state`, `recall_messages`, `task_runs`), and provides `BEGIN IMMEDIATE` + nested `SAVEPOINT` transactions (`L280-L310`).
- **Graph & capability projector (`src/buddhi/core/graph_sync.py`):** Reads `tree-graph.db` read-only (`?mode=ro` + `PRAGMA query_only = ON`), maps `file`/`code_symbol` nodes and `calls`/`imports`/`depends_on` edges with soft invalidation (`is_valid = 0`), indexes `.agents/skills/*/SKILL.md`, `.agents/agents/*.md`, and MCP tools, and hooks into `buddhi generate` (`src/buddhi/commands/generate.py:112-119`) and `buddhi init` (`src/buddhi/commands/init.py:234-241`).
  - *Bug:* Ternary operator precedence bug at `L154` and `L187` (see §3.2).
  - *Gap:* Not invoked on daemon startup (see §3.2).
- **Embeddings & Lazy Tool Attention (`src/buddhi/core/embeddings.py`, `tool_attention.py`):** `EmbeddingProvider` protocol with `EmbeddingGemma2Provider` + deterministic `HashTFIDFEmbeddingProvider` fallback; `ToolVectorStore.search()` returns compact summaries only (never `payload_json`); `LazySchemaLoader` implements bounded `OrderedDict` LRU keyed by `(node_id, version)`.
- **MemGPT 8K Context Manager (`src/buddhi/core/context_manager.py`):** Enforces 8,000-token budget, emits warning at 70% (`5600`), evicts oldest non-system `recall_messages` (`is_evicted = 1`) and updates `recursive_summary` at 95% (`7600`), and hard-asserts `total_tokens <= max_token_budget` in `build_prompt_window()` (`L345-L350`).
- **A-MEM / Mem0 Engine (`src/buddhi/core/memory_engine.py`):** Atomic `create_note()` with semantic auto-linking (`linked_note_ids_json` + `links_to` edges), `supersede_note()` soft invalidation, `recall(include_archival=...)` over active notes and evicted `recall_messages`, and `import_okf_memory()` adapter for `.agents/memory/`.

### Phase 3: LiteRT-LM Daemon, CLI & `buddhi-mcp` — **PARTIAL (1 Functional Gap, 2 Minor Notes)**
- **Gemma 4 E4B adapter (`src/buddhi/daemon/litert_adapter.py`):** Configurable `BUDDHI_LITERT_BIN` / `BUDDHI_MODEL_PATH`, 8K budget guard, async token streaming callback, stripped proxy/secret env, missing-binary diagnostics, and `MockLiteRTAdapter`.
- **`/goal` execution loop (`src/buddhi/daemon/goal_loop.py`):** Tracks `task_runs` (`pending -> running -> passed | escalated`), enforces `PatchValidator` path confinement, runs `verify_cmd` via RTK filter (`run_command_filtered`, `shell=False`), captures `git diff` into `last_diff`, records `verification` memory note on pass, and returns capped escalation digest (`<= 2000` chars).
  - *Gap:* Context phase does not query `ToolVectorStore`, `LazySchemaLoader`, or `MemoryEngine.recall()` (see §3.1).
- **Shared JSON-RPC 2.0 daemon (`src/buddhi/daemon/server.py`, `protocol.py`, `session_manager.py`):** Loopback-only (`127.0.0.1:7420`), atomic `.buddhi/daemon.json`, implements `initialize`, `shutdown`, `daemon.health`, `session.create`, `task.submit`, `task.list`, `task.get`, `graph.query`, `memory.search`, and WS `task.stream` / `server.warning` notifications.
  - *Minor:* Stale version strings `"2.0.0-phase3"` (`session_manager.py:346`) and `"2.0.0-phase4"` (`server.py:161`).
- **CLI subcommands (`src/buddhi/cli.py`, `commands/{daemon,tui,exec_cmd}.py`):** `buddhi daemon start|stop|status`, `buddhi tui`, and `buddhi exec --json` are registered and tested.
- **`buddhi-mcp` 2.0 tools (`src/buddhi/mcp/server.py`, `mcp/tools/{attention,recall,delegate}.py`):** All 7 v1 tools preserved; all 4 v2 tools (`buddhi_attention_route`, `buddhi_load_schema`, `buddhi_memory_recall`, `buddhi_delegate_task` with daemon HTTP + in-process fallback) registered and tested.
  - *Minor:* `mcp/tools/attention.py:66-69` creates a fresh `LazySchemaLoader` per tool call, discarding the in-memory LRU cache across MCP calls.

### Phase 4: Multi-Surface Clients (TUI, Web UI, Desktop) — **PARTIAL (1 Critical Bug, 1 High Gap, 5 Medium Gaps)**
- **4.1 Terminal UI (`src/buddhi/tui/app.py`, `ws_client.py`):** Split-pane Textual UI with 8K context meter (70%/95% highlights), disconnected banner, 4-phase streaming log, verification badge, `/goal` input, and WS auto-reconnect.
  - *Minor bug:* Unescaped `detail` string in Rich markup `banner.update(...)` (`app.py:294`).
  - *Dead code:* Unused `sleep_fn` parameter (`ws_client.py:49,58`).
- **4.2 Angular 22 Web UI (`web-ui/`):** Angular 22.3, Vitest 5, ESLint, Prettier, signal-based `DaemonRpcService`, Dashboard, WAI-ARIA Explorer (graph + A-MEM notes), Task Trace, `DESIGN.md` tokens, and passing `verify-a11y`.
  - *High gap:* `angular.lk` is configured/installed but completely unused (see §3.1).
  - *Medium gaps:* Diff preview is single-column `<pre>` rather than side-by-side; loading skeletons missing in Explorer and Task Trace; initial `connect()` failure does not trigger auto-reconnect; Dashboard shows all tasks rather than active/MCP delegations and calls `rpc.retry()` redundantly with `ShellComponent`; `ShellComponent` never disposes `TauriBridgeService` or displays sidecar status.
- **4.3 Tauri v2 Desktop (`desktop/`):** Tauri v2 Cargo setup, matching `frontendDist` (`../../web-ui/dist/web-ui/browser`), loopback CSP, and `sidecar.rs` lifecycle (spawn/attach, `/health` poll with 45s timeout, `sidecar:*` events, graceful `shutdown` RPC on exit, 4 Rust unit tests).
  - *Critical bug:* `withGlobalTauri` is not enabled in `tauri.conf.json`, so `TauriBridgeService` silently no-ops in Tauri v2 (see §3.1).
  - *Medium gaps:* `desktop/package.json` uses `"dev"`/`"build"` instead of `"tauri:dev"`/`"tauri:build"`; desktop manifests still show `"2.0.0-alpha.0"`.

### Phase 5: Verification, Cutover & Documentation — **PARTIAL (3 Gate Failures)**
- **E2E tests (`tests/e2e/`):** Real SQLite/git/pytest/live-daemon tests exist for lazy attention savings (`>= 70%`), delegation pass/escalation contract, multi-surface concurrency (TUI + WS + MCP + graph sync with 0 `SQLITE_BUSY`), and Phase 1 scaffold.
- **Docs & OKF regeneration:** `README.md` and `CHANGELOG.md` (`[2.0.0]`) updated; `.buddhi/docs/` regenerated with OKF docs for `core/` (100 files), `daemon/` (103 files), and `tui/` (33 files).
- **Failing Phase 5.4 release gates:** `ruff format --check .` (5 files), `mypy src/ tests/` (duplicate `conftest`), and `ste-lint` on `.buddhi/migration-guide.md` (24 violations).

---

## 3. Detailed Findings: Gaps, Missed Points & Bugs

### 3.1 Critical & High Priority

1. **[CRITICAL] Tauri v2 Sidecar Events Silently No-Op in Web UI**
   - **Locations:** `desktop/src-tauri/tauri.conf.json:11-21`, `web-ui/src/app/core/rpc/tauri-bridge.service.ts:27-46`, `web-ui/package.json`
   - **Cause:** `TauriBridgeService.init()` checks `'__TAURI_INTERNALS__' in win` and reads `win.__TAURI__?.event?.listen`. In Tauri v2, `app.withGlobalTauri` defaults to `false`, and `@tauri-apps/api` is not installed in `web-ui/package.json`. At runtime, `win.__TAURI__` is `undefined`, causing `init()` to return early without subscribing to `sidecar:starting`, `sidecar:ready`, or `sidecar:error`.
   - **Fix:** Add `"withGlobalTauri": true` under `"app"` in `desktop/src-tauri/tauri.conf.json` (or install and import `@tauri-apps/api/event`), and render `tauri.sidecarState()` / call `tauri.dispose()` in `web-ui/src/app/core/layout/shell.component.ts`.

2. **[HIGH] `/goal` Context Phase Does Not Retrieve Graph Nodes, Lazy Schemas, or A-MEM Notes**
   - **Location:** `src/buddhi/daemon/goal_loop.py:515-531`
   - **Cause:** Migration Guide Step 3.2 requires the Context phase to retrieve relevant code graph nodes (`graph_sync`), A-MEM notes, and lazy tool schemas within the 8K budget. Currently, `GoalRunner` only reads raw `target_files` via `_read_target_context(...)` and never queries `ToolVectorStore`, `LazySchemaLoader`, or `MemoryEngine.recall()`.
   - **Fix:** Wire optional `ToolVectorStore` / `MemoryEngine` lookup into the Context phase of `GoalRunner.run()`, bounded by the remaining 8K context budget.

3. **[HIGH] `mypy src/ tests/` Gate Blocked by Duplicate `conftest.py` Modules**
   - **Locations:** `tests/core/conftest.py`, `tests/daemon/conftest.py`, `tests/e2e/conftest.py`, `pyproject.toml`
   - **Cause:** `mypy src/ tests/` exits with code `2` (`error: Duplicate module named "conftest"`), preventing type-checking of the test suite. (`mypy src/` alone passes with `0` errors across `164` files.)
   - **Fix:** Add `[tool.mypy]` with `explicit_package_bases = true` and `namespace_packages = true` in `pyproject.toml` (or add `__init__.py` to `tests/core/`, `tests/daemon/`, `tests/e2e/`).

4. **[HIGH] Angular Layout Kit (`angular.lk`) Configured & Installed, But Completely Unused**
   - **Locations:** `web-ui/components.json:1-17`, `web-ui/package.json`, `web-ui/src/app/core/layout/shell.component.ts:15-169`, `DESIGN.md:119-121`
   - **Cause:** `components.json` and `package.json` install `@buddhilive/cli`, `@lucide/angular`, `@angular/cdk`, `class-variance-authority`, `clsx`, and `tailwind-merge`, yet `src/app/components/ui/` does not exist and zero `lk-*` components or Lucide icons are used. `ShellComponent` renders a plain Tailwind `<aside>` with raw Unicode glyphs (`◉`, `◈`, `▤`, `☰`, `☾`, `☀`) and lacks the responsive mobile sheet drawer specified in `DESIGN.md:119-121`.
   - **Fix:** Either scaffold and adopt the `angular.lk` sidebar/sheet/icon components (`lk-sidebar-provider`, `lk-sidebar`, `lk-sidebar-inset`, `@lucide/angular`) per `DESIGN.md`, or explicitly remove the unused dependencies and update `DESIGN.md` / migration docs.

---

### 3.2 Medium Priority

5. **Daemon Startup Missing `sync_code_graph_to_core` Projection**
   - **Locations:** `src/buddhi/daemon/session_manager.py:79-115`, `src/buddhi/daemon/server.py:141-159`
   - **Issue:** Migration Guide §1.3 requires projecting `tree-graph.db` into `core.db` whenever `buddhi generate` completes **or the daemon starts**. Currently only `generate` and `init` call `maybe_sync_core_db`.

6. **Python Ternary Precedence Bug in `graph_sync.py`**
   - **Location:** `src/buddhi/core/graph_sync.py:154,187`
   - **Issue:** `str(meta.get("description") or body.splitlines()[0] if body else "")` evaluates to `""` whenever `body` is empty, even if frontmatter `meta["description"]` is set.
   - **Fix:** Parenthesize: `str(meta.get("description") or (body.splitlines()[0] if body else ""))`.

7. **Web UI Missing Side-by-Side Diff & Non-Dashboard Loading Skeletons**
   - **Locations:** `web-ui/src/app/features/tasks/task-trace.component.ts:45,108-118`, `web-ui/src/app/features/explorer/explorer.component.ts:103,211`
   - **Issue:** Task Trace renders `last_diff` in a single `<pre><code>` block instead of a side-by-side diff preview; Explorer and Task Trace display plain `<p aria-busy="true">Loading ...</p>` text instead of skeleton placeholders.

8. **Web UI Connection & Dashboard State Nuances**
   - **Locations:** `web-ui/src/app/core/rpc/daemon-rpc.service.ts:69-77`, `web-ui/src/app/features/dashboard/dashboard.component.ts:174-184`, `web-ui/src/app/core/layout/shell.component.ts:174-220`
   - **Issues:**
     - Initial `connect()` failure sets `'disconnected'` without calling `scheduleReconnect()`.
     - Dashboard lists all recent tasks rather than filtering active/Antigravity MCP delegations, and `ngOnInit()` triggers `rpc.retry()` concurrently with `ShellComponent.ngOnInit()`'s `rpc.connect()`.
     - `ShellComponent` never calls `tauri.dispose()` on destroy.

9. **5 Python Files Fail `ruff format --check .`**
   - **Files:** `src/buddhi/scripts/ste_lint.py`, `src/buddhi/tui/app.py`, `src/buddhi/tui/ws_client.py`, `tests/daemon/test_daemon_cors_and_browse.py`, `tests/tui/test_tui_app.py`.
   - **Fix:** Run `uv run ruff format .`.

10. **Phase 5.4 `ste-lint` Gate Fails on `.buddhi/migration-guide.md`**
    - **Location:** `.buddhi/migration-guide.md` (`24` violations, `23` hard: long sentences, semicolons, synonym rotation, passive voice). `docs/deepcode-audit.md` passes cleanly (`0` violations).

11. **Desktop Script Names & Version Drift**
    - **Locations:** `desktop/package.json:4-10`, `desktop/src-tauri/Cargo.toml:3`, `desktop/src-tauri/tauri.conf.json:4`
    - **Issues:** Scripts are named `"dev"` / `"build"` instead of `"tauri:dev"` / `"tauri:build"` (Migration Guide §4.3); version is still `"2.0.0-alpha.0"` instead of `"2.0.0"`.

12. **Unescaped Rich Markup in TUI Disconnected Banner**
    - **Location:** `src/buddhi/tui/app.py:294`
    - **Issue:** `banner.update(f"DAEMON {state.upper()}: {detail}")` passes raw `detail` into a `Static` widget with `markup=True`; bracketed error text (e.g., `[Errno 111]`) can trigger Rich markup parsing errors. Wrap `detail` with `rich.markup.escape(...)`.

13. **MCP `buddhi_load_schema` Loses Cross-Call LRU Cache**
    - **Location:** `src/buddhi/mcp/tools/attention.py:66-69`
    - **Issue:** Instantiates a fresh `LazySchemaLoader(db)` on each MCP tool invocation instead of reusing a server-scoped loader instance.

14. **Unpinned `sqlite-vec` Dependency**
    - **Location:** `pyproject.toml:70`
    - **Issue:** `"sqlite-vec"` has no lower/upper version constraint despite Risk Register §4 recommending a pinned tested version.

15. **Tauri Rust Compilation Unverified in Current Shell**
    - **Location:** `desktop/src-tauri/`
    - **Issue:** `cargo check` failed with `linker 'link.exe' not found` (MSVC Build Tools missing from shell `PATH`). Verify `cargo check` and `npm run build` in a Developer PowerShell / CI environment with MSVC installed.

---

## 4. Unwanted, Dead & Leftover Code

| Item | Location | Details & Recommended Action |
| --- | --- | --- |
| Dead Phase 1 Angular templates | `web-ui/src/app/app.html`, `web-ui/src/app/app.css` | Unused Phase 1 placeholder (`"BuddhiAI CLI 2.0 — Phase 1 workspace shell"`); `app.ts:7` uses inline `template: '<router-outlet />'`. **Delete both files.** |
| Unused utility module | `web-ui/src/app/lib/utils/cn.ts` | Never imported anywhere in `web-ui/src/`. **Delete** unless adopting `angular.lk` components that use `cn()`. |
| Default `ng new` README | `web-ui/README.md` | Unedited Angular CLI boilerplate (`# WebUi`). **Replace** with Buddhi Web UI setup/build instructions or remove. |
| Stale pre-release version strings | `src/buddhi/daemon/session_manager.py:346`, `src/buddhi/daemon/server.py:161` | Hardcoded `"2.0.0-phase3"` and `"2.0.0-phase4"`. **Update** to read package version (`"2.0.0"` / `importlib.metadata.version("buddhi-ai")`). |
| Unused parameter | `src/buddhi/tui/ws_client.py:49,58` | `sleep_fn` / `self._sleep_fn` stored on `DaemonWSClient` but never called (`_run_loop` uses `asyncio.wait_for`). **Remove or wire into `_run_loop`.** |
| Unused `asyncio.Event` | `tests/e2e/test_multi_surface_concurrency.py:76,158` | `all_done = asyncio.Event()` is set but never awaited. **Remove.** |
| Unused `web-ui` packages | `web-ui/package.json` | `@lucide/angular`, `class-variance-authority`, `clsx`, `tailwind-merge`, `@angular/cdk` are unused unless `angular.lk` components are added. **Adopt or prune.** |
| Minor README & SDD staleness | `README.md:101,139`, `.buddhi/feature.json` | `README.md:101` only shows `npm run check` for desktop; `README.md:139` omits `core.db`/`daemon.pid`/`site/` from `.buddhi/.gitignore` summary; `.buddhi/feature.json` still points to `020-phase-5-verification` (close via `/close-spec` when ready). |
| Reference clones on disk | `temp/` (`deepcode`, `A11Y.md`, `autoharness`, `graphify`) | Properly gitignored and has 0 code references; can be deleted locally when no longer needed. |

---

## 5. Prioritized Remediation Checklist

1. **Fix Tauri v2 event bridge:** Set `"withGlobalTauri": true` in `desktop/src-tauri/tauri.conf.json`, wire `tauri.sidecarState()` + `tauri.dispose()` in `shell.component.ts`, align `desktop/` versions to `2.0.0`, and add `tauri:dev` / `tauri:build` scripts.
2. **Fix Python verification gates:** Add `[tool.mypy] explicit_package_bases = true` + `namespace_packages = true` in `pyproject.toml`, run `ruff format .`, and verify `mypy src/ tests/` and `ruff format --check .` both exit `0`.
3. **Close core/daemon functional gaps:**
   - Enrich `GoalRunner` Context phase (`goal_loop.py`) with `ToolVectorStore` + `MemoryEngine.recall()` within 8K budget.
   - Trigger `maybe_sync_core_db` on daemon startup (`server.py` / `session_manager.py`).
   - Fix ternary precedence in `graph_sync.py:154,187`, escape `detail` in `tui/app.py:294`, and persist `LazySchemaLoader` across MCP calls.
4. **Resolve `web-ui` UI/UX & dead-code items:** Adopt `angular.lk` components (or prune unused deps), add side-by-side diff + Explorer/Task Trace skeletons, fix initial WS reconnect & Dashboard double-retry, and delete `app.html`, `app.css`, unused `cn.ts`, and stale `web-ui/README.md`.
5. **Clean up release hygiene:** Replace `"2.0.0-phase3"` / `"2.0.0-phase4"` version strings, remove dead `sleep_fn` / `all_done`, pin `sqlite-vec`, run `cargo check` in an MSVC-enabled shell, and close `.buddhi/specs/020-phase-5-verification` via `/close-spec`.
