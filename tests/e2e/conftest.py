"""Shared pytest fixtures for Phase 5 end-to-end tests (``tests/e2e/``)."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import shlex
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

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


def _win_quote(value: str) -> str:
    escaped = value.replace('"', '\\"')
    return f'"{escaped}"'


def make_py_verify_cmd(code: str) -> str:
    """Build a cross-platform Windows-safe ``verify_cmd`` invoking ``sys.executable``."""
    exe = (
        _win_quote(sys.executable)
        if sys.platform == "win32"
        else shlex.quote(sys.executable)
    )
    script = _win_quote(code) if sys.platform == "win32" else shlex.quote(code)
    return f"{exe} -c {script}"


def find_free_port() -> int:
    """Return an unused ephemeral loopback port on ``127.0.0.1``."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def seed_minimal_tree_graph_db(workspace: Path) -> Path:
    """Write a minimal Schema v2 ``.buddhi/graphs/tree-graph.db`` for sync tests."""
    from buddhi.persist.sqlite_writer import _SCHEMA, SCHEMA_VERSION

    graph_dir = workspace / ".buddhi" / "graphs"
    graph_dir.mkdir(parents=True, exist_ok=True)
    db_path = graph_dir / "tree-graph.db"
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(_SCHEMA)
        conn.executemany(
            "INSERT INTO nodes (id, kind, name, qualified_name, file_path, language, "
            "start_line, end_line, parent_id, signature, external, snippet, community_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    "file:target.py",
                    "file",
                    "target.py",
                    "target.py",
                    "target.py",
                    "python",
                    1,
                    5,
                    None,
                    None,
                    0,
                    "VALUE = 1\n",
                    1,
                ),
                (
                    "fn:target.py::compute",
                    "function",
                    "compute",
                    "target.compute",
                    "target.py",
                    "python",
                    1,
                    5,
                    "file:target.py",
                    "def compute() -> int:",
                    0,
                    "def compute() -> int:\n    return 1\n",
                    1,
                ),
            ],
        )
        conn.execute(
            "INSERT INTO edges (source_id, target_id, kind, resolved, confidence, confidence_score, context) "
            "VALUES (?, ?, ?, 1, 'EXTRACTED', 1.0, 'contains')",
            ("file:target.py", "fn:target.py::compute"),
        )
        conn.executemany(
            "INSERT INTO meta (key, value) VALUES (?, ?)",
            [
                ("schema_version", SCHEMA_VERSION),
                ("root_path", str(workspace)),
                ("node_count", "2"),
                ("edge_count", "1"),
            ],
        )
        conn.commit()
    finally:
        conn.close()
    return db_path


def _rpc_post(
    host: str, port: int, method: str, params: dict[str, Any] | None = None
) -> dict[str, Any]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    ).encode("utf-8")
    req = urllib.request.Request(
        f"http://{host}:{port}/rpc",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener.open(req, timeout=5.0) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        assert isinstance(data, dict)
        return data


@contextmanager
def run_live_daemon(
    workspace: Path,
    *,
    adapter: Any,
    host: str = "127.0.0.1",
) -> Iterator[tuple[str, int]]:
    """Run a real ``uvicorn.Server`` loopback daemon on an ephemeral port."""
    import uvicorn  # type: ignore[import-not-found]

    from buddhi.daemon.server import create_app, daemon_descriptor_path

    port = find_free_port()
    app = create_app(
        workspace,
        adapter=adapter,
        host=host,
        port=port,
        write_descriptor=True,
    )
    config = uvicorn.Config(
        app=app,
        host=host,
        port=port,
        log_level="error",
        ws="websockets",
    )
    server = uvicorn.Server(config)
    loop = asyncio.new_event_loop()

    def _serve() -> None:
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(server.serve())
        finally:
            loop.close()

    thread = threading.Thread(target=_serve, daemon=True)
    thread.start()

    deadline = time.monotonic() + 10.0
    ready = False
    while time.monotonic() < deadline:
        if daemon_descriptor_path(workspace).is_file():
            try:
                res = _rpc_post(host, port, "daemon.health")
                if res.get("result", {}).get("status") == "ok":
                    ready = True
                    break
            except Exception:  # noqa: BLE001, S110
                pass
        time.sleep(0.05)

    if not ready:
        server.should_exit = True
        thread.join(timeout=5.0)
        raise RuntimeError(f"Live daemon failed to start on http://{host}:{port}")

    try:
        yield host, port
    finally:
        server.should_exit = True
        thread.join(timeout=10.0)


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
