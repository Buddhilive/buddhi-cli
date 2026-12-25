# BuddhiAI CLI

BuddhiAI CLI (`buddhi-ai`) is a local-first harness for coding agents combining per-project `.agents/` skills, specialist agent playbooks, a SQLite code graph, OKF v0.2 project memory, and TokenWise output compression. It supports Google Antigravity's built-in `/grill-me` and `/plan` modes without shipping any Spec-Driven Development (SDD) workflow or capability graph database.

For agent-specific constraints and canonical repo rules, see [AGENTS.md](AGENTS.md).

## Quick start

```powershell
# Sync dev dependencies into the local .venv
uv sync --extra dev

# Optional: DuckDB invocation metrics and Textual dashboard
uv sync --extra dev --extra metrics --extra tui

# Bootstrap .agents/ (skills, rule, specialist agents, hooks, mcp_config.json, memory)
uv run buddhi init

# Preview changes without writing or deleting files
uv run buddhi init --dry-run

# Refresh the per-repo code graph
uv run buddhi generate

# Verify .agents/, code graph, TokenWise, metrics, and optional LiteRT-LM
uv run buddhi doctor
```

## Using with Google Antigravity `/grill-me` and `/plan`

Buddhi never shadows Antigravity's built-in `/plan` or `/grill-me` commands. Instead, `buddhi init` installs:

- **Skills** in `.agents/skills/` aligned with native planning and interviewing (`grill-interview-prompts`, `plan-checklist`, `code-navigation`, `tokenwise`, `okf-context`, `system-design`, `explore-unknowns`, `verify`, `review`, `code-review`, `debug`, `a11y`, `antislop*`, and more).
- **One minimal rule** at `.agents/rules/buddhi.md` directing agents to use the MCP tools, delegate verbose commands to `terminal-runner`, and align with `/grill-me` and `/plan`.
- **10 specialist agents** in `.agents/agents/`, with `terminal-runner` specialized for TokenWise compression and recall.
- **Hooks & MCP config**: `tokenwise_hook.py`, `graph_context.py`, `guard_destructive.py`, `autoharness_hook.py`, and `.agents/mcp_config.json`.

## MCP Server (`buddhi-mcp`)

The FastMCP StdIO server exposes 5 tools:

- `buddhi_graph` — code graph stats, architecture, BFS traversal, call paths, change blast radius, and indexing.
- `buddhi_search` — lexically anchored k-hop graph search with text fallback.
- `buddhi_read` — focused file slice or symbol range reads strictly inside the active repository.
- `buddhi_memory` — search, read, list, add, and update OKF v0.2 project memory concepts.
- `tokenwise_recall` — retrieve omitted lines from outputs trimmed by TokenWise.

## Run from `src/` with `PYTHONPATH`

```powershell
# PowerShell
$env:PYTHONPATH = "src"
python -m buddhi.cli.app --help
python -m buddhi.mcp.server
```

## Developer checks

- Lint & format: `uv run ruff check src tests && uv run ruff format --check src tests`
- Typecheck: `uv run mypy src`
- Tests: `uv run pytest -m "not live_llm"`

## Architecture map

All package code lives under `src/buddhi/`:

- `src/buddhi/core/` — config, paths, hashing, security helpers, token accounting, and shared models.
- `src/buddhi/codegraph/` — tree-sitter extraction, graph building, storage, search, and analysis.
- `src/buddhi/memory/` — OKF memory concept models and storage.
- `src/buddhi/tokenwise/` — output compression, recall storage, metrics reporting, and rule evolution.
- `src/buddhi/metrics/` — optional DuckDB invocation analytics for CLI + MCP tools.
- `src/buddhi/mcp/` — FastMCP stdio server and 5 tools.
- `src/buddhi/cli/` — Typer CLI commands (`init`, `generate`, `doctor`, `mcp`, `metrics`, `tokenwise`).
- `src/buddhi/assets/bootstrap/` — per-project `.agents/` skills, rule, specialist agents, and hooks.

## Related docs

- [AGENTS.md](AGENTS.md) — architecture invariants and agent commands.
- [CHANGELOG.md](CHANGELOG.md) — release history.
- [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md) — upstream credits and licenses.
- [LICENSE](LICENSE) — MIT license text.
