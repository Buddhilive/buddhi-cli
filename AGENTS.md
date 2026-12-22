# AGENTS.md

- **Project**: `buddhi-cli` — local-only agentic coding platform (`buddhi` CLI, Textual TUI, Angular 22 + `angular.lk` WebUI, Tauri v2 Desktop) powered by LiteRT-LM CLI (`gemma-4-E4B-it`).
- **Python (`>=3.12`, `uv`)**: `uv sync --extra dev` | `uv run pytest` | `uv run ruff check src tests` | `uv run mypy src`
- **WebUI (`pnpm`, `web-ui/`)**: `pnpm --dir web-ui install --frozen-lockfile` | `pnpm --dir web-ui test -- --run` | `pnpm --dir web-ui build`
- **Desktop (`cargo`, `desktop/src-tauri/`)**: `cargo clippy --manifest-path desktop/src-tauri/Cargo.toml --all-targets -- -D warnings` | `cargo test --manifest-path desktop/src-tauri/Cargo.toml`
- **A11Y Gates**: `buddhi scripts contrast --css web-ui/src/styles.css` | `buddhi scripts verify-a11y web-ui --src src`
- **Architecture**: Single loopback daemon (`127.0.0.1:7420`) wrapping isolated `litert-lm serve` (`127.0.0.1:8080`). Canonical `.agents/` discovery. Zero cloud egress, zero `deepcode` commands, zero runtime imports from `temp/deepcode`.
- **Governance**: See `DESIGN.md`, `A11Y-DECISIONS.md`, `REPORT.md`, and `docs/deepcode-audit.md`.
