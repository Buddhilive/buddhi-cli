# Implementation Plan: Phase 3 — LiteRT-LM Daemon & `buddhi-mcp` Server

**Branch**: `018-phase-3-litert` | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `.buddhi/specs/018-phase-3-litert/spec.md`

---

## Summary

Implement Phase 3 of `.buddhi/migration-guide.md` on top of Phase 1 (`docs/deepcode-audit.md`) and Phase 2 (`src/buddhi/core/`):
1. **Local Gemma 4 E4B Adapter (`src/buddhi/daemon/litert_adapter.py`)**: Subprocess adapter for the local LiteRT-LM CLI (`BUDDHI_LITERT_BIN`, `BUDDHI_MODEL_PATH`) with `8000`-token window enforcement, async stdout streaming, and a deterministic `MockLiteRTAdapter` for CI/unit tests.
2. **`/goal` Verification Loop (`src/buddhi/daemon/goal_loop.py`)**: 4-phase (`context`, `reason`, `tool`, `verify`) retry loop with strict `target_files` path confinement, atomic file writes, RTK-compressed `verify_cmd` execution with timeout protection, `verification` memory note creation, and capped escalation digest.
3. **Shared Local JSON-RPC 2.0 Daemon (`src/buddhi/daemon/{protocol,session_manager,server}.py`)**: FastAPI + Uvicorn HTTP/WebSocket server strictly bound to `127.0.0.1:7420`, exposing the 9 Phase 3 RPC methods, `task.stream` / `server.warning` WS broadcasts, and WS framing/backpressure limits (`1001`, `1003`, `1013`).
4. **CLI & `buddhi-mcp` v2 Integration**: Register `buddhi daemon start|status|stop` and `buddhi exec --json/--json-result` in `src/buddhi/cli.py`, and add 4 v2 MCP tools (`buddhi_attention_route`, `buddhi_load_schema`, `buddhi_memory_recall`, `buddhi_delegate_task` with daemon-first + in-process fallback) while preserving all 7 v1 tools unchanged.

---

## Technical Context

- **Language/Version**: Python >= 3.10 (repo baseline: 3.10–3.13, `uv`)
- **Primary Dependencies**:
  - Core (existing `[core]` extra): `sqlite-vec`, `pydantic>=2.0`
  - Daemon (existing `[daemon]` extra): `fastapi`, `uvicorn`, `websockets`, `httpx`, `pydantic>=2.0`
  - MCP (existing `[mcp]` extra): `mcp[cli]>=1.2.0,<2.0.0`
  - CLI (base): `typer`, `rich`
  - **Zero new external dependencies added to `pyproject.toml`.**
- **Storage**:
  - `.buddhi/core.db` (existing Phase 2 SQLite WAL + `sqlite-vec` schema: `task_runs`, `session_state`, `recall_messages`, `graph_nodes`, `graph_edges`, `node_embeddings`, `memory_notes` — no schema migrations required).
  - `.buddhi/daemon.json` (atomic runtime descriptor: `pid`, `host`, `port`, `workspace`, `instance_id`, `started_at`).
  - `.buddhi/rtk/raw/*.log` (raw failure logs from `run_command_filtered`).
- **Testing**: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/ tests/`.
- **Target Platform**: Cross-platform local workstation (Windows primary dev + POSIX/Linux CI).
- **Project Type**: Local CLI + JSON-RPC/WebSocket daemon + StdIO MCP server.
- **Constraints**:
  - Strict `8000`-token active context budget (`70%` / `5600` warning; `95%` / `7600` eviction/summarization).
  - Loopback-only (`127.0.0.1`), zero external network calls, zero telemetry, zero imports/references to `temp/deepcode`.
  - Lazy optional-extra imports so `buddhi --help` and all 7 v1 MCP tools continue working without `[daemon]` or `[core]` installed.
  - Explicit `CoreDatabase.close()` on shutdown and per-call MCP exit to release Windows WAL file locks.

---

## Architecture & Trade-Off Evaluation (`system-design`)

### Decision 1: Sync-vs-Async SQLite Access in Daemon
- **Alternatives**:
  1. **Single `CoreDatabase` guarded by `threading.RLock` + `asyncio.to_thread` (Selected)** — Zero new dependencies; reuses Phase 2 `CoreDatabase` WAL, `sqlite-vec` loading, and nested `SAVEPOINT` transactions; serializes concurrent thread calls cleanly.
  2. `aiosqlite` — Adds a new dependency and duplicates `sqlite-vec` extension loader logic.
  3. Connection-per-request — High overhead reloading `sqlite-vec` extension per RPC call and higher Windows WAL lock churn.
- **Change required**: Add `self._lock = threading.RLock()` and a `lock` context property to `CoreDatabase` (`src/buddhi/core/db.py`), acquired in `transaction()`, `close()`, and daemon-offloaded read helpers.

### Decision 2: `verify_cmd` Timeout & Shell-Fallback Guard
- **Alternatives**:
  1. **Extend `run_command_filtered` with optional `timeout: float | None = None` and `allow_shell_fallback: bool = True` (Selected)** — Preserves 100% backward compatibility with existing RTK callers while allowing `GoalRunner` to pass `timeout=120.0` (exit code `124` on timeout) and `allow_shell_fallback=False` (resolving `.exe`/`.cmd` via `shutil.which` without `shell=True`).
  2. Separate subprocess runner inside `goal_loop.py` — Duplicates RTK filtering and raw log capture.

### Decision 3: `buddhi_delegate_task` Daemon-First + In-Process Fallback
- **Alternatives**:
  1. **HTTP JSON-RPC to `127.0.0.1:<port>` (with `trust_env=False` / proxy bypass), falling back to in-process `GoalRunner` on connection failure (Selected)** — Matches confirmed spec; works both when the shared daemon is running and standalone from Antigravity MCP without extra setup.
  2. Require running daemon — Breaks zero-config MCP usage.

### Three-Lens Review
- **Fewest-slices**: Slice 1 (`CoreDatabase` lock + `redact_secrets` + `run_command_filtered` timeout) -> Slice 2 (`litert_adapter.py` + `goal_loop.py`) -> Slice 3 (`protocol.py` + `session_manager.py` + `server.py` + `commands/daemon.py`) -> Slice 4 (`mcp/tools/{attention,recall,delegate}.py` + `mcp/server.py`) -> Slice 5 (`commands/exec_cmd.py`).
- **Risk-first**: De-risk Windows SQLite WAL locking, `target_files` symlink/path-traversal confinement, `verify_cmd` shell-injection/timeout, and WS backpressure (`1003`/`1013`) early with dedicated unit tests.
- **Seam-quality**: `ModelAdapter` protocol isolates LiteRT-LM CLI from `GoalRunner` and `SessionManager`; `daemon/__init__.py` uses lazy `__getattr__` so FastAPI/Uvicorn never leak into base CLI/MCP imports; `HashTFIDFEmbeddingProvider(dimension=768)` is used consistently (matching `src/buddhi/core/embeddings.py`).

---

## Security & Safety Controls

1. **Path Confinement (`PatchValidator` in `goal_loop.py`)**:
   - Pre-validate all `target_files` at goal start and re-validate every `EditPatch.path` before write.
   - Reject NUL/control chars, absolute paths, `..` segments, UNC/device prefixes (`\\`, `//`, `\\?\`, `\\.\`), drive-relative paths (`C:foo`), and `WINDOWS_RESERVED` names (`buddhi.memory.security`).
   - Resolve `ws_root = workspace.resolve(strict=True)` and verify `resolved.is_relative_to(ws_root)` (case-normalized on Windows) and membership in canonicalized `allowed_targets`.
   - Walk path components from `ws_root` down to `resolved` and reject any symlink (`is_symlink()`), non-regular file, or `.git/` / `.buddhi/core.db*` internal path.
   - Validate all search/replace hunks in memory first (abort batch on any miss/ambiguity); write atomically via `NamedTemporaryFile(dir=target.parent)` -> `flush()` + `os.fsync()` -> `os.replace()`.
2. **Subprocess & Secret Redaction**:
   - `LiteRTLMAdapter`: validate `BUDDHI_LITERT_BIN` and `BUDDHI_MODEL_PATH` exist as files before spawn; invoke via `asyncio.create_subprocess_exec(..., shell=False)` passing prompt via `stdin`; strip proxy/secret env vars (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `*_API_KEY`, `*_TOKEN`); enforce timeout and `1 MiB` stdout cap.
   - `verify_cmd`: parse with `shlex.split` (rejecting shell-chaining tokens `&&`, `||`, `;`, `|`, `` ` ``, `$(`, `>`, `<`); invoke `run_command_filtered(..., timeout=120.0, allow_shell_fallback=False)`.
   - Add `redact_secrets(text: str) -> str` in `src/buddhi/memory/security.py` and apply it to `last_error_summary` (capped to `<= 2000` chars), `task.stream` `log_line`, `buddhi exec --json`, and `verification` memory notes.
3. **Daemon Hardening**:
   - Hard-lock bind host to `127.0.0.1` (reject `0.0.0.0` / `::`). Validate `Host` header and reject non-local `Origin` headers on HTTP/WS (allow missing `Origin` for CLI/MCP, plus `localhost`/`127.0.0.1`/`tauri://localhost`).
   - `.buddhi/daemon.json` written atomically with `instance_id` (UUID4); `buddhi daemon stop` calls JSON-RPC `shutdown` after verifying `daemon.health` matches `pid`, `workspace`, and `instance_id`, cleaning up stale descriptors safely without signaling unrelated PIDs.
   - WS limits: text-only (`1003` on binary), max `32` clients (`1013`), incoming cap `4 MiB` (`1013`), per-client outbox cap `1024` frames / `8 MiB` (`1013`), graceful shutdown close code `1001`, drain mode error `-32000` (`SERVICE_DRAINING`, `retryable: true`).
   - Local HTTP RPC client uses `trust_env=False` (no proxy leakage).

---

## AGENTS.md Compliance Check

- [x] Project build & test commands adhered to (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/ tests/`)
- [x] Architectural constraints respected (Python >= 3.10, dual-DB isolation, 8K budget, atomic SQLite transactions, RTK verification gate, zero `temp/deepcode` coupling)
- [x] No unapproved external dependencies introduced (uses existing `[core]`, `[daemon]`, `[mcp]` extras in `pyproject.toml`)
- [x] UI / `DESIGN.md` / WCAG 2.2 AA gate: N/A for Phase 3 (backend/daemon/CLI/MCP only; UI deferred to Phase 4)

---

## Project Structure

### Documentation (this feature)

```text
.buddhi/specs/018-phase-3-litert/
├── spec.md              # Feature specification (/specify)
├── plan.md              # This file (/spec-plan)
└── tasks.md             # Task breakdown (/spec-tasks — next step)
```

### Source Code (repository root)

```text
src/buddhi/
├── cli.py                       # Register `daemon` Typer sub-app and `exec` command
├── core/
│   └── db.py                    # Add threading.RLock for safe asyncio.to_thread access
├── memory/
│   └── security.py              # Add reusable redact_secrets() helper
├── scripts/rtk/
│   └── runner.py                # Add optional timeout & allow_shell_fallback params
├── daemon/
│   ├── __init__.py              # Lazy exports (no top-level FastAPI/uvicorn imports)
│   ├── protocol.py              # JSON-RPC 2.0 envelopes, DaemonDescriptor, error/WS constants
│   ├── litert_adapter.py        # ModelAdapter protocol, LiteRTLMAdapter, MockLiteRTAdapter
│   ├── goal_loop.py             # EditPatch, PatchValidator, GoalResult, GoalRunner
│   ├── session_manager.py       # ClientConnection, SessionManager, 9 RPC handlers, WS broadcaster
│   └── server.py                # FastAPI HTTP/WS app factory, lifespan, drain/origin/frame guards
├── commands/
│   ├── daemon.py                # `buddhi daemon start|status|stop`
│   └── exec_cmd.py              # `buddhi exec --goal --verify --json --json-result`
└── mcp/
    ├── server.py                # Keep 7 v1 tools; register 4 v2 tools lazily
    └── tools/
        ├── attention.py         # execute_attention_route, execute_load_schema
        ├── recall.py            # execute_memory_recall
        └── delegate.py          # execute_delegate_task (daemon HTTP -> in-process fallback)

tests/daemon/
├── conftest.py                  # Optional-extra skip markers, tmp_workspace (git + core.db), MockLiteRTAdapter
├── test_litert_adapter.py       # 8K guard, async streaming, missing binary/model fail-fast
├── test_goal_loop.py            # Pass-1, retry-2 + RTK, escalate-3, path confinement, timeout
├── test_jsonrpc_daemon.py       # 9 RPCs, WS task.stream/server.warning, 1003/1013/1001, daemon CLI
├── test_mcp_v2_tools.py         # 4 v2 tools, 7 v1 regression, daemon vs fallback, missing sqlite-vec
└── test_exec_cmd.py             # --json NDJSON, --json-result schema, exit codes 0/1/130
```

**Structure Decision**: Extends the existing single-package Python layout under `src/buddhi/` matching `.buddhi/migration-guide.md` Section 2, reusing Phase 2 `src/buddhi/core/` and existing RTK/security modules directly without shims.

---

## Testing & Verification Strategy

- **Cross-platform `verify_cmd` fixtures**: Use `[sys.executable, "-c", ...]` (never POSIX-only shell tools) so tests pass reliably on Windows and Linux.
- **Flake-free FastAPI/WS tests**: Use `fastapi.testclient.TestClient(app)` context manager with an `asyncio.Event` gate on `MockLiteRTAdapter` and injectable small queue/client caps (`max_clients`, `max_outbox_frames`) — zero `time.sleep()` polling.
- **Windows WAL hygiene**: Every `CoreDatabase` instance in fixtures, MCP v2 calls, and FastAPI lifespan closes in `finally:` blocks; reset `mcp.server.OVERRIDE_ROOT` / `OVERRIDE_DB_PATH` in `finally:`; never call `os.chdir()` in tests.
- **Verification commands** (run via `terminal-runner`):
  - `uv run pytest tests/daemon/`
  - `uv run pytest`
  - `uv run ruff check .`
  - `uv run ruff format --check .`
  - `uv run mypy src/ tests/`

---

## Complexity Tracking

No `AGENTS.md` compliance violations. Minimal extensions to three existing files (`core/db.py` `RLock`, `memory/security.py` `redact_secrets`, `scripts/rtk/runner.py` `timeout`/`allow_shell_fallback`) are strictly backward-compatible and avoid duplicating Phase 2 / RTK infrastructure.
