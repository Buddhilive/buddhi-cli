"""CLI commands for managing the local Buddhi daemon (``start``, ``status``, ``stop``)."""

from __future__ import annotations

import json
import os
import signal
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import typer

daemon_app = typer.Typer(help="Manage the local BuddhiAI JSON-RPC/WebSocket daemon.")


def _pid_is_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, pid
        )
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _port_is_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((host, port)) == 0


def _local_rpc_call(
    host: str,
    port: int,
    method: str,
    params: dict[str, Any] | None = None,
    *,
    timeout: float = 3.0,
) -> dict[str, Any]:
    """Call local daemon JSON-RPC bypassing all HTTP proxy environment variables."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params or {},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"http://{host}:{port}/rpc",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))  # type: ignore[no-any-return]


def _read_descriptor(workspace: Path) -> Any:
    from buddhi.daemon.server import read_daemon_descriptor

    return read_daemon_descriptor(workspace)


def _remove_descriptor(workspace: Path) -> None:
    from buddhi.daemon.server import remove_daemon_descriptor

    remove_daemon_descriptor(workspace)


_DEFAULT_WORKSPACE = Path(".")
_DEFAULT_WORKSPACE_OPT = typer.Option(
    _DEFAULT_WORKSPACE, "--workspace", help="Workspace root directory."
)


@daemon_app.command("start")
def daemon_start(
    host: str = typer.Option("127.0.0.1", "--host", help="Loopback bind host."),
    port: int = typer.Option(7420, "--port", help="TCP port to bind."),
    workspace: Path = _DEFAULT_WORKSPACE_OPT,
) -> None:
    """Start the local JSON-RPC 2.0 / WebSocket daemon."""
    if host not in ("127.0.0.1", "localhost"):
        typer.echo(
            f"Error: Daemon must bind strictly to loopback (127.0.0.1/localhost), got {host!r}.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        import fastapi  # type: ignore[import-not-found] # noqa: F401
        import uvicorn  # type: ignore[import-not-found] # noqa: F401
    except ImportError as exc:
        typer.echo(
            "Error: Optional daemon dependencies not installed. "
            'Run: uv pip install "buddhi-ai[daemon]"',
            err=True,
        )
        raise typer.Exit(code=1) from exc

    ws_root = workspace.resolve()
    existing = _read_descriptor(ws_root)
    if existing is not None:
        if _pid_is_alive(existing.pid):
            typer.echo(
                f"Error: Daemon already running (pid={existing.pid}, {existing.host}:{existing.port}).",
                err=True,
            )
            raise typer.Exit(code=1)
        _remove_descriptor(ws_root)

    if _port_is_in_use(host, port):
        typer.echo(
            f"Error: Port {host}:{port} is already in use.",
            err=True,
        )
        raise typer.Exit(code=1)

    from buddhi.daemon.server import run_daemon

    run_daemon(ws_root, host=host, port=port)


@daemon_app.command("status")
def daemon_status(
    workspace: Path = _DEFAULT_WORKSPACE_OPT,
    as_json: bool = typer.Option(False, "--json", help="Emit JSON status."),
) -> None:
    """Report daemon status and clean up stale ``.buddhi/daemon.json`` descriptors."""
    ws_root = workspace.resolve()
    desc_path = ws_root / ".buddhi" / "daemon.json"
    if not desc_path.is_file():
        payload = {"running": False, "reason": "no_descriptor"}
        if as_json:
            typer.echo(json.dumps(payload))
        else:
            typer.echo("Daemon is not running.")
        return

    try:
        raw = json.loads(desc_path.read_text(encoding="utf-8"))
        pid = int(raw["pid"])
        host = str(raw["host"])
        port = int(raw["port"])
        instance_id = str(raw.get("instance_id", ""))
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        desc_path.unlink(missing_ok=True)
        payload = {"running": False, "reason": "stale_descriptor_cleaned"}
        if as_json:
            typer.echo(json.dumps(payload))
        else:
            typer.echo("Daemon descriptor was corrupt; cleaned up.")
        return

    if not _pid_is_alive(pid):
        desc_path.unlink(missing_ok=True)
        payload = {"running": False, "reason": "stale_pid_cleaned", "pid": pid}
        if as_json:
            typer.echo(json.dumps(payload))
        else:
            typer.echo(f"Daemon PID {pid} is dead; cleaned stale descriptor.")
        return

    try:
        rpc_resp = _local_rpc_call(host, port, "daemon.health", timeout=2.0)
        health = rpc_resp.get("result", {})
        matches = (
            health.get("pid") == pid
            and Path(str(health.get("workspace", ""))).resolve() == ws_root
            and (not instance_id or health.get("instance_id") == instance_id)
        )
        if not matches:
            desc_path.unlink(missing_ok=True)
            payload = {"running": False, "reason": "pid_mismatch_cleaned"}
            if as_json:
                typer.echo(json.dumps(payload))
            else:
                typer.echo("Daemon descriptor did not match live instance; cleaned up.")
            return
        payload = {"running": True, "host": host, "port": port, "health": health}
        if as_json:
            typer.echo(json.dumps(payload))
        else:
            typer.echo(
                f"Daemon running (pid={pid}, {host}:{port}, active_tasks={health.get('active_tasks', 0)})."
            )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        payload = {"running": False, "reason": "unreachable", "pid": pid}
        if as_json:
            typer.echo(json.dumps(payload))
        else:
            typer.echo(f"Daemon PID {pid} is unreachable at {host}:{port}.")


@daemon_app.command("stop")
def daemon_stop(
    workspace: Path = _DEFAULT_WORKSPACE_OPT,
) -> None:
    """Stop the running daemon cleanly after verifying descriptor identity."""
    ws_root = workspace.resolve()
    desc_path = ws_root / ".buddhi" / "daemon.json"
    if not desc_path.is_file():
        typer.echo("Daemon is not running.")
        return

    try:
        raw = json.loads(desc_path.read_text(encoding="utf-8"))
        pid = int(raw["pid"])
        host = str(raw["host"])
        port = int(raw["port"])
        instance_id = str(raw.get("instance_id", ""))
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        desc_path.unlink(missing_ok=True)
        typer.echo("Removed corrupt daemon descriptor.")
        return

    if not _pid_is_alive(pid):
        desc_path.unlink(missing_ok=True)
        typer.echo(f"Removed stale daemon descriptor for dead PID {pid}.")
        return

    verified = False
    try:
        health_resp = _local_rpc_call(host, port, "daemon.health", timeout=2.0)
        health = health_resp.get("result", {})
        verified = (
            health.get("pid") == pid
            and Path(str(health.get("workspace", ""))).resolve() == ws_root
            and (not instance_id or health.get("instance_id") == instance_id)
        )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        verified = False

    if not verified:
        desc_path.unlink(missing_ok=True)
        typer.echo(
            "Daemon identity could not be verified; removed descriptor without signaling PID."
        )
        return

    try:
        _local_rpc_call(host, port, "shutdown", timeout=3.0)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        pass

    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if not _pid_is_alive(pid):
            desc_path.unlink(missing_ok=True)
            typer.echo(f"Stopped daemon (pid={pid}).")
            return
        time.sleep(0.1)

    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass
    desc_path.unlink(missing_ok=True)
    typer.echo(f"Sent termination signal to daemon (pid={pid}).")
