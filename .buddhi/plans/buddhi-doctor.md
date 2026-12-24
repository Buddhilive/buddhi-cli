# Implementation Plan: `buddhi doctor`

> Status: Draft — awaiting approval before implementation.  
> Scope: Read-only CLI diagnostics command (`src/buddhi/cli/cmd_doctor.py` + `src/buddhi/cli/app.py` + tests).

## Goals & Confirmed Decisions

1. **Read-only checks** covering three sections:
   - Global capability graph (`capabilities.db`)
   - Per-project installation (`.agents/` bootstrap, `mcp_config.json`, `.buddhi/graphs/tree-graph.db`)
   - Optional `LiteRT-LM` CLI & local embedding endpoint
2. **CLI flags**: `--repo <path>`, `--global-db <path>`, and `--json` (matching `cmd_init.py` and `cmd_generate.py`).
3. **LiteRT-LM policy**: Missing `litert-lm` CLI or unreachable `BUDDHI_LITERT_URL` is a **warning** (exit `0`) by default and recommends installing/enabling `LiteRT-LM`. It becomes a **fail** (exit `1`) when `BUDDHI_EMBEDDINGS=1` (`cfg.embeddings_enabled` is `True`).
4. **Styling**: Use `rich>=13.9.0` (already in `pyproject.toml:17`) for modern terminal output (summary panel, grouped status tables, color-coded pass/warn/fail badges, inline remediation hints) with Windows-safe symbols.
5. **Exit code**: `0` when zero checks have status `fail`; `1` when any check has status `fail`.

## Architecture & DAG Compliance

Strictly respects `AGENTS.md` 4-layer DAG:
`core` -> `{capabilities/store, capabilities/embeddings, codegraph, memory}` -> `capabilities/{gating,retrieval,session,catalog,migrate}` -> `{mcp, cli}`

- New module `src/buddhi/cli/cmd_doctor.py` lives in the `cli` layer and reuses existing primitives:
  - `load_config` (`src/buddhi/core/config.py:92`)
  - `resolve_repo_root`, `code_graph_db_path`, `repo_scope_for` (`src/buddhi/core/paths.py:9,25,35`)
  - `validate_loopback_http_url` (`src/buddhi/core/security.py`)
  - `CapabilityStore(path, read_only=True)` and `validate_integrity()` (`src/buddhi/capabilities/store.py:880`)
  - `CodeGraphStore(path)._connect(read_only=True)` (`src/buddhi/codegraph/store.py:72,77`)
  - `BOOTSTRAP_DIR` (`src/buddhi/capabilities/catalog.py:13`)

Zero new dependencies are required (`typer` and `rich` are already installed).

## Data Model (`src/buddhi/cli/cmd_doctor.py`)

```python
Status = Literal["pass", "warn", "fail"]

@dataclass(slots=True)
class CheckResult:
    group: Literal["global", "project", "litert"]
    id: str
    label: str
    status: Status
    detail: str
    fix: str | None = None
```

Helper `run_doctor(repo_root: Path, cfg: BuddhiConfig) -> list[CheckResult]` keeps check logic pure and easy to test independent of Rich rendering.

## Checks & Remediation Rules

### 1. Global Capability Graph (`group="global"`)

| Check ID | Logic | Status | Remediation (`fix`) |
| --- | --- | --- | --- |
| `global_db_exists` | `cfg.capabilities_db.is_file()` | `pass` if exists, else `fail` | `Run: buddhi init --repo <repo>` (or `buddhi capabilities seed`) |
| `global_db_integrity` | Open `CapabilityStore(cfg.capabilities_db, read_only=True)` and call `validate_integrity()` (`store.py:880`) | `pass` if `ok` is `True`; `fail` on corruption or `sqlite3.Error` | `Back up and delete <db>, then run: buddhi init --repo <repo>` |
| `global_catalog_seeded` | Check `capabilities > 0` from `validate_integrity()` result; also report `edges`, `resources`, `embeddings` counts in `detail` | `pass` if `capabilities > 0`, else `warn` | `Run: buddhi capabilities seed` |

### 2. Per-Project Installation (`group="project"`)

| Check ID | Logic | Status | Remediation (`fix`) |
| --- | --- | --- | --- |
| `project_rule` | `.agents/rules/buddhi-mcp.md` exists and is non-empty | `pass` if valid, else `fail` | `Run: buddhi init --repo <repo>` |
| `project_hooks` | `.agents/hooks.json` exists, parses as valid JSON object, and referenced script files under `.agents/hooks/` exist (matching `src/buddhi/assets/bootstrap/hooks.json`) | `pass` if valid & scripts exist; `warn` if missing scripts; `fail` if `hooks.json` missing or invalid JSON | `Run: buddhi init --repo <repo>` |
| `project_mcp_config` | `.agents/mcp_config.json` exists, parses as JSON object, and `mcpServers.buddhi` is a dict with `command` and `args` (matching `cmd_init.py:33-63`) | `pass` if valid, else `fail` | `Run: buddhi init --repo <repo>` |
| `project_code_graph` | `code_graph_db_path(repo_root)` exists; open read-only with `CodeGraphStore._connect(read_only=True)` (`store.py:77`), run `PRAGMA quick_check;`, count `nodes` and `edges` | `pass` if `ok` & `nodes > 0`; `warn` if `ok` & `nodes == 0`; `fail` if missing or corrupt | `Run: buddhi generate <repo>` |

### 3. LiteRT-LM Optional Embeddings (`group="litert"`)

| Check ID | Logic | Status | Remediation (`fix`) |
| --- | --- | --- | --- |
| `litert_cli` | `shutil.which("litert-lm")` | `pass` if found (show resolved path); else `fail` if `cfg.embeddings_enabled` else `warn` | `Install LiteRT-LM CLI (recommended for hybrid semantic search), then run \`litert-lm serve\`.` |
| `litert_endpoint` | Validate `cfg.litert_base_url` via `validate_loopback_http_url`; if valid, send lightweight loopback probe (`ProxyHandler({})`, no redirects, short timeout `cfg.litert_connect_timeout`/`cfg.litert_read_timeout`) to `/v1/models` or `POST /v1/embeddings` | `pass` if reachable; `fail` if URL invalid or unreachable **and** `cfg.embeddings_enabled`; else `warn` | `Start \`litert-lm serve\` on <url> and set BUDDHI_EMBEDDINGS=1 (recommended), then run \`buddhi capabilities reindex --embeddings\`.` |

## Rich Terminal Output Design

- Use `rich.console.Console` (avoid forcing UTF-8 glyphs that break Windows `cp1252`: e.g. `[OK]`, `[WARN]`, `[FAIL]` or check `console.encoding` for safe symbols `✓`/`!`/`✗` vs ASCII fallback).
- Layout:
  1. **Header Panel**: `BuddhiAI v2.0.0 Doctor` with resolved `repo_root`, `capabilities_db`, and `embeddings` mode (`enabled` / `disabled (recommended: enable LiteRT-LM)`).
  2. **Three grouped tables** (`Global Capability Graph`, `Project Installation`, `LiteRT-LM (Recommended)`), columns: `Status`, `Check`, `Details`.
  3. **Actionable Remediation Panel** (rendered only if any `warn` or `fail` exists): bulleted list showing each non-pass check label and exact `Fix:` command.
  4. **Summary Footer**: `X passed · Y warning(s) · Z failed` styled green/yellow/red.

## `--json` Output Schema

```json
{
  "ok": true,
  "repo_root": "...",
  "capabilities_db": "...",
  "embeddings_enabled": false,
  "summary": { "pass": 7, "warn": 2, "fail": 0 },
  "checks": [
    {
      "group": "global",
      "id": "global_db_exists",
      "label": "Global DB file",
      "status": "pass",
      "detail": "...",
      "fix": null
    }
  ]
}
```

## Target Files & Ordered Steps

1. **Create `src/buddhi/cli/cmd_doctor.py`**:
   - Implement `CheckResult`, `run_doctor`, check helpers (`_check_global`, `_check_project`, `_check_litert`), Rich renderer (`_render_rich`), and Typer command `doctor_command`.
   - Ensure strict read-only behavior (never call `CapabilityStore(...)` without `read_only=True`; never create parent dirs or DB files).
2. **Edit `src/buddhi/cli/app.py`**:
   - Import `doctor_command` and register `app.command("doctor")(doctor_command)` alongside `init`, `generate`, `mcp` (`app.py:18-20`).
3. **Create `tests/integration/test_buddhi_doctor.py`**:
   - Cover real behavior without brittle coupling to Rich box-drawing characters:
     - **Freshly initialized repo + mocked `litert-lm` absent**: exit `0`, global & project checks `pass`, `litert_*` checks `warn` with remediation mentioning `LiteRT-LM`, `--json` schema valid.
     - **Missing global DB & uninitialized repo**: exit `1`, `global_db_exists`, `project_rule`, `project_hooks`, `project_mcp_config`, `project_code_graph` are `fail` with `buddhi init` / `buddhi generate` fixes. Does **not** create `.buddhi/` or `capabilities.db` (read-only invariant).
     - **Corrupt `mcp_config.json` / missing hook script**: reports `fail` / `warn` accurately with fixes.
     - **`BUDDHI_EMBEDDINGS=1` with missing `litert-lm` CLI / unreachable endpoint**: exit `1` and `litert_*` checks are `fail`.
     - **Mocked `litert-lm` present + reachable loopback endpoint**: all checks `pass`, exit `0`, no remediation panel text.
     - **Rich output smoke test**: default (non-JSON) invocation renders section headers, check labels, and remediation hint text without encoding errors.

## Verification

Run commands from `AGENTS.md`:
1. `uv run ruff check src tests && uv run ruff format --check src tests`
2. `uv run mypy src`
3. `uv run pytest -m "not benchmark and not live_llm"`
4. Manual check: `uv run buddhi doctor` and `uv run buddhi doctor --json`

## Notes

- Specialist subagents (`backend-specialist`, `testing-specialist`) could not start in this environment because their configs reference unregistered legacy MCP tools (`buddhi_search`, `buddhi_read`, `buddhi_graph`, `buddhi_memory`), so this plan was authored directly from the inspected source files.
