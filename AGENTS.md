# AGENTS.md — BuddhiAI CLI v2.0.0

Local-first **Skills, Code Graph, OKF Memory, and TokenWise Harness** supporting Google Antigravity's built-in `/plan` and `/grill-me` modes.

## Commands
- Install/sync: `uv sync --extra dev`
- Lint & format: `uv run ruff check src tests && uv run ruff format --check src tests`
- Typecheck: `uv run mypy src`
- Tests: `uv run pytest -m "not live_llm"`
- Init/bootstrap repo: `buddhi init` (`--dry-run`, `--force`, `--no-graph`)
- Health check: `buddhi doctor`

## Architecture & Constraints
- Per-project `.agents/` bootstrap installs skills (aligned with `/plan` and `/grill-me`), one minimal rule (`.agents/rules/buddhi.md`), 10 specialist agents (including TokenWise-specialized `terminal-runner`), hooks (`tokenwise_hook.py`, `graph_context.py`, `guard_destructive.py`, `autoharness_hook.py`), `mcp_config.json`, and `memory/`.
- MCP server (`buddhi-mcp`) exposes 5 tools: `buddhi_graph`, `buddhi_search`, `buddhi_read`, `buddhi_memory`, `tokenwise_recall`. No MCP resources and no capability graph DB.
- Per-repo code graph lives at `<repo>/.buddhi/graphs/tree-graph.db`; TokenWise store lives at `<repo>/.buddhi/tokenwise.db`.
- Optional DuckDB invocation metrics (`[metrics]`) and Textual metrics dashboard (`[tui]`) track CLI + MCP tool usage.
- Never ship skills named `plan` or `grill-me`; native Antigravity commands own those names.
