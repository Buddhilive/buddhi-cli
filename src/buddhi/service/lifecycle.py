"""Shared loopback daemon auto-start and file-locked lifecycle bootstrap."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from buddhi.config import BuddhiConfig, read_daemon_state


class DaemonStartupError(RuntimeError):
    """Raised when the local Buddhi daemon fails to start or become healthy."""


@dataclass(frozen=True)
class DaemonHandle:
    """Connection metadata returned by `ensure_daemon`."""

    base_url: str
    host: str
    port: int
    token: str | None
    mode: str  # "attached" | "spawned"
    pid: int | None = None


def is_daemon_healthy(base_url: str, timeout_s: float = 0.8) -> bool:
    try:
        resp = httpx.get(f"{base_url.rstrip('/')}/health", timeout=timeout_s)
        return resp.status_code == 200
    except httpx.HTTPError:
        return False


def _read_token(cfg: BuddhiConfig) -> str | None:
    state = read_daemon_state(cfg.daemon_state_path)
    if not state:
        return None
    tok = state.get("local_token")
    return str(tok) if tok else None


def _read_pid(cfg: BuddhiConfig) -> int | None:
    state = read_daemon_state(cfg.daemon_state_path)
    if not state:
        return None
    pid = state.get("pid")
    return pid if isinstance(pid, int) else None


def _read_log_tail(path: Path, max_lines: int = 20) -> str:
    if not path.exists():
        return ""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[-max_lines:])
    except OSError:
        return ""


@contextmanager
def _spawn_lock(lock_path: Path, timeout_s: float = 15.0) -> Iterator[None]:
    """Acquire an exclusive lockfile so concurrent clients do not double-spawn."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout_s
    fd: int | None = None
    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode("ascii"))
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                # Reclaim stale lock after timeout rather than deadlocking forever.
                lock_path.unlink(missing_ok=True)
                continue
            time.sleep(0.1)
    try:
        yield
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        lock_path.unlink(missing_ok=True)


def _spawn_daemon_process(cfg: BuddhiConfig, log_path: Path) -> subprocess.Popen[str]:
    cmd = [
        sys.executable,
        "-m",
        "buddhi",
        "serve",
        "--host",
        cfg.daemon_host,
        "--port",
        str(cfg.daemon_port),
    ]
    env = os.environ.copy()
    env.setdefault("BUDDHI_HOME", str(cfg.home_dir))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write(f"\n--- spawning buddhi serve on {cfg.daemon_host}:{cfg.daemon_port} ---\n")
        log_file.flush()
        kwargs: dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "stdout": log_file,
            "stderr": subprocess.STDOUT,
            "text": True,
            "env": env,
            "close_fds": os.name != "nt",
        }
        if os.name == "nt":
            no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            new_group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            kwargs["creationflags"] = no_window | new_group
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE
            kwargs["startupinfo"] = startupinfo
        else:
            kwargs["start_new_session"] = True
        return subprocess.Popen(cmd, **kwargs)


def ensure_daemon(cfg: BuddhiConfig, *, timeout_s: float = 20.0) -> DaemonHandle:
    """Attach to a running local daemon or spawn a detached `buddhi serve` instance."""
    base_url = f"http://{cfg.daemon_host}:{cfg.daemon_port}"
    if is_daemon_healthy(base_url):
        return DaemonHandle(
            base_url=base_url,
            host=cfg.daemon_host,
            port=cfg.daemon_port,
            token=_read_token(cfg),
            mode="attached",
            pid=_read_pid(cfg),
        )

    cfg.ensure_dirs()
    lock_path = cfg.home_dir / "daemon.spawn.lock"
    log_path = cfg.logs_dir / "daemon.log"

    with _spawn_lock(lock_path, timeout_s=min(timeout_s, 15.0)):
        if is_daemon_healthy(base_url):
            return DaemonHandle(
                base_url=base_url,
                host=cfg.daemon_host,
                port=cfg.daemon_port,
                token=_read_token(cfg),
                mode="attached",
                pid=_read_pid(cfg),
            )

        proc = _spawn_daemon_process(cfg, log_path)
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if is_daemon_healthy(base_url, timeout_s=0.6):
                return DaemonHandle(
                    base_url=base_url,
                    host=cfg.daemon_host,
                    port=cfg.daemon_port,
                    token=_read_token(cfg),
                    mode="spawned",
                    pid=proc.pid,
                )
            if proc.poll() is not None:
                break
            time.sleep(0.2)

    tail = _read_log_tail(log_path)
    detail = f"\nRecent daemon.log output:\n{tail}" if tail else ""
    raise DaemonStartupError(
        f"Buddhi daemon failed to become healthy on {base_url} within {timeout_s}s{detail}"
    )
