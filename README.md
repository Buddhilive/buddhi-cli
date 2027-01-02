# Buddhi AI CLI

<p align="center">
  <a href="https://pypi.org/project/buddhi-ai/">
    <img src="https://img.shields.io/pypi/v/buddhi-ai?style=flat-square&logo=pypi" alt="PyPI Version" />
  </a>
  <a href="https://pypi.org/project/buddhi-ai/">
    <img src="https://img.shields.io/pypi/dm/buddhi-ai?style=flat-square" alt="PyPI Downloads" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/github/license/Buddhilive/buddhi-cli?style=flat-square" alt="License" />
  </a>
</p>

Buddhi AI CLI v3.0 turns a codebase into a local-first **SQLite code graph**,
a **5-tool Model Context Protocol (MCP) server**, a **TRM/Hybrid subgraph scorer**
with 3-tier token-budgeted context packing, an interactive **visual explorer & guided tour generator**,
and optional **DuckDB invocation metrics**.

The idea: point Buddhi AI CLI at a project, and it gives Antigravity:
- A workspace **MCP Server** (`buddhi-mcp`) exposing 5 focused v3.0 tools:
  - `buddhi_get_context` — 3-tier token-budgeted context slice using `SubgraphScorer` (`auto|hybrid|diffusion|trm`).
  - `buddhi_impact_analysis` — Callers, affected tests, and blast radius for a symbol.
  - `buddhi_symbol_skeleton` — Signatures/outline for a file without reading the full body.
  - `buddhi_trace_path` — Shortest dependency path between two symbols.
  - `buddhi_graph_overview` — Summary of Leiden communities, god nodes, and entry points.
- A **Pluggable Subgraph Scorer & 3-Tier Context Packer** (`buddhi query`) combining Personalized PageRank (`DiffusionScorer`) and the bundled `buddhi-trm.onnx` Tiny Recursive Model (`TRMScorer`) via `HybridScorer` (`0.6 * diffusion + 0.4 * trm`, min-max normalized), with probability cutoff packing (`min_prob = max(0.05, top_score * 0.10)`, `min_nodes = 3` floor).
- **Interactive Visual Explorer & Execution Tours** (`buddhi view`, `buddhi tour`) generating `.buddhi/graph.html`, `.buddhi/GRAPH_REPORT.md`, `.buddhi/TOURS.md`, and `.buddhi/tours.json`.
- **Optional DuckDB Invocation Analytics & Textual Dashboard** (`buddhi metrics`) tracking CLI and MCP tool usage.

Supported languages: Python, JavaScript, TypeScript/TSX, Go, Rust, C#, Java,
Kotlin, Swift.

## Benchmarks (v3.0)

### Cross-Repo `buddhi-trm` Validation

| Scorer | Cross-Repo Score |
| :--- | ---: |
| `buddhi-trm` (ONNX Tiny Recursive Model) | **0.7164** |
| Baseline PPR (`DiffusionScorer`) | 0.5570 |

### Retrieval & Token-Reduction Benchmark (`evals/dataset.json`, 25 tasks)

| Budget | Metric | Baseline (grep + full read) | `buddhi-cli` (`DiffusionScorer`) | `buddhi-cli` (`TRMScorer / buddhi-trm.onnx`) | `buddhi-cli` (`HybridScorer`) |
| ---: | :--- | ---: | ---: | ---: | ---: |
| 2000 | File Recall@5 | 0.827 | 0.807 | 0.900 | **0.920** |
| 2000 | Symbol Recall@10 | 1.000 | 0.837 | 0.913 | **0.953** |
| 2000 | Mean Tokens Used | 6447 | 939 | 1613 | 1605 |
| 2000 | Token Reduction % | 0.0% | **85.4%** | **75.0%** | **75.1%** |
| 2000 | p50 Latency (ms) | 81.1 | 30.8 | 91.9 | 68.4 |
| 2000 | p95 Latency (ms) | 260.8 | 66.8 | 133.7 | 113.7 |
| 4000 | File Recall@5 | 0.827 | 0.807 | 0.900 | **0.920** |
| 4000 | Symbol Recall@10 | 1.000 | 0.837 | 0.940 | **0.953** |
| 4000 | Mean Tokens Used | 6447 | 1400 | 2897 | 2701 |
| 4000 | Token Reduction % | 0.0% | **78.3%** | **55.1%** | **58.1%** |
| 4000 | p50 Latency (ms) | 81.1 | 25.6 | 108.6 | 83.4 |
| 4000 | p95 Latency (ms) | 260.8 | 48.0 | 160.8 | 159.7 |
| 8000 | File Recall@5 | 0.827 | 0.807 | 0.900 | **0.920** |
| 8000 | Symbol Recall@10 | 1.000 | 0.837 | 0.927 | **0.953** |
| 8000 | Mean Tokens Used | 6447 | 1423 | 4770 | 4525 |
| 8000 | Token Reduction % | 0.0% | **77.9%** | **26.0%** | **29.8%** |
| 8000 | p50 Latency (ms) | 81.1 | 32.8 | 92.4 | 78.5 |
| 8000 | p95 Latency (ms) | 260.8 | 48.5 | 127.2 | 119.5 |

See [BENCHMARK.md](BENCHMARK.md) for the full report and reproducibility command.

## Installation

Requires Python 3.10+.

```sh
pip install buddhi-ai
```

Optional extras:

```sh
# DuckDB invocation analytics (`buddhi metrics`)
pip install "buddhi-ai[metrics]"

# Textual TUI dashboard for `buddhi metrics`
pip install "buddhi-ai[metrics,tui]"
```

Or, if you prefer an isolated tool install:

```sh
pipx install buddhi-ai
# or
uv tool install buddhi-ai
```

This installs both the `buddhi` CLI command and the `buddhi-mcp` StdIO server entrypoint.

## Usage

### v3.0 CLI Commands

| Command | Purpose |
| :--- | :--- |
| `buddhi init` | Bootstrap `.agents/` (a11y skill, minimal rule, hooks, MCP config), install `post-commit` sync hook, and build the code graph. |
| `buddhi sync` | Incrementally sync `.buddhi/graphs/tree-graph.db` (`--full`, `--quiet`, `--json`). |
| `buddhi query <query>` | Return a 3-tier token-budgeted context slice (`--scorer [auto|hybrid|diffusion|trm]`, `--max-tokens`, `--steps`, `--json`). |
| `buddhi view` | Generate self-contained `.buddhi/graph.html` explorer and `.buddhi/GRAPH_REPORT.md` (`--no-open`, `--max-nodes`, `--json`). |
| `buddhi tour` | Generate guided execution tours at `.buddhi/TOURS.md` and `.buddhi/tours.json` (`--max-tours`, `--max-steps`, `--json`). |
| `buddhi metrics` | Launch DuckDB invocation analytics dashboard / Rich summary (`status`, `prune`, `export`). |
| `buddhi doctor` | Run read-only v3.0 health checks across code graph, `.agents/`, hooks, MCP config, and optional metrics (`--repo`, `--json`). |
| `buddhi mcp` | Run the 5-tool FastMCP StdIO server (`--root`, `--db-path`; also available as `buddhi-mcp`). |

### `buddhi init` — bootstrap `.agents/` and build code graph (recommended)

```sh
buddhi init [--repo <path>] [--force] [--dry-run] [--no-graph] [--exclude] [--exclude-all] [--json]
```

Bootstraps `.agents/` (the `a11y` skill, minimal `rules/buddhi.md`, hooks, and `mcp_config.json`) in the target repository, builds `.buddhi/graphs/tree-graph.db` unless `--no-graph` is passed, and registers the incremental `post-commit` sync hook.

### `buddhi sync` — incrementally refresh the code graph

```sh
buddhi sync [--repo <path>] [--full] [--quiet|-q] [--json]
```

Builds or incrementally refreshes `.buddhi/graphs/tree-graph.db` without modifying `.agents/`.

### `buddhi query` — scored, token-budgeted context retrieval

```sh
buddhi query "<query>" [--repo <path>] [--max-tokens 4000] [--steps 6] [--scorer auto|hybrid|diffusion|trm] [--json]
```

Runs lexical anchor expansion -> `SubgraphScorer` -> 3-tier `BudgetedSlicePacker` (with probability cutoff `max(0.05, top_score * 0.10)` and `min_nodes = 3` safety floor).

- `auto` (default): uses `HybridScorer` (falls back cleanly to `DiffusionScorer` when `buddhi-trm.onnx` / `onnxruntime` is unavailable).
- `hybrid`: min-max normalized blend (`0.6 * diffusion + 0.4 * trm`).
- `diffusion`: deterministic Personalized PageRank with Leiden community boost.
- `trm`: ONNX Runtime `TRMScorer` (`buddhi-trm.onnx`).

### `buddhi view` — interactive graph explorer

```sh
buddhi view [--repo <path>] [--no-open] [--max-nodes 350] [--json]
```

Generates `.buddhi/graph.html` and `.buddhi/GRAPH_REPORT.md`.

### `buddhi tour` — guided execution tours

```sh
buddhi tour [--repo <path>] [--max-tours 12] [--max-steps 8] [--json]
```

Generates `.buddhi/TOURS.md` and `.buddhi/tours.json`.

### `buddhi doctor` — read-only health check

```sh
buddhi doctor [--repo <path>] [--json]
```

Runs read-only v3.0 diagnostics across `.buddhi/graphs/tree-graph.db`, `.agents/`, hooks, `mcp_config.json`, `post-commit` sync hook, and optional DuckDB metrics. Exits with code `1` if any check fails.

### `buddhi mcp` — Model Context Protocol server

```sh
buddhi mcp [--root <path>] [--db-path <path>]
# or run the dedicated entrypoint directly:
buddhi-mcp [--root <path>] [--db-path <path>]
```

Runs the BuddhiAI v3.0.0 FastMCP server over **StdIO**, exposing 5 tools with zero MCP resources:

- **`buddhi_get_context`** — 3-tier token-budgeted context slice using `SubgraphScorer` (`auto|hybrid|diffusion|trm`).
- **`buddhi_impact_analysis`** — Callers, affected tests, and blast radius for a symbol.
- **`buddhi_symbol_skeleton`** — Signatures/outline for a file without reading the full body.
- **`buddhi_trace_path`** — Shortest dependency path between two symbols.
- **`buddhi_graph_overview`** — Summary of Leiden communities, god nodes, and entry points.

### `buddhi metrics` — DuckDB analytics & Textual dashboard

```sh
buddhi metrics [--days N] [--repo <id|all>] [--json] [--metrics-db <path>]
```

Inspect CLI and MCP tool invocation analytics. Launches a tabbed Textual TUI when `[tui]` is installed, or falls back to a Rich summary table.

Subcommands:

- `buddhi metrics status [--metrics-db <path>] [--json]` — Show DuckDB metrics path, row counts, and pending spool backlog.
- `buddhi metrics prune --days N [--metrics-db <path>]` — Delete metric events older than `N` days.
- `buddhi metrics export [--format json|csv] [--days N] [--repo <id|all>] [--limit N] [--output|-o <file>] [--metrics-db <path>]` — Export metric events as JSON or CSV.

## The Antigravity agent harness

`buddhi init` scaffolds `.agents/` with:

- **`skills/`** — 43 Antigravity Agent Skills with standard YAML frontmatter (`name`, `description`), organized around native `/grill-me` and `/plan`:
  - *Native `/grill-me` & `/plan` alignment*: `grill-interview-prompts`, `plan-checklist`, `explore-unknowns`, `system-design`.
  - *Core harness*: `code-navigation`, `okf-context`, `tokenwise`, `memory`, `remember`, `ask`, `debug`, `verify`, `review`, `code-review`, `status`, `learn`, `agents-md`.
  - *Quality, design & accessibility*: `a11y`, `design-md`, `asd-ste100`, `antislop`, `antislop-ui`, `antislop-copywriting`, `antislop-human`, `antislop-layoutmobile`, `antislop-code`.
  - *Refactoring, testing & review*: `refactor-clean`, `write-tests`, `audit-tests`, `audit-performance`, `audit-choices`, `audit-agents`, `ratchet-files`, `auto-research`, `marketing-pages`, `eli5`, `retro`.
  - *Visual review & authoring*: `design-with-images`, `compare-screenshots`, `screenshot-critique`, `preview-shots`, `write-skills`, `eval-skills`.
- **`rules/buddhi.md`** — Single minimal always-on rule directing agents to query MCP code graph tools before broad reads, recall OKF memory, use `tokenwise_recall` for trimmed outputs, delegate verbose commands to `terminal-runner`, and align with native `/grill-me` and `/plan`.
- **`agents/`** — 10 specialist subagents: `backend-specialist`, `frontend-specialist`, `database-specialist`, `testing-specialist`, `security-specialist`, `deployment-specialist`, `git-specialist`, `reflector`, `curator`, and `terminal-runner` (specialized for TokenWise compression and recall).
- **`hooks.json` & `hooks/`** — Lifecycle hooks wired via Antigravity's named-hook format:
  - `guard_destructive.py` (`PreToolUse`) — Mechanically blocks destructive commands (force-push, `reset --hard`, `DROP`/`TRUNCATE`, etc.) unless confirmed.
  - `graph_context.py` (`SessionStart`, `PreToolUse`) — Checks code graph staleness and injects lightweight symbol/community context.
  - `tokenwise_hook.py` (`PreToolUse`, `PostToolUse`, `Stop`) — Trims verbose command outputs, records recall blobs, and tracks token savings.
  - `autoharness_hook.py` — Lifecycle support for self-learned skills and subagent write guards.
- **`mcp_config.json`** — Auto-connects Antigravity to the workspace's `buddhi-mcp` server.
- **`memory/`** — Seed OKF v0.2 project memory index (never overwritten by `buddhi init`, even with `--force`).

## Notes on accuracy

Import and call resolution is best-effort, not a full semantic analysis:
same-project relative imports and same-file/`self.`/`this.` calls are
resolved to real nodes; external packages and ambiguous cross-file calls
are tracked with confidence tiers (`EXTRACTED`, `INFERRED`, `AMBIGUOUS`)
so the graph stays informative without fabricating false certainty.

---

## Contributing

The sections below are for working on Buddhi AI CLI itself, not for using it.

### Setup

```sh
uv sync --extra dev

# Optional: DuckDB invocation metrics and Textual dashboard
uv sync --extra dev --extra metrics --extra tui
```

Once dependencies are installed, run the CLI from source with `uv run`,
e.g. `uv run buddhi init`, instead of the plain `buddhi` command shown
above.

### Development

```sh
uv run ruff check src tests && uv run ruff format --check src tests
uv run mypy src
uv run pytest -m "not live_llm"
```

### Publishing

Releases to PyPI are handled by the [`publish.yml`](.github/workflows/publish.yml)
GitHub Actions workflow. It builds the package with `uv build` and publishes it
using [PyPI trusted publishing](https://docs.pypi.org/trusted-publishers/) (OIDC),
so no API token is stored in the repository.

The workflow triggers on any pushed tag matching `v*` (e.g. `v2.0.0`). To cut a
release:

1. Bump `version` in [`pyproject.toml`](pyproject.toml).
2. Commit the change and tag it to match, e.g.:
   ```sh
   git commit -am "Bump version to 2.0.0"
   git tag v2.0.0
   git push origin main v2.0.0
   ```
3. The tag push triggers the workflow, which builds and publishes the package
   to PyPI automatically.

This requires a trusted publisher to be configured once on PyPI for the
`buddhi-ai` project, pointing at this repository, the `publish.yml` workflow
file, and the `pypi` environment.

---

## Acknowledgments

The `anti-slop` filter suite and contrast-checking scripts are adapted from [anti-slop](https://github.com/miqdadbadjuber/anti-slop) by Miqdad Badjuber (MIT License).

This project adapts the ASD-STE100 controlled-language skill and linter from [asd-ste100-skill](https://github.com/danyuchn/asd-ste100-skill) (MIT License).

The software factory agent skills, visual diffing, and critique verification scripts are adapted from [dzhng/skills](https://github.com/dzhng/skills) by David Zhang (MIT License), with sub-attributions to Matt Pocock, Thariq, wheresryan22, and helloianneo.

The knowledge-graph topological analysis and blast-radius concepts are inspired by [Graphify](https://github.com/Graphify-Labs/graphify) by Safi Shamsi (Apache-2.0 / MIT), and project memory is structured with the [Google Open Knowledge Format (OKF)](https://github.com/GoogleCloudPlatform/open-knowledge-format) (Apache-2.0).

See [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md) for full licensing details and credits.
