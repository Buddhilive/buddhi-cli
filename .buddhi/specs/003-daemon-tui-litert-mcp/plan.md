# Implementation Plan: LiteRT model resolution, daemon auto-start, DeepCode-parity TUI, project-scoped stdio MCP

Source: `/debug` root-cause report (this conversation). No `spec.md` exists and `buddhi sdd` is not a CLI command, so requirements are the four user items below.

## Summary
1. **Model resolution**: map configured model to real `litert-lm list` IDs (`gemma4-e4b`), wrap `litert-lm` model management, stop passing a foreign-schema `--config`, log server output.
2. **Daemon auto-start**: shared `ensure_daemon()` used by TUI, `web`, `desktop` (and Tauri setup).
3. **TUI rebuild**: single clean layout plus DeepCode behavioural parity (slash palette, pickers, streaming markdown, tool cards, approvals, interrupt, goals). Ideas only; no imports from `temp/deepcode`.
4. **Antigravity**: `buddhi mcp serve --workspace` becomes a stdio proxy to the shared daemon with workspace isolation; `buddhi mcp install --antigravity` registers it.

## Technical Context
- Python >=3.12, Textual, FastAPI/uvicorn daemon `127.0.0.1:7420`, LiteRT `litert-lm serve` `:8080`, Tauri v2 desktop.
- Root causes: `litert_manager.py` (`write_config`, `list_models`, DEVNULL output), `agent_runner.py:170`, `headless.py:159` (`removesuffix(".litertlm")`), `cli/app.py:62-65,149-183` (no daemon bootstrap), `tui/rpc_bridge.py:44-66` (silent connect failure), `tui/styles/app.tcss` + `tui/app.py` compose (Header + docked StatusBar collide, single-line `Input`).
- Reference for parity (read-only): `temp/deepcode/cli/tui/*` (commands, picker, renderer, markdown_stream, approval_view, goal_controller, domain_events, thread_client, animation).

## AGENTS.md Compliance Check
| Constraint | Status |
|---|---|
| Single loopback daemon, isolated LiteRT | Kept; MCP proxy reuses it |
| Zero cloud egress | Kept; `litert-lm import` from HF is user-initiated, prints command by default |
| No `deepcode` commands / runtime imports from `temp/deepcode` | Kept; reimplement |
| A11Y gates (contrast, verify-a11y) | Required for new TUI theme/WebUI untouched |
| `uv run pytest`, `ruff`, `mypy`; cargo clippy/test for Tauri change | Gate in Verification |

## Design decisions
- **Model alias matching** (vs. renaming installed models): normalise (`lower`, drop `-`, `_`, `.litertlm`, trailing `it`) and match against `litert-lm list`; store resolved `default_model_id`. Non-destructive to the user's LiteRT store. Fallback: if exactly one installed model matches the family, use it; else error listing choices.
- **Config isolation**: do not write Buddhi JSON into `--config`. Pass only `--host/--port`; use LiteRT default config unless `describe`-verified schema. Keeps Buddhi settings in `~/.buddhi/config.toml`.
- **Daemon bootstrap**: file-lock + detached spawn + health poll; idle shutdown via client refcount (`/health` reports `clients`). Preferred over OS service install, which stays opt-in (`buddhi service`).
- **MCP proxy** (vs. standalone container per MCP instance): one model/daemon, per-workspace session via `sha1(abs workspace)`; avoids loading multiple model copies.
- Lenses: *fewest-slices* = slices 1-2; *risk-first* = model resolution and LiteRT config schema (unverified); *seam-quality* = `service/lifecycle.py` is the only spawner, TUI/MCP/web only call it.

## Slices (order)
| # | Slice | Priority |
|---|---|---|
| S1 | LiteRT model discovery and CLI wrapper | P1 |
| S2 | `ensure_daemon` + client wiring | P1 |
| S3 | TUI layout rebuild | P1 |
| S4 | TUI DeepCode parity | P2 |
| S5 | MCP stdio proxy + Antigravity installer | P2 |

### S1 details
- `runtime/litert_models.py`: `list_installed()`, `resolve(name)`, `import_model()`, `describe/delete/rename`.
- `LiteRTManager`: use resolver in `list_models`, `start`; capture output to `~/.buddhi/logs/litert.log`, include tail in `LiteRTStartupError`; remove invalid `write_config` payload.
- `config.py`: add `default_model_id`; `buddhi model list|import|use|describe|delete|rename`; `doctor` reports resolution.
- Replace `removesuffix` uses with `config.resolved_model_id`.

### S2 details
- `service/lifecycle.py`: `ensure_daemon(cfg, timeout)` returns base URL + token; Windows `DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP`.
- Call from `_launch_tui`, `web_cmd`, `desktop_cmd`; Tauri `setup` spawns `buddhi serve` when `/health` fails.
- `TuiRpcBridge.connect` returns reason; status bar shows connecting/ready/error.

### S3/S4 details (frontend)
- Layout: top line (model, backend, daemon state) / transcript / multi-line `TextArea` composer (Enter send, Shift+Enter newline) / key-hint footer. Remove stock `Header`/`Footer`.
- Split `tui/app.py` into `controller.py`, `events.py`, `commands.py`; new `widgets/palette.py`, `picker.py`, `markdown_stream.py`, collapsible `tool_card.py`, inline `approval_view`, waiting animation, Esc interrupt, goal controller.
- Accessibility: keyboard-only operation of every action, visible focus, contrast checked with `buddhi scripts contrast`, no colour-only status (icon + text); record in `A11Y-DECISIONS.md`.

### S5 details
- `mcp_server/proxy.py`: stdio MCP <-> daemon JSON-RPC; `--workspace`; calls `ensure_daemon`.
- `buddhi mcp install --antigravity [--workspace]`: idempotent write to `.agents/mcp_config.json` (project) with absolute workspace arg.

## Security & Isolation
- Loopback only; token read from `~/.buddhi` state with owner-only perms; proxy never prints token.
- Workspace-scoped sessions; path hashed, no cross-workspace memory reads.
- Spawn args fixed (no shell); lifecycle lock prevents double daemons.

## Project Structure
```
src/buddhi/runtime/litert_models.py      (new)
src/buddhi/runtime/litert_manager.py     (edit)
src/buddhi/service/lifecycle.py          (new)
src/buddhi/cli/app.py                    (edit: tui/web/desktop/model/mcp)
src/buddhi/mcp_server/proxy.py           (new)
src/buddhi/tui/{controller,events,commands}.py, widgets/{palette,picker,markdown_stream,approval_view}.py (new)
src/buddhi/tui/styles/app.tcss, screens/main_screen.py, widgets/* (rewrite)
desktop/src-tauri/src/*.rs               (edit: daemon bootstrap)
tests/test_litert_models.py, test_lifecycle.py, test_mcp_proxy.py, test_tui_layout.py (new); existing test_tui_* updated
A11Y-DECISIONS.md, DESIGN.md (TUI tokens), README.md
```

## Verification Plan
```
uv run pytest tests -q
uv run ruff check src tests ; uv run mypy src
cargo clippy --manifest-path desktop/src-tauri/Cargo.toml --all-targets -- -D warnings
buddhi scripts contrast --css web-ui/src/styles.css ; buddhi scripts verify-a11y web-ui --src src
```
Plus manual: `buddhi doctor` resolves `gemma4-e4b`; TUI from cold start launches daemon; Textual snapshots at 80x24 and 120x40; two workspaces get distinct MCP sessions.

## Complexity Tracking
| Item | Why needed | Simpler option rejected |
|---|---|---|
| Idle-shutdown refcount | Auto-started daemons would leak | Always-on daemon: surprises users |
| MCP proxy to daemon | One model instance, shared state | Per-project container: N model copies |
| TUI module split | `app.py` 14 KB mixes concerns | Patching in place keeps the mess |

## Open risks (resolved)
- **LiteRT `config.json` schema**: Verified from `litert_lm_cli/config.py`. Top-level keys are `default` and `models` (per-model dict). Valid `ModelConfig` keys include `backend`, `speculative_decoding` (`"on"|"off"|"adaptive"`), `cpu_thread_count`, `max_num_tokens`, etc. Buddhi's flat keys (`default_model_repo`, `default_model_file`, `enable_speculative_decoding`, `host`, `port`) are invalid. `LiteRTManager.write_config()` must emit `{"default": {...}, "models": {...}}`.
- **Antigravity project MCP config**: `.agents/mcp_config.json` exists in this repo with `{"mcpServers": {"buddhi": {"command": ..., "args": [...], "env": {}}}}`. `buddhi mcp install --antigravity` updates this file idempotently.
