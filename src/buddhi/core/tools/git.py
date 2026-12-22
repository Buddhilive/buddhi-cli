"""Read-only git status, diff, and log helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any


def _run_git(workspace: Path, *args: str) -> dict[str, Any]:
    proc = subprocess.run(
        ["git", *args],
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    return {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}


def tool_git_status(workspace: Path) -> dict[str, Any]:
    return _run_git(workspace, "status", "--short", "--branch")


def tool_git_diff(workspace: Path, path: str | None = None) -> dict[str, Any]:
    args = ["diff"]
    if path:
        args.append(path)
    return _run_git(workspace, *args)


def tool_git_log(workspace: Path, count: int = 10) -> dict[str, Any]:
    return _run_git(workspace, "log", f"-n{max(1, min(count, 50))}", "--oneline")
