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

Buddhi AI CLI turns a codebase into what an AI coding agent actually needs:
a **code graph** (files, directories, classes, functions/methods, and their
containment/import/call relationships, via tree-sitter), a **Model Context Protocol (MCP) server**
for graph-guided search, focused reads, project memory, and TokenWise output recall,
a **TokenWise** output compression and self-evolving rule engine, and a scaffolded
**Google Antigravity agent harness** aligned with native `/grill-me` and `/plan` modes
and open standards like [AGENTS.md](https://agents.md/).

The idea: point Buddhi AI CLI at a project, and it gives Antigravity:
- A workspace **MCP Server** (`buddhi-mcp`) exposing 5 tools:
  - `buddhi_graph` — Code graph stats, architecture, BFS traversal, call paths, change blast radius, and indexing.
  - `buddhi_search` — Lexically anchored k-hop graph search with text fallback.
  - `buddhi_read` — Focused file slice or symbol range reads strictly inside the active repository.
  - `buddhi_memory` — Search, read, list, add, and update OKF v0.2 project memory concepts.
  - `tokenwise_recall` — Retrieve omitted lines from command outputs trimmed by TokenWise.
- A **TokenWise Output Compression & Recall Engine** (`buddhi tokenwise`) reducing LLM token consumption on verbose commands via lifecycle hooks (`tokenwise_hook.py`), omitted-line recall storage (`.buddhi/tokenwise.db`), token-saving metrics, and self-evolving rules with optional LiteRT-LM / Gemma synthesis.
- An **OKF v0.2 Project Memory Layer** under `.agents/memory/` for durable conventions, decisions, preferences, and feedback.
- **Native `/grill-me` and `/plan` Alignment** — Buddhi never shadows Antigravity's built-in `/plan` or `/grill-me` commands; instead it ships companion skills (`grill-interview-prompts`, `plan-checklist`, `code-navigation`, `system-design`, `explore-unknowns`).
- **43 Bundled Skills** covering code navigation, debugging, verification, review, testing, refactoring, accessibility (`a11y`), design systems (`design-md`), anti-slop filters (`antislop*`), controlled language (`asd-ste100`), memory, TokenWise, and software factory workflows.
- **10 Specialist Agents** in `.agents/agents/` (`backend-specialist`, `frontend-specialist`, `database-specialist`, `testing-specialist`, `security-specialist`, `deployment-specialist`, `git-specialist`, `reflector`, `curator`, and TokenWise-specialized `terminal-runner`).
- **Optional DuckDB Invocation Analytics & Textual Dashboard** (`buddhi metrics`) tracking CLI and MCP tool usage.

Supported languages: Python, JavaScript, TypeScript/TSX, Go, Rust, C#, Java,
Kotlin, Swift.

> **Breaking changes in v2.0.0**: The legacy Spec-Driven Development (SDD) workflow (`buddhi sdd`) and the capability graph database have been removed. `buddhi init` now restores the per-project `.agents/` skill bootstrap, uses a single minimal always-on rule (`.agents/rules/buddhi.md`), and aligns directly with Antigravity's built-in `/plan` and `/grill-me` commands. See [CHANGELOG.md](CHANGELOG.md) for details.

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

### `buddhi init` — bootstrap `.agents/` and build code graph (recommended)

```sh
buddhi init [--repo <path>] [--force] [--dry-run] [--no-graph] [--minimal] [--exclude] [--exclude-all] [--json]
```

Bootstraps `.agents/` (skills, rule, specialist agents, hooks, MCP config, and seed memory) in the target repository and builds the per-repo code graph unless `--no-graph` is passed.

Writes:

- `.buddhi/graphs/tree-graph.db` — SQLite code graph database (`nodes`/`edges` tables, indexed for recursive traversal and call-graph walks).
- `.agents/mcp_config.json` — Workspace MCP server configuration registering `buddhi` (`buddhi-mcp`) with `--root` anchored to the repository.
- `.agents/` — The Antigravity agent harness (43 skills, `rules/buddhi.md`, 10 specialist agents, hooks, `hooks.json`, and seed `memory/` — see below).

**Non-destructive by default**: rerunning `buddhi init` skips existing files unless you pass `--force`, and never overwrites project memory under `.agents/memory/` even with `--force`. It automatically removes the stale `.agents/rules/buddhi-mcp.md` rule and unmodified legacy SDD skills/templates (preserving modified copies with a warning).

Key options:

- `--dry-run` — Preview all file copies, skips, removals, and warnings as JSON without writing or deleting anything.
- `--force` — Overwrite existing managed files under `.agents/` (still preserves `.agents/memory/`).
- `--minimal` — Install only the minimal TokenWise, Memory, and Code Graph rule, skills, hooks, and `terminal-runner`.
- `--no-graph` — Skip building `.buddhi/graphs/tree-graph.db`.
- `--exclude` — Add `.buddhi/` to `.git/info/exclude`.
- `--exclude-all` — Add both `.buddhi/` and `.agents/` to `.git/info/exclude`.
- `--json` — Emit the full JSON initialization report.

A `.buddhi/.gitignore` (ignoring `graphs/`) and `.agents/.gitignore` (ignoring `memory.local/` and `agent-memory-local/`) are updated automatically.

### `buddhi generate` — build or refresh the code graph

```sh
buddhi generate [path] [--full] [--no-git-history] [--json]
```

Builds or incrementally refreshes `.buddhi/graphs/tree-graph.db` without modifying `.agents/`.

- `--full` — Force a full rebuild instead of an incremental refresh.
- `--no-git-history` — Skip bounded git co-change mining.
- `--json` — Emit a JSON summary.

**Use this whenever the codebase changes** (or call `buddhi_graph(action="index")` from MCP) to keep the SQLite graph fresh.

### `buddhi doctor` — read-only health check

```sh
buddhi doctor [--repo <path>] [--json]
```

Runs read-only diagnostics across three groups and exits with code `1` if any check fails:

- **Per-Project `.agents/` & Code Graph** — Verifies `.agents/rules/buddhi.md`, checks for stale `buddhi-mcp.md`, verifies `.agents/skills/` (failing if reserved native commands like `plan` or `grill-me` are shadowed), checks specialist agents, validates `hooks.json` and `hooks/`, checks `mcp_config.json`, and inspects `.buddhi/graphs/tree-graph.db`.
- **TokenWise & Metrics** — Checks `.buddhi/tokenwise.db` and optional DuckDB metrics availability/backlog.
- **Optional LiteRT-LM / Gemma (TokenWise)** — Checks whether `litert-lm` is on `PATH` and probes the local loopback endpoint (warnings only; optional).

### `buddhi mcp` — Model Context Protocol server

```sh
buddhi mcp [--root <path>] [--db-path <path>]
# or run the dedicated entrypoint directly:
buddhi-mcp [--root <path>] [--db-path <path>]
```

Runs the BuddhiAI v2.0.0 FastMCP server over **StdIO**, exposing 5 tools with zero MCP resources:

- **`buddhi_graph`** — Code graph stats, architecture, BFS traversal, call paths, change blast radius, and indexing.
- **`buddhi_search`** — Lexically anchored k-hop graph search with text fallback.
- **`buddhi_read`** — Focused file slice or symbol range reads strictly inside the active repository.
- **`buddhi_memory`** — Search, read, list, add, and update OKF v0.2 project memory concepts.
- **`tokenwise_recall`** — Retrieve omitted lines from command outputs trimmed by TokenWise.

Passing `--root <path>` anchors database resolution (`<root>/.buddhi/graphs/tree-graph.db`), memory lookups, and file reads to the target repository.

### `buddhi tokenwise` — output compression, recall, and self-evolving rules

```sh
buddhi tokenwise <subcommand> [options]
```

Inspect token savings, recover trimmed output, and manage learned filter rules stored in `.buddhi/tokenwise.db`:

- `buddhi tokenwise report [--days N] [--json] [--cwd <path>]` — Show cumulative and per-command token savings metrics.
- `buddhi tokenwise recall <blob_id> [--query|-q <pattern>] [--cwd <path>]` — Retrieve full original output saved before trimming (optionally filtered by regex or substring).
- `buddhi tokenwise evolve [--min-samples N] [--no-gemma] [--cwd <path>]` — Analyze logged outputs and activate validated learned filter rules (`--no-gemma` uses heuristic learning only).
- `buddhi tokenwise rules list [--sig <signature>] [--json] [--cwd <path>]` — List active and historical learned rules.
- `buddhi tokenwise rules disable <rule_id> [--cwd <path>]` — Disable a learned rule by ID.
- `buddhi tokenwise rules rollback <command_sig> [--cwd <path>]` — Roll back the active rule for a command signature to the previous version.

When a `[tokenwise: id=...]` marker appears in command output, call `tokenwise_recall(id="...", query="...")` (or `buddhi tokenwise recall <id>`) only when you need the omitted lines.

### `buddhi metrics` — DuckDB analytics & Textual dashboard

```sh
buddhi metrics [--days N] [--repo <id|all>] [--json] [--metrics-db <path>]
```

Inspect CLI and MCP tool invocation analytics (code graph, memory, and TokenWise). Launches a tabbed Textual TUI when `[tui]` is installed, or falls back to a Rich summary table.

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
