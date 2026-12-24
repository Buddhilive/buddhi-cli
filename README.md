# BuddhiAI CLI

BuddhiAI CLI (`buddhi-ai`) is a local-first **Unified Capability Subgraph Retrieval & State Gating MCP Server** for coding agents. It supports Google Antigravity's built-in `/plan` and `/grill-me` modes through SQLite FTS5, weighted reciprocal rank fusion (wRRF), DTDR, and tool-attention gating.

For agent-specific constraints and canonical repo rules, see [AGENTS.md](AGENTS.md).

## Run locally without installing globally

You can run the CLI and MCP server directly from this checkout without a global install.

### Option 1: `uv` workspace environment (recommended)

`uv` keeps dependencies in a local `.venv` inside the repo and exposes the entry points without touching your system Python.

```powershell
# Sync dev dependencies into the local .venv
uv sync --extra dev

# Optional: include the Textual TUI extra
uv sync --extra dev --extra tui

# Run the CLI from source
uv run buddhi --help
uv run python -m buddhi.cli.app --help

# Run the MCP stdio server from source
uv run buddhi-mcp
uv run python -m buddhi.mcp.server
```

If `uv run` reports `No pyvenv.cfg file`, remove or recreate the broken `.venv` with `uv sync --extra dev`.

### Option 2: Run from `src/` with `PYTHONPATH`

When an existing Python environment already has the dependencies from [pyproject.toml](pyproject.toml), run the package straight from `src/` with no install step:

```powershell
# PowerShell
$env:PYTHONPATH = "src"
python -m buddhi.cli.app --help
python -m buddhi.mcp.server
```

```bash
# bash / zsh
PYTHONPATH=src python -m buddhi.cli.app --help
PYTHONPATH=src python -m buddhi.mcp.server
```

### Isolate local state during manual tests

Set these environment variables (see `tests/conftest.py` for the same pattern) so manual tests do not modify your real `~/.buddhi/capabilities.db`:

```powershell
$env:BUDDHI_HOME = "$env:TEMP\buddhi-dev-home"
$env:BUDDHI_CAPABILITIES_DB = "$env:TEMP\buddhi-dev-home\capabilities.db"
```

Run `buddhi init` against a disposable temp repository to test `.agents/` bootstrap changes safely. Run `uv run buddhi --help` and `uv run buddhi capabilities --help` for the live command surface.

## Developer checks

Run lint, format, typecheck, and test commands from the repo root (canonical list in [AGENTS.md](AGENTS.md#commands)):

- Lint & format: `uv run ruff check src tests && uv run ruff format --check src tests`
- Typecheck: `uv run mypy src`
- Fast tests: `uv run pytest -m "not benchmark and not live_llm"`
- Benchmarks: `uv run pytest -m benchmark -v`

Tests are grouped by contract under `tests/`:

- `tests/unit/` — isolated module behavior.
- `tests/integration/` — multi-layer flows against temporary stores and repos.
- `tests/contract/` — CLI, MCP, and schema contracts.
- `tests/benchmark/` — quantitative performance and token-reduction checks.
- `tests/fixtures/` — shared sample repositories and inputs.

Markers (`benchmark`, `live_llm`) are declared in [pyproject.toml](pyproject.toml).

## Architecture map

All package code lives under `src/buddhi/` and follows the strict 4-layer DAG defined in [AGENTS.md](AGENTS.md#architecture--constraints):

- `src/buddhi/core/` — config, paths, hashing, security helpers, token accounting, and shared models.
- `src/buddhi/capabilities/` — capability storage, optional LiteRT-LM `/v1/embeddings` client, gating, retrieval, session tracking, catalog seeding, and legacy migration.
- `src/buddhi/codegraph/` — tree-sitter extraction, graph building, storage, search, and analysis.
- `src/buddhi/memory/` — OKF memory concept models and storage.
- `src/buddhi/mcp/` — FastMCP stdio server, tools, and resources.
- `src/buddhi/cli/` — Typer CLI commands and the optional Textual TUI.
- `src/buddhi/assets/` — minimal `.agents/` bootstrap files and the capability catalog manifest.

## Related docs

- [AGENTS.md](AGENTS.md) — architecture invariants, bootstrap rules, and agent commands.
- [CHANGELOG.md](CHANGELOG.md) — release history.
- [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md) — upstream credits and licenses.
- [LICENSE](LICENSE) — MIT license text.
