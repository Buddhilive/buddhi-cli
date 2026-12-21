# DeepCode Clean-Room Reference Audit

> **Status:** Read-only architectural reference for BuddhiAI CLI 2.0.
> **Source policy:** Do not copy, import, or modify files under `temp/deepcode`.

This document defines four clean-room specifications for BuddhiAI CLI 2.0:

1. JSON-RPC 2.0 IPC and WebSocket event streaming.
2. `/goal` execution loop and verification state machine.
3. Headless worker `exec --json` output contract.
4. Tauri v2 desktop sidecar lifecycle.

All runtime implementations in `src/buddhi/`, `web-ui/`, and `desktop/` must follow these contracts without referencing `temp/deepcode`.

---

## 1. JSON-RPC 2.0 IPC and WebSocket Event Stream

This specification covers local daemon communication between the CLI, TUI, Web UI, Desktop shell, and `buddhi-mcp`.

### 1.1 Message Envelopes

Use standard JSON-RPC 2.0 envelopes over HTTP and WebSocket:

- **Request:** `{"jsonrpc": "2.0", "id": "<string|int>", "method": "<namespace/action>", "params": {}}`
- **Response (success):** `{"jsonrpc": "2.0", "id": "<string|int>", "result": {}}`
- **Response (error):** `{"jsonrpc": "2.0", "id": "<string|int>", "error": {"code": <int>, "message": "<text>", "data": {}}}`
- **Notification:** `{"jsonrpc": "2.0", "method": "<namespace.event>", "params": {}}`

Notifications omit the `id` field. Clients do not reply to notifications.

### 1.2 Retained Method Namespaces

Retain these local-first method namespaces in the Buddhi daemon:

- Lifecycle: `initialize`, `shutdown`, `daemon.health`.
- Sessions and tasks: `session.create`, `task.submit`, `task.list`, `task.get`.
- Workspace and graph: `graph.query`, `memory.search`.
- Threads and goals: `thread/*`, `turn/*`, `thread/goal/*`.
- Approvals and replay: `approval/respond`, `event/replay`.
- Local tools: files, git, terminal, tests, skills, hooks, MCP, and diagnostics.

### 1.3 Excluded Method Namespaces

Omit all cloud-only and non-local methods from BuddhiAI CLI 2.0:

- Cloud provider login and logout (`provider/login/*`, `provider/logout`).
- Remote OAuth flows (`mcp/oauth/*`).
- Billing, account, and subscription endpoints.
- Dictation and voice transcription endpoints.
- External telemetry and usage reporting.

### 1.4 WebSocket Framing and Backpressure

Enforce these WebSocket transport rules:

- Accept text-only JSON frames. Reject binary frames with close code `1003`.
- Send a heartbeat ping every `30` seconds. Close the socket if no pong arrives within `2` seconds.
- Limit concurrent WebSocket clients to `32`.
- Bound the outbox queue to `1024` frames or `8 MiB`.
- Bound the incoming queue to `32` frames or `4 MiB`.
- Disconnect slow clients with close code `1013` on queue overflow. Do not drop replies silently.
- Clients recover missed durable events with `event/replay`.

Use these standard close codes:

| Code | Meaning | Client action |
| --- | --- | --- |
| `1000` | Normal shutdown | Stop reconnecting |
| `1001` | Daemon stopping | Reconnect with backoff |
| `1003` | Binary frame rejected | Send UTF-8 JSON text only |
| `1008` | Auth expired or revoked | Re-authenticate local token |
| `1013` | Backpressure overflow | Reconnect and call `event/replay` |

### 1.5 Concurrency and Drain Semantics

Isolate normal and slow requests into separate executors:

- Normal executor cap: `8` concurrent requests.
- Slow executor cap: `4` concurrent requests.

During daemon drain mode, allow only these methods:

- `initialize`
- `shutdown`
- `event/replay`
- `approval/respond`
- Read, interrupt, and close operations.

Reject all other methods during drain mode with JSON-RPC error code `-32000`, reason `SERVICE_DRAINING`, and `"retryable": true`.

### 1.6 Streaming Notifications

Broadcast live progress with these notification envelopes:

- `task.stream`: `{"task_id": "<id>", "phase": "context|reason|tool|verify", "token_usage": <int>, "log_line": "<text>"}`
- `thread.updated`: Thread metadata and status transitions.
- `item.delta`: Live-only token offsets. Do not persist `item.delta` as durable state.
- `server.warning`: Context pressure alerts (at `70%` of the `8000`-token budget) and operational warnings.
- `terminal.output` and `terminal.exit`: Subprocess output chunks and exit codes.
- `skills.changed`, `mcp.changed`, and `settings.changed`: Live configuration reload signals.

---

## 2. `/goal` Loop and Verification State Machine

The `/goal` runner executes autonomous tasks against an explicit verification command inside the `8000`-token context budget.

### 2.1 State Transitions

Use these canonical task states:

```text
pending -> running -> verify -> passed
                         |
                         +-> retry -> running
                         |
                         +-> escalated (blocked)
```

Support these user-driven state transitions:

- `paused`: Stop active retries without deleting task state.
- `reopen`: Move a `passed` or `escalated` goal back to `running`.
- `cleared`: Remove the active goal binding from the session.

### 2.2 Turn-Scoped Runtime Rules

Apply these runtime guards on every turn:

- Bind one `GoalRuntimeContext` (`thread_id`, `goal_id`, `turn_id`) at a time.
- Expose only `get_goal`, `update_goal`, and `propose_goal_checks` for goal control.
- Call `settle()` before running the verification gate.
- Hold completion claims while child sub-agents are still running (cap: `3` held claims).
- Block premature agent self-blocking before `3` completed turns, unless the user declines an approval.

### 2.3 Verification Gate Pipeline

Run verification checks from cheapest to most expensive:

1. **Rule-based check:** Check deterministic invariants and required fields.
2. **Command check:** Run the explicit `verify_cmd` and compress output with RTK filters on failure.
3. **Independent review:** Optional reviewer verdict when configured.

Each verification request supplies `objective`, `reason`, `evidence`, `pending`, `progress_marker`, `checks`, and `check_runs`.

Each verdict returns `confirmed`, `justification`, `impossible`, `tokens`, `stage`, `conflict`, and `faithfulness`.

Fail closed if the verifier raises an unexpected exception. If the verifier is unavailable, transition to `escalated` (`blocked`) without incrementing the rejection count.

### 2.4 Retry-Cap and Staleness Guards

Stop retrying and escalate when any guard fires:

- The verifier sets `impossible = true`.
- Consecutive stalled claims (unchanged `progress_marker`) reach `3`.
- Total rejections reach `10`.
- An external edit modifies `expected_objective`. Discard stale verdicts that target an older objective.

For delegated tasks from Antigravity MCP, default `max_attempts` to `3` and return a compact escalation digest (`status`, `attempts`, `diff_summary`, `verification_output`).

### 2.5 CLI and TUI Command Grammar

Support these `/goal` commands:

- `/goal [show|status|set|start|edit|reopen|pause|resume|continue|wait|clear]`
- `/goal checks [show|add <cmd>|confirm|dismiss|clear]`

If a user supplies trailing arguments after a bare keyword, treat the full text as the goal objective. Require two-step confirmation before adopting agent-proposed verification commands.

---

## 3. Headless Worker (`exec --json`) Output Contract

The headless worker enables machine-readable delegation from scripts, CI pipelines, and Antigravity MCP.

### 3.1 Output Modes

Support these stdout/stderr contracts:

- **Human transcript (default):** `--transcript summary|normal|verbose`.
- **NDJSON stream:** `--json` writes one JSON event per line to stdout. Write status messages and errors to stderr.
- **Terminal summary:** `--json-result` writes one final JSON result object to stdout. When combined with `--json`, emit it as the last line.
- **Detached start:** `--detach` writes `{"threadId": "<id>", "turnId": "<id>", "status": "running", "detached": true}` and exits with code `0`.

### 3.2 Result JSON Schema

Emit this final JSON object on completion:

```json
{
  "type": "result",
  "status": "passed",
  "stopReason": "verified",
  "finalText": "Summary of changes.",
  "sessionId": "<id>",
  "turnId": "<id>",
  "model": "gemma-4-e4b",
  "effort": "default",
  "workspace": "<path>",
  "exitCode": 0
}
```

On failure or interruption, set `status` to `"error"` or `"interrupted"`, include `"error"` text when available, and set a non-zero `exitCode`.

### 3.3 Exit Codes and Non-TTY Approvals

Return these exit codes:

- `0`: Task passed or detached cleanly.
- `1`: Verification failed, configuration error, or application error.
- `130`: User interrupted execution (`KeyboardInterrupt`).

In non-TTY mode, auto-deny interactive approval prompts and write an actionable explanation to stderr.

---

## 4. Tauri v2 Desktop Sidecar Lifecycle

> **Phase 4 Implementation Note:** In `019-multi-surface-clients`, the desktop shell (`desktop/src-tauri/src/sidecar.rs`) communicates with the Phase 3 Python daemon over loopback HTTP/WS (`http://127.0.0.1:7420/health`, `POST /rpc`, `ws://127.0.0.1:7420/ws`), attaching to an already-healthy daemon or spawning `buddhi daemon start --host 127.0.0.1 --port 7420`. This supersedes the piped-stdio framing described below.

The desktop app wraps the Angular 22 frontend and manages the local Python daemon as a child sidecar process.

### 4.1 Lifecycle States

Track sidecar state with these phases:

```text
stopped -> starting -> ready -> stopping -> stopped
               |
               +-> crashed
```

Guard callbacks with a monotonic `AtomicU64` generation counter. Ignore stdout, stderr, or exit events from older generations.

### 4.2 Spawn and Stdio Framing

Start the sidecar with piped `stdin`, `stdout`, and `stderr`:

- Read stdout and stderr on dedicated worker threads.
- Enforce a maximum message size of `1 MiB`.
- Map transport and protocol failures to `BridgeError` (`code`, `message`, `retryable`, `data`).

### 4.3 Startup Readiness Handshake

Check readiness before marking the sidecar as `ready`:

1. Send a JSON-RPC `initialize` request with `protocolVersion` and `clientInfo`.
2. Wait up to `45` seconds for startup (`STARTUP_TIMEOUT = 45s`).
3. Use `30` seconds for normal requests (`REQUEST_TIMEOUT = 30s`) with a `5`-second response margin.
4. If startup fails or times out, set state to `crashed` and force-kill the child process.

### 4.4 Graceful Shutdown

Stop the sidecar cleanly when the desktop window closes:

1. Send a JSON-RPC `shutdown` request with a `3`-second timeout.
2. Poll `try_wait()` for up to `35` seconds (`SHUTDOWN_EXIT_GRACE = 35s`).
3. Force-kill the child process if it is still alive after the grace period.
4. Fail all pending requests with error code `SIDECAR_STOPPED`.
5. Set state to `stopped`.

### 4.5 Build-From-Source `tauri.conf.json` Contract

Configure the Tauri v2 shell to build from source without prebuilt third-party binaries:

- Point `build.frontendDist` to `../../web-ui/dist/web-ui/browser` (resolved relative to `desktop/src-tauri/`).
- Set `build.beforeBuildCommand` to `npm --prefix ../web-ui run build`.
- Restrict CSP `connect-src` to `'self' ipc: http://ipc.localhost` (plus `http://127.0.0.1:7420` and `ws://127.0.0.1:7420` when connecting to the local daemon in Phase 4).
