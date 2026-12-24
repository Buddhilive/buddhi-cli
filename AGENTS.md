# AGENTS.md — BuddhiAI CLI v2.0.0

Lean local-first **Unified Capability Subgraph Retrieval & State Gating MCP Server** with SDD scaffolding, SQLite FTS5 + wRRF + DTDR + Tool Attention gating, optional LiteRT-LM `/v1/embeddings`, and lean code-graph/memory tools.

## Commands
- Install/sync: `uv sync --extra dev`
- Lint & format: `uv run ruff check src tests && uv run ruff format --check src tests`
- Typecheck: `uv run mypy src`
- Fast tests: `uv run pytest -m "not benchmark and not live_llm"`
- Benchmarks (`SC-001`–`SC-005`): `uv run pytest -m benchmark -v`

## Architecture & Constraints
- Strict 4-layer DAG under `src/buddhi/`: `core` -> `{capabilities/store, capabilities/embeddings, codegraph, memory, sdd}` -> `capabilities/{gating,retrieval,session,catalog,migrate}` -> `{mcp, cli}`.
- Global capability DB at `~/.buddhi/capabilities.db` (`WAL`, `FTS5`, `STRICT`, `trusted_schema=OFF`). Per-repo code graph at `<repo>/.buddhi/graphs/tree-graph.db`.
- Minimal `.agents/` bootstrap keeps only 8 SDD slash-command skills, lean hooks, `mcp_config.json`, `memory/`, SDD `templates/`, and `.agents/rules/buddhi-mcp.md`.
- Zero Pelican, RTK, FastAPI, Textual, WebSockets, or a11y/contrast dependencies.
