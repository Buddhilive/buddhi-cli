"""Async subprocess runner with process-tree cleanup (Job Object/taskkill or pgid)."""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

OutputCallback = Callable[[str], Awaitable[None]]


async def run_terminal_command(
    command: str,
    cwd: Path,
    *,
    timeout_s: float = 60.0,
    on_output: OutputCallback | None = None,
) -> dict[str, Any]:
    """Execute a command with stripped daemon secrets and clean process-tree teardown."""
    clean_env = {
        k: v
        for k, v in os.environ.items()
        if not (k.startswith("BUDDHI_") and "TOKEN" in k.upper())
    }
    kwargs: dict[str, Any] = {
        "stdout": asyncio.subprocess.PIPE,
        "stderr": asyncio.subprocess.STDOUT,
        "cwd": str(cwd),
        "env": clean_env,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True

    proc = await asyncio.create_subprocess_shell(command, **kwargs)
    lines: list[str] = []

    async def _pump() -> None:
        assert proc.stdout is not None
        while True:
            raw = await proc.stdout.readline()
            if not raw:
                break
            text = raw.decode("utf-8", errors="replace")
            lines.append(text)
            if on_output is not None:
                await on_output(text)

    try:
        await asyncio.wait_for(_pump(), timeout=timeout_s)
        code = await proc.wait()
        return {"command": command, "exit_code": code, "output": "".join(lines), "timed_out": False}
    except TimeoutError:
        _kill_tree(proc.pid)
        try:
            await proc.wait()
        except ProcessLookupError:
            pass
        return {
            "command": command,
            "exit_code": -1,
            "output": "".join(lines) + f"\n[timed out after {timeout_s}s]",
            "timed_out": True,
        }


def _kill_tree(pid: int) -> None:
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        else:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
    except OSError:
        pass
