"""Integration tests for the local JSON-RPC 2.0 HTTP/WS daemon (US2 / SC-003)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conftest import make_py_verify_cmd, requires_daemon, requires_sqlite_vec
from typer.testing import CliRunner

from buddhi.cli import app as cli_app
from buddhi.daemon.litert_adapter import MockLiteRTAdapter


def _patch_json(path: str, search: str, replace: str) -> str:
    return json.dumps(
        {"patches": [{"path": path, "search": search, "replace": replace}]}
    )


@requires_daemon
@requires_sqlite_vec
def test_daemon_all_9_rpc_methods_and_descriptor_lifecycle(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    from fastapi.testclient import TestClient  # type: ignore[import-not-found]

    from buddhi.daemon.server import create_app, daemon_descriptor_path

    adapter = MockLiteRTAdapter(
        responses=[_patch_json("target.py", "VALUE = 1", "VALUE = 7")]
    )
    verify_cmd = make_py_verify_cmd(
        "from pathlib import Path; assert 'VALUE = 7' in Path('target.py').read_text(encoding='utf-8')"
    )
    app = create_app(tmp_git_workspace, db=daemon_core_db, adapter=adapter)
    desc_path = daemon_descriptor_path(tmp_git_workspace)

    with TestClient(app) as client:
        assert desc_path.is_file()
        desc = json.loads(desc_path.read_text(encoding="utf-8"))
        assert desc["host"] == "127.0.0.1"
        assert desc["instance_id"]

        # 1. initialize
        r_init = client.post(
            "/rpc", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"}
        )
        assert r_init.status_code == 200
        assert r_init.json()["result"]["protocolVersion"] == "2.0"

        # 2. daemon.health
        r_health = client.post(
            "/rpc", json={"jsonrpc": "2.0", "id": 2, "method": "daemon.health"}
        )
        assert r_health.json()["result"]["status"] == "ok"
        assert r_health.json()["result"]["litert_available"] is True

        # 3. session.create
        r_sess = client.post(
            "/rpc", json={"jsonrpc": "2.0", "id": 3, "method": "session.create"}
        )
        sess_res = r_sess.json()["result"]
        assert sess_res["max_token_budget"] == 8000
        session_id = sess_res["session_id"]

        # 4. task.submit (wait=True)
        r_task = client.post(
            "/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 4,
                "method": "task.submit",
                "params": {
                    "goal": "Set VALUE to 7",
                    "verify_cmd": verify_cmd,
                    "target_files": ["target.py"],
                    "session_id": session_id,
                    "wait": True,
                },
            },
        )
        task_res = r_task.json()["result"]
        assert task_res["status"] == "passed"
        task_id = task_res["task_id"]

        # 5. task.list
        r_list = client.post(
            "/rpc", json={"jsonrpc": "2.0", "id": 5, "method": "task.list"}
        )
        assert any(t["id"] == task_id for t in r_list.json()["result"]["tasks"])

        # 6. task.get
        r_get = client.post(
            "/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 6,
                "method": "task.get",
                "params": {"task_id": task_id},
            },
        )
        assert r_get.json()["result"]["task"]["status"] == "passed"

        # 7. graph.query
        r_graph = client.post(
            "/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 7,
                "method": "graph.query",
                "params": {"query": "target"},
            },
        )
        assert "nodes" in r_graph.json()["result"]
        assert "edges" in r_graph.json()["result"]

        # 8. memory.search
        r_mem = client.post(
            "/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 8,
                "method": "memory.search",
                "params": {"query": "VALUE"},
            },
        )
        assert len(r_mem.json()["result"]["notes"]) >= 1

        # Cloud-only method rejected with -32601
        r_cloud = client.post(
            "/rpc", json={"jsonrpc": "2.0", "id": 9, "method": "provider/login/start"}
        )
        assert r_cloud.json()["error"]["code"] == -32601

        # Foreign Origin rejected
        r_origin = client.post(
            "/rpc",
            json={"jsonrpc": "2.0", "id": 10, "method": "daemon.health"},
            headers={"Origin": "https://evil.example"},
        )
        assert r_origin.status_code == 403

        # 9. shutdown -> enters drain mode
        r_shut = client.post(
            "/rpc", json={"jsonrpc": "2.0", "id": 11, "method": "shutdown"}
        )
        assert r_shut.json()["result"]["status"] == "draining"

        # Drain mode rejects task.submit with -32000 SERVICE_DRAINING
        r_drain = client.post(
            "/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 12,
                "method": "task.submit",
                "params": {
                    "goal": "x",
                    "verify_cmd": "y",
                    "target_files": ["target.py"],
                },
            },
        )
        assert r_drain.json()["error"]["code"] == -32000
        assert r_drain.json()["error"]["data"]["retryable"] is True

    assert not desc_path.exists()


@requires_daemon
@requires_sqlite_vec
def test_daemon_ws_streams_task_events_and_rejects_binary_frames(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    from fastapi.testclient import TestClient  # type: ignore[import-not-found]
    from starlette.websockets import WebSocketDisconnect

    from buddhi.daemon.server import create_app

    adapter = MockLiteRTAdapter(
        responses=[_patch_json("target.py", "VALUE = 1", "VALUE = 5")]
    )
    verify_cmd = make_py_verify_cmd("import sys; sys.exit(0)")
    app = create_app(
        tmp_git_workspace, db=daemon_core_db, adapter=adapter, write_descriptor=False
    )

    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "task.submit",
                    "params": {
                        "goal": "WS stream test",
                        "verify_cmd": verify_cmd,
                        "target_files": ["target.py"],
                        "wait": True,
                    },
                }
            )
            phases: list[str] = []
            rpc_reply = None
            for _ in range(30):
                msg = ws.receive_json()
                if msg.get("method") == "task.stream":
                    phases.append(msg["params"]["phase"])
                elif msg.get("id") == 1:
                    rpc_reply = msg
                    break
            assert rpc_reply is not None
            assert rpc_reply["result"]["status"] == "passed"
            for expected in ("context", "reason", "tool", "verify"):
                assert expected in phases

        # Binary frame rejected with close code 1003
        with client.websocket_connect("/ws") as ws_bin:
            ws_bin.send_bytes(b"\x01\x02\x03")
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws_bin.receive_json()
            assert exc_info.value.code == 1003


@requires_daemon
@requires_sqlite_vec
def test_daemon_ws_outbox_overflow_returns_1013(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    from buddhi.daemon.session_manager import ClientConnection

    conn = ClientConnection(client_id="c1", max_frames=2, max_bytes=1024)
    assert conn.enqueue('{"a":1}') is True
    assert conn.enqueue('{"a":2}') is True
    assert conn.enqueue('{"a":3}') is False
    assert conn.overflowed is True
    assert conn.close_code == 1013


@requires_daemon
@requires_sqlite_vec
def test_daemon_startup_syncs_tree_graph_and_reports_release_version(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    from fastapi.testclient import TestClient  # type: ignore[import-not-found]

    from buddhi import __version__
    from buddhi.daemon.server import create_app
    from buddhi.graph.model import CodeGraph, GraphNode
    from buddhi.persist.sqlite_writer import write_sqlite

    graph_db = tmp_git_workspace / ".buddhi" / "graphs" / "tree-graph.db"
    graph_db.parent.mkdir(parents=True, exist_ok=True)
    cg = CodeGraph()
    cg.add_node(
        GraphNode(
            id="file:target.py",
            kind="file",
            name="target.py",
            qualified_name="target.py",
            file_path="target.py",
            start_line=1,
        )
    )
    write_sqlite(cg, graph_db, root_path=str(tmp_git_workspace))

    app = create_app(
        tmp_git_workspace,
        db=daemon_core_db,
        adapter=MockLiteRTAdapter(),
        write_descriptor=False,
    )
    assert app.version == __version__
    assert "phase" not in app.version

    with TestClient(app) as client:
        row = daemon_core_db.conn.execute(
            "SELECT id FROM graph_nodes WHERE id = ?", ("file:target.py",)
        ).fetchone()
        assert row is not None

        resp = client.post(
            "/rpc",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert resp.status_code == 200
        info = resp.json()["result"]["serverInfo"]
        assert info["version"] == __version__
        assert "phase" not in info["version"]


def test_daemon_cli_cleans_stale_descriptor(tmp_path: Path) -> None:
    buddhi_dir = tmp_path / ".buddhi"
    buddhi_dir.mkdir(parents=True)
    desc_path = buddhi_dir / "daemon.json"
    desc_path.write_text(
        json.dumps(
            {
                "pid": 99999999,
                "host": "127.0.0.1",
                "port": 7420,
                "workspace": str(tmp_path),
                "instance_id": "stale",
                "started_at": "2026-01-01T00:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )

    runner = CliRunner()
    res = runner.invoke(
        cli_app, ["daemon", "status", "--workspace", str(tmp_path), "--json"]
    )
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["running"] is False
    assert not desc_path.exists()
