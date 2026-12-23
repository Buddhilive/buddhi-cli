# Buddhi

Buddhi is a local-only agentic coding platform powered by LiteRT-LM CLI (`gemma-4-E4B-it`). It runs all inference, capability retrieval, and tooling on your machine with zero cloud egress.

## Architecture

- A single loopback JSON-RPC 2.0 daemon (`127.0.0.1:7420`) wraps an isolated `litert-lm serve` process (`127.0.0.1:8080`).
- Local surfaces (CLI, Textual TUI, Angular 22 WebUI, and Tauri v2 Desktop) share this daemon and its SQLite WAL database.
- Canonical `.agents/` discovery loads skills, rules, workflows, agent presets, hooks, and local stdio MCP server definitions.
- An optional Unified Capability Graph MCP server exposes a constant 4-tool surface (`capability_retrieve`, `capability_hydrate`, `capability_invoke`, `capability_state`) instead of injecting every schema on each turn.

## Prerequisites

- **Python** `>=3.12` and [`uv`](https://docs.astral.sh/uv/)
- **LiteRT-LM CLI** (`litert-lm`) with local Gemma weights for live agent turns
- **Node.js + `pnpm`** *(optional)* — only for building or serving the Angular WebUI under `web-ui/`
- **Rust + `cargo`** *(optional)* — only for the Tauri v2 Desktop app under `desktop/`

## Setup

1. Install Python dependencies (including dev tools):

   ```bash
   uv sync --extra dev
   ```

2. Initialize configuration under `~/.buddhi` and verify your environment:

   ```bash
   uv run buddhi init
   uv run buddhi doctor
   ```

   `buddhi doctor` verifies the local `litert-lm` binary, daemon health, default model, and `.agents/` discovery.

## Run Locally

### Interactive TUI & Headless CLI

```bash
uv run buddhi             # Launch the Textual TUI (alias: `buddhi tui` / `buddhi chat`)
uv run buddhi exec "Explain this repository"
```

### Daemon & WebUI

Start the loopback daemon in one terminal:

```bash
uv run buddhi serve
```

In a second terminal, open the WebUI via a single-use loopback ticket:

```bash
uv run buddhi web
```

To build or test the Angular frontend directly, use the `web-ui/` commands in [AGENTS.md](AGENTS.md).

### Desktop App (Tauri v2)

Build the desktop binary from source and start it:

```bash
pnpm --dir desktop tauri build
uv run buddhi desktop
```

### MCP Server & Capability Graph

If your workspace defines `.agents/mcp_config.json`, approve its SHA-256 digest before spawning downstream local stdio MCP servers:

```bash
uv run buddhi mcp trust
```

Start the Unified Capability Graph MCP server over stdio (default) or loopback HTTP/SSE:

```bash
uv run buddhi mcp serve --mode capability --transport stdio
uv run buddhi mcp serve --mode capability --transport http --host 127.0.0.1 --port 7421
```

Use `--mode legacy` (or the `buddhi-mcp` entrypoint) for backward-compatible direct MCP tools.

To inspect or manage indexed capabilities, run `buddhi capability --help`. Its implementation lives in [src/buddhi/cli/capability_cmds.py](src/buddhi/cli/capability_cmds.py).

## Verify

Canonical test, lint, typecheck, and accessibility commands live in [AGENTS.md](AGENTS.md).

## Documentation

- [AGENTS.md](AGENTS.md) — repository commands, architecture invariants, and governance index
- [DESIGN.md](DESIGN.md) — design system contract and tokens
- [A11Y-DECISIONS.md](A11Y-DECISIONS.md) — accessibility compliance decisions
- [.buddhi/specs/002-unified-capability-subgraph/plan.md](.buddhi/specs/002-unified-capability-subgraph/plan.md) — Unified Capability Subgraph architecture and verification plan
