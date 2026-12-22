# BuddhiAI CLI 2.0 — Migration Audit Report #2

- **Audit Date:** 2026-12-21
- **Baseline Plan:** `.buddhi/migration-guide.md`
- **Previous Audit:** `.buddhi/migration-report.md`
- **Repository:** `buddhi-cli` (`pyproject.toml` version `2.0.0`)
- **Overall Verdict:** **Migration Core Complete — Fails Full Release & Antigravity Authoring Criteria (Conditional Hold)**

Since `.buddhi/migration-report.md`, almost every previously reported Python, TUI, Desktop, and Angular `angular.lk` defect has been remediated (`387` passing Python tests, `mypy src/ tests/` clean on `257` files, `ruff check` and `ruff format` clean on `609` files, `angular.lk` components adopted, side-by-side diff added, `withGlobalTauri: true` enabled).

However, this second independent audit surfaces **3 major architectural/requirement gaps** (most notably the **absence of deterministic Antigravity MCP tools for adding skills, workflows, rules, and agents**), **4 failing verification gates** (including two **regressions** in `web-ui` lint and `verify-a11y` introduced by the `angular.lk` remediation), and **5 minor dead-code / hygiene items**.

---

## 1. Executive Scorecard Against User Requirements

| Requirement | Status | Summary |
| --- | --- | --- |
| **Migration Plan (`.buddhi/migration-guide.md`) Phases 1–5** | **Substantially Done (4 Gate Failures)** | All 5 phases are implemented and tested; `web-ui` ESLint (`30` errors), `verify-a11y` (`2` errors, regressed), `ste-lint` on `migration-guide.md` (`24` violations), and stale `uv.lock` / unverified MSVC `cargo check` remain. |
| **DeepCode Core Functionalities (`temp/deepcode`)** | **Partial (Clean-Room Core Present, Advanced Controls Missing)** | Zero `temp/deepcode` imports/references. Core JSON-RPC/WS daemon, `/goal` edit+verify loop, `exec --json`, and Tauri v2 sidecar lifecycle are implemented cleanly. Missing: real WS ping/pong heartbeat, `event/replay`, `/goal` pause/reopen/clear/checks commands, `exec --detach`, and approval/thread RPCs. |
| **LiteRT-LM CLI Serving Gemma 4 Models** | **Implemented (CLI Contract & Embeddings Unverified Live)** | `LiteRTLMAdapter` (`gemma-4-e4b`) is the sole runtime inference backend with strict 8K budget, env sanitization, and zero cloud LLM calls. Gaps: hardcoded `[exe, "--model", path]` + stdin CLI invocation without version probe or live smoke run; runtime embeddings hardcoded to `HashTFIDFEmbeddingProvider`; heuristic-only token counter. |
| **Core MCP for Antigravity to Deterministically Add Skills, Workflows, Rules, etc.** | **MISSING (Critical Gap)** | `buddhi-mcp` exposes 11 tools (`7` v1 + `4` v2), **none** of which deterministically author/update Antigravity **workflows**, **rules**, or **agents**. Only `stage_skill` exists (v1 AutoHarness intent queue, skills-only, blocks native skills). `graph_sync.py` also never indexes `.agents/workflows/` or `.agents/rules/` into `core.db`. |

---

## 2. Verification Gate Results

> **Environment Note:** Bare `uv run ...` fails in the offline sandbox because `pyproject.toml` was updated (`2026-12-21`) after `uv.lock` (`2026-12-10`), triggering a PyPI resolution attempt (`403 Forbidden`). Running `uv run --no-sync` / `.venv\Scripts\...` exercises the installed `.venv`.

| Gate | Command | Exit Code | Result & Evidence |
| --- | --- | --- | --- |
| Reference Isolation | Recursive search for `temp/deepcode` across `src/`, `web-ui/`, `desktop/` | `0` | **PASS** — `0` matches. |
| Python Unit & E2E Tests | `uv run --no-sync pytest` | `0` | **PASS** — `387 passed, 13 skipped` in `68.02s` (all `tests/rtk/*` pass). |
| Ruff Lint | `uv run --no-sync ruff check .` | `0` | **PASS** — `All checks passed!` |
| Ruff Format | `uv run --no-sync ruff format --check .` | `0` | **PASS** — `609 files already formatted` *(fixed since Report #1)*. |
| Mypy Full Gate | `uv run --no-sync mypy src/ tests/` | `0` | **PASS** — `Success: no issues found in 257 source files` *(fixed since Report #1)*. |
| Web UI Build | `npm run build` (in `web-ui/`) | `0` | **PASS** — `web-ui/dist/web-ui` (`424.61 kB` initial). |
| Web UI Tests | `npm test` (in `web-ui/`) | `0` | **PASS** — `8` test files, `12` tests passed (Vitest `v5.1.2`). |
| Web UI Lint | `npm run lint` (in `web-ui/`) | `1` | **FAIL (Regression)** — `30` ESLint errors (`28` `lk` selector prefix mismatches in `src/app/components/ui/**`, `2` `@typescript-eslint/array-type` in `diff-parser.ts:22-23`). |
| A11Y Static Gate | `.venv\Scripts\buddhi.exe scripts verify-a11y web-ui --src src` | `1` | **FAIL (Regression)** — `2` errors (`[freshness]` `REPORT.md` older than UI changes, `[gate-declared]` stale PASS), `2` warnings (`[independence]`, `[guide-coverage]` `sidebar.ts:131` matches `guide-modals`). |
| STE-100 Lint Gate | `.venv\Scripts\buddhi.exe scripts ste-lint docs/deepcode-audit.md .buddhi/migration-guide.md` | `1` | **FAIL** — `docs/deepcode-audit.md`: `0` violations; `.buddhi/migration-guide.md`: `24` violations (`23` hard). |
| Lockfile Freshness | `uv run pytest` (without `--no-sync`) | `1` | **FAIL (Stale `uv.lock`)** — `pyproject.toml` drifted from `uv.lock`; requires `uv lock` in a networked environment. |
| Desktop Rust Check | `cargo check --manifest-path desktop/src-tauri/Cargo.toml` | `101` | **BLOCKED (Env)** — MSVC `link.exe` unavailable in this shell (`CARGO_TARGET_DIR` also points outside sandbox by default). |

---

## 3. Resolution Status of Previous Audit (`migration-report.md`)

All **11** actionable code defects from Report #1 were verified against the current tree:

- **Fixed (10/11):**
  1. Tauri v2 `"withGlobalTauri": true` enabled (`desktop/src-tauri/tauri.conf.json:11`), `tauri.sidecarState()` + `tauri.dispose()` wired in `web-ui/src/app/layout/shell/shell.component.ts`.
  2. `GoalRunner._build_enriched_context()` (`src/buddhi/daemon/goal_loop.py:310-361`) now queries `ToolVectorStore`, `LazySchemaLoader`, and `MemoryEngine.recall()` within budget.
  3. `mypy src/ tests/` passes (`[tool.mypy]` overrides in `pyproject.toml:93-107`).
  4. `angular.lk` UI primitives (`badge`, `breadcrumb`, `button`, `card`, `icon`, `separator`, `sidebar`, `skeleton`) and `@lucide/angular` icons adopted across Shell, Dashboard, Explorer, and Task Trace.
  5. Daemon startup projects `tree-graph.db` and capabilities via `_sync_startup_graph()` (`src/buddhi/daemon/server.py:143-157`).
  6. Ternary precedence fixed in `src/buddhi/core/graph_sync.py:169,202`.
  7. Side-by-side diff (`diff-parser.ts` + `task-trace.component.ts:139-197`) and `lk-skeleton` loaders added to Explorer & Task Trace; `DaemonRpcService.connect()` calls `scheduleReconnect()` on initial failure; Dashboard filters active/MCP delegations without double-retrying.
  8. `ruff format --check .` passes; `tui/app.py:294` uses `escape(detail)`; `tui/ws_client.py` removed dead `sleep_fn`; `mcp/tools/attention.py` caches `_SCHEMA_LOADERS` per workspace; `sqlite-vec>=0.1.9,<0.2.0` pinned; desktop scripts (`tauri:dev`, `tauri:build`) and versions (`2.0.0`) aligned; dead `app.html`/`app.css` and `all_done` removed; `web-ui/README.md` updated; stale `"2.0.0-phase3/4"` strings replaced with `__version__`.
- **Still Open (1/11 + 2 Regressions):**
  - `.buddhi/migration-guide.md` still has `24` `ste-lint` violations; MSVC `cargo check` remains unverified in this shell.
  - Adopting `angular.lk` introduced `30` `web-ui` ESLint errors and caused `verify-a11y` to fail due to stale `web-ui/REPORT.md`.

---

## 4. Deep Audit of Strategic Requirements

### 4.1 DeepCode (`temp/deepcode`) Core Functionality Parity

`docs/deepcode-audit.md` extracted 4 clean-room contracts from `temp/deepcode` with zero code coupling. Comparing the implemented code against those 4 contracts:

| DeepCode Core Area | Implemented in `buddhi-cli` 2.0 | Missing / Divergent vs. `docs/deepcode-audit.md` |
| --- | --- | --- |
| **JSON-RPC 2.0 / WS Daemon** (`src/buddhi/daemon/`) | Loopback FastAPI HTTP (`/rpc`, `/health`) + WS (`/ws`), 9 RPC methods (`initialize`, `shutdown`, `daemon.health`, `session.create`, `task.submit`, `task.list`, `task.get`, `graph.query`, `memory.search`), drain mode (`-32000 SERVICE_DRAINING`), max 32 clients, 1024-frame/8 MiB outbox, 4 MiB inbox, normal(8)/slow(4) semaphores, binary-frame `1003` rejection, `task.stream` & `server.warning`. | 1. **WS Heartbeat is a no-op** (`server.py:345-353`): `_ws_writer` waits `heartbeat_interval_s` and simply `continue`s without sending a ping or enforcing `WS_HEARTBEAT_TIMEOUT_S = 2.0`.<br>2. **No `event/replay`** or durable event log for recovering missed frames after `1013` backpressure disconnect.<br>3. **No `thread/*`, `turn/*`, `approval/respond`, or config-reload notifications** (`skills.changed`, `mcp.changed`). |
| **`/goal` Execution & Verification Loop** (`src/buddhi/daemon/goal_loop.py`) | `pending -> running -> verify -> passed | escalated`, strict `PatchValidator` allowlist & symlink/traversal guard, RTK-filtered `verify_cmd` (`shell=False`), `git diff` capture, verification memory note, capped `<= 2000`-char escalation digest, enriched graph/schema/memory context. | 1. **No `paused` / `reopen` / `cleared` goal states** or TUI `/goal show|status|pause|resume|clear|checks` grammar (`tui/app.py:29-56` only parses `/goal <text> [--verify] [--files]`).<br>2. **No verifier `impossible` short-circuit or stalled-progress-marker guard** (relies solely on `max_attempts`).<br>3. **No two-step confirmation** for agent-proposed `verify_cmd` checks. |
| **Headless Worker (`exec --json`)** (`src/buddhi/commands/exec_cmd.py`) | `--goal`, `--verify`, `--files`, `--max-attempts`, `--json` (NDJSON events), `--json-result` (canonical terminal JSON schema), exit codes `0`/`1`/`130`, secret redaction. | **No `--detach`** mode and **no `--transcript summary|normal|verbose`** flag (documented in `docs/deepcode-audit.md` §3.1). |
| **Tauri v2 Desktop Sidecar** (`desktop/src-tauri/src/sidecar.rs`) | `AtomicU64` generation guard, attach-to-existing or spawn `buddhi daemon start`, `/health` polling (45s timeout), `sidecar:starting`/`sidecar:ready`/`sidecar:error` events, graceful `shutdown` RPC on exit, 4 Rust unit tests. | Shutdown exit grace is `5s` (`sidecar.rs:14`) rather than `35s` in `deepcode-audit.md` §4.4 (acceptable for loopback HTTP daemon, but worth documenting). |

### 4.2 LiteRT-LM CLI & Gemma 4 Model Dependency Audit

- **Verified:**
  - `LiteRTLMAdapter` (`src/buddhi/daemon/litert_adapter.py`) is the **only** production model adapter wired into `SessionManager` (`session_manager.py:104`), `buddhi exec` (`exec_cmd.py:51`), and `buddhi_delegate_task` (`mcp/tools/delegate.py:111`).
  - Defaults to `DEFAULT_MODEL_NAME = "gemma-4-e4b"`, requires `BUDDHI_LITERT_BIN` and `BUDDHI_MODEL_PATH`, strips `HTTP_PROXY`/`HTTPS_PROXY`/`*_API_KEY`/`*_TOKEN`/`*_SECRET` from child env, enforces `window.total_tokens <= window.max_token_budget` (`8000`), caps stdout at `1 MiB`, and streams tokens incrementally.
  - Zero external cloud LLM SDKs (`openai`, `anthropic`, `google-genai`) in `pyproject.toml` or `src/buddhi/`.
- **Gaps & Risks:**
  1. **[HIGH] Unverified LiteRT-LM CLI Flag Contract:** `litert_adapter.py:148-156` hardcodes `[exe, "--model", raw_model]` with prompt piped to `stdin`. Real LiteRT-LM CLI distributions often use subcommands/flags (e.g., `litert_lm` / `lit run <model> --backend=...`) and Risk Register §4 explicitly called for a CLI version probe—none is implemented, and `@pytest.mark.live_litert` has not been executed against a real Gemma 4 E4B binary/model.
  2. **[MEDIUM] Runtime Embeddings Hardcoded to `HashTFIDFEmbeddingProvider`:** `SessionManager` (`session_manager.py:100`), `mcp/tools/{attention,recall,delegate}.py`, and `commands/exec_cmd.py` all hardcode `HashTFIDFEmbeddingProvider(dimension=768)`. `EmbeddingGemma2Provider` (`src/buddhi/core/embeddings.py:115`) is never instantiated in production code and has no real local model loader (raises `CoreError` unless a custom `embed_fn` is injected).
  3. **[LOW] Heuristic-Only Token Counter:** `ContextManager` uses `HeuristicTokenCounter` (`ceil(len(text) / 4)`) rather than a Gemma 4 tokenizer; CJK/code-heavy prompts could under-estimate real Gemma token counts near the 8,000-token ceiling.

### 4.3 Antigravity MCP Deterministic Authoring (`skills`, `workflows`, `rules`, `agents`)

**This is the single largest gap relative to the user's stated requirement.**

Inspecting `src/buddhi/mcp/server.py`, `buddhi-mcp` currently exposes **11 tools**:
- **Read-only v1 (5):** `buddhi_graph`, `buddhi_search`, `buddhi_read`, `check_contrast`, `verify_a11y`
- **Read/Write v1 (2):** `buddhi_memory` (OKF memory notes), `stage_skill` (AutoHarness intent queue)
- **v2 Core/Daemon (4):** `buddhi_attention_route`, `buddhi_load_schema`, `buddhi_memory_recall`, `buddhi_delegate_task`

**Concrete Gaps:**
1. **[CRITICAL] No Deterministic MCP Tools for Antigravity Artifacts:** There is **no** MCP tool to deterministically create, update, validate, list, or remove:
   - **Skills** directly in `.agents/skills/<name>/SKILL.md` (with schema/frontmatter validation + immediate `core.db` sync). `stage_skill` only appends to an AutoHarness intent queue for turn-end admission, rejects native skills, and requires `evidence`.
   - **Workflows** in `.agents/workflows/<name>.md` (or skill-based slash workflows).
   - **Rules** in `.agents/rules/<name>.md` (with frontmatter/scope validation).
   - **Agents** in `.agents/agents/<name>.md`.
2. **[HIGH] `graph_sync.py` Omits Workflows and Rules from `core.db`:** `sync_capabilities_to_core()` (`src/buddhi/core/graph_sync.py:143-244`) indexes `.agents/skills/*/SKILL.md`, `.agents/agents/*.md`, and MCP tools, but **never scans `.agents/workflows/` or `.agents/rules/`**. Although `kind='workflow'` is part of the `graph_nodes` schema, `buddhi_attention_route` tool docs, and the Web UI Explorer dropdown, `0` workflow nodes are ever populated by `graph_sync.py`.

---

## 5. Prioritized Findings: Remaining Gaps, Bugs & Unwanted Code

### 5.1 Critical & High Priority

1. **[CRITICAL] Missing Deterministic Antigravity MCP Authoring Tools (Skills, Workflows, Rules, Agents)**
   - **Location:** `src/buddhi/mcp/server.py`, `src/buddhi/mcp/tools/`
   - **Fix:** Add deterministic MCP tools (e.g., `buddhi_manage_artifact` or dedicated `buddhi_add_skill`, `buddhi_add_workflow`, `buddhi_add_rule`, `buddhi_add_agent`) that validate YAML frontmatter, confine writes strictly to `.agents/{skills,workflows,rules,agents}/` (reusing `PatchValidator`-style path safety), run `ste-lint` if applicable, and immediately upsert the node + embedding into `.buddhi/core.db`.

2. **[HIGH] `web-ui` ESLint Gate Fails (`30` Errors — Regression)**
   - **Locations:** `web-ui/eslint.config.js`, `web-ui/src/app/components/ui/**/*.ts`, `web-ui/src/app/features/tasks/diff-parser.ts:22-23`
   - **Fix:** Allow `lk` prefix alongside `app` in `web-ui/eslint.config.js` (`@angular-eslint/component-selector` and `@angular-eslint/directive-selector`), and change `Array<...>` to `...[]` in `diff-parser.ts:22-23`.

3. **[HIGH] `verify-a11y` Static Gate Fails (`2` Errors, `2` Warnings — Regression)**
   - **Locations:** `web-ui/REPORT.md`, `web-ui/src/app/components/ui/sidebar/sidebar.ts:131`
   - **Fix:** Update `web-ui/REPORT.md` date/evidence after the `angular.lk` UI edits, document `guide-modals` coverage in `REPORT.md §3`, and run a fresh-context subagent verification to clear the `independence` warning.

4. **[HIGH] LiteRT-LM CLI Flag Contract Unverified & Missing Version Probe**
   - **Location:** `src/buddhi/daemon/litert_adapter.py:148-156`
   - **Fix:** Make CLI args template/subcommand configurable (e.g., `BUDDHI_LITERT_ARGS` or adapter config), add a `--version` / help startup probe, and execute `pytest -m live_litert` against an actual LiteRT-LM CLI + Gemma 4 E4B model file.

5. **[HIGH] `graph_sync.py` Does Not Index `.agents/workflows/` or `.agents/rules/`**
   - **Location:** `src/buddhi/core/graph_sync.py:143-244`
   - **Fix:** Index `.agents/workflows/*.md` as `kind='workflow'` and `.agents/rules/*.md` (extend `graph_nodes.kind` check constraint or map appropriately) so `buddhi_attention_route` and Web UI Explorer surface them.

### 5.2 Medium Priority

6. **WebSocket Heartbeat Ping/Pong Is a No-Op** (`src/buddhi/daemon/server.py:345-353`)
   - `_ws_writer` ignores timeout without sending a WS ping or enforcing `WS_HEARTBEAT_TIMEOUT_S`. Implement ping/pong or remove the unused timeout constant.
7. **Stale `uv.lock` Causes Bare `uv run` Failure Offline** (`uv.lock` vs `pyproject.toml`)
   - Run `uv lock` in a networked environment so `uv run pytest` works without `--no-sync`.
8. **DeepCode Parity Gaps (`event/replay`, `/goal` Controls, `exec --detach`)**
   - `docs/deepcode-audit.md` specifies `event/replay`, `/goal pause|resume|reopen|clear|checks`, and `exec --detach`, which are not yet implemented in `daemon/session_manager.py`, `tui/app.py`, or `commands/exec_cmd.py`.
9. **Runtime Embeddings Hardcoded to `HashTFIDFEmbeddingProvider`**
   - Wire an env/config factory (`BUDDHI_EMBEDDING_BACKEND=hash|gemma2`) across `SessionManager`, `exec_cmd.py`, and `mcp/tools/{attention,recall,delegate}.py` instead of instantiating `HashTFIDFEmbeddingProvider` directly in 5 places.
10. **STE-100 Lint Gate Fails on `.buddhi/migration-guide.md`** (`24` violations, `23` hard)
    - Rewrite violating sentences in `.buddhi/migration-guide.md` (or remove it from the Phase 5.4 gate command) so `ste-lint` exits `0`.
11. **Desktop `cargo check` / `tauri:build` Unverified in Current Shell**
    - Run `cd desktop && npm run check && npm run tauri:build` in an MSVC Developer PowerShell / Windows CI runner.

### 5.3 Unwanted, Dead & Leftover Code

| Item | Location | Details & Recommended Action |
| --- | --- | --- |
| Unused protocol constants | `src/buddhi/daemon/protocol.py:33,38` | `WS_HEARTBEAT_TIMEOUT_S` and `PHASE3_METHODS` are defined but never imported or referenced anywhere in `src/` or `tests/`. **Wire into WS heartbeat / RPC validation or delete.** |
| Unwired `EmbeddingGemma2Provider` | `src/buddhi/core/embeddings.py:115-153` | Only referenced in `tests/core/test_tool_attention.py`; never used by daemon/MCP/CLI. **Wire via provider factory or document as test-only stub.** |
| Redundant desktop npm scripts | `desktop/package.json:7-10` | Duplicate pairs (`"dev"`/`"tauri:dev"`, `"build"`/`"tauri:build"`). Harmless, but can be kept intentionally for compatibility. |
| Active SDD pointer | `.buddhi/feature.json` | Still points to `.buddhi/specs/020-phase-5-verification`. **Archive via `/close-spec`** once release gates pass. |
| Reference clones on disk | `temp/` (`deepcode`, `A11Y.md`, `autoharness`, `graphify`) | Properly gitignored with `0` code references; **delete locally** once migration cutover is finalized. |

---

## 6. Recommended Action Plan Before 2.0.0 Tag

1. **Add deterministic Antigravity MCP authoring tools** (`skills`, `workflows`, `rules`, `agents`) in `src/buddhi/mcp/` and index `.agents/workflows/` + `.agents/rules/` in `graph_sync.py`.
2. **Fix the two `web-ui` regressions:** update `web-ui/eslint.config.js` (`lk` prefix) + `diff-parser.ts:22-23`, and refresh `web-ui/REPORT.md` so `npm run lint` and `buddhi scripts verify-a11y web-ui --src src` both exit `0`.
3. **Validate LiteRT-LM CLI live:** add configurable CLI args + version probe to `LiteRTLMAdapter`, and run `pytest -m live_litert` with real Gemma 4 E4B weights.
4. **Close remaining release hygiene:** run `uv lock`, implement or prune `WS_HEARTBEAT_TIMEOUT_S`/`PHASE3_METHODS`, fix `.buddhi/migration-guide.md` `ste-lint` violations, run `cargo check` in an MSVC shell, and close `020-phase-5-verification` via `/close-spec`.
