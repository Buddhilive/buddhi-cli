"""Shared pytest fixtures for ``tests/daemon/``."""

from __future__ import annotations

import importlib.util
import shlex
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from buddhi.core.db import CoreDatabase

HAS_SQLITE_VEC = importlib.util.find_spec("sqlite_vec") is not None
HAS_DAEMON = all(
    importlib.util.find_spec(pkg) is not None
    for pkg in ("fastapi", "httpx", "websockets", "uvicorn")
)
HAS_MCP = importlib.util.find_spec("mcp") is not None

requires_sqlite_vec = pytest.mark.skipif(
    not HAS_SQLITE_VEC,
    reason="requires optional extra buddhi-ai[core] (sqlite-vec)",
)
requires_daemon = pytest.mark.skipif(
    not HAS_DAEMON,
    reason="requires optional extra buddhi-ai[daemon] (fastapi, httpx, websockets, uvicorn)",
)
requires_mcp = pytest.mark.skipif(
    not HAS_MCP,
    reason="requires optional extra buddhi-ai[mcp]",
)


def make_py_verify_cmd(code: str) -> str:
    """Build a cross-platform Windows-safe ``verify_cmd`` string invoking ``sys.executable``."""
    return f"{shlex.quote(sys.executable) if sys.platform != 'win32' else _win_quote(sys.executable)} -c {_win_quote(code) if sys.platform == 'win32' else shlex.quote(code)}"


def _win_quote(value: str) -> str:
    escaped = value.replace('"', '\\"')
    return f'"{escaped}"'


@pytest.fixture
def tmp_git_workspace(tmp_path: Path) -> Path:
    """Initialize a minimal git repository inside ``tmp_path`` without changing CWD."""
    subprocess.run(
        ["git", "init"],
        cwd=str(tmp_path),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=str(tmp_path),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=str(tmp_path),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    target = tmp_path / "target.py"
    target.write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "target.py"],
        cwd=str(tmp_path),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["git", "commit", "-m", "initial"],
        cwd=str(tmp_path),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return tmp_path


@pytest.fixture
def daemon_core_db(tmp_git_workspace: Path) -> Iterator[CoreDatabase]:
    """Open ``.buddhi/core.db`` inside ``tmp_git_workspace`` and close on teardown."""
    if not HAS_SQLITE_VEC:
        pytest.skip("requires optional extra buddhi-ai[core] (sqlite-vec)")
    from buddhi.core.db import CoreDatabase

    db = CoreDatabase(tmp_git_workspace, embedding_dim=768)
    try:
        yield db
    finally:
        db.close()
