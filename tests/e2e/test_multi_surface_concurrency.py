"""E2E multi-surface concurrency & WAL safety test (Phase 5 / US3)."""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import sqlite3
import urllib.request
from pathlib import Path
from typing import Any

from conftest import (
    make_py_verify_cmd,
    requires_daemon,
    requires_sqlite_vec,
    run_live_daemon,
    seed_minimal_tree_graph_db,
)

from buddhi.core.graph_sync import sync_code_graph_to_core
from buddhi.daemon.litert_adapter import MockLiteRTAdapter
from buddhi.mcp.tools.delegate import delegate_task_dict
from buddhi.tui.ws_client import DaemonWSClient


def _patch_json(path: str, search: str, replace: str) -> str:
    return json.dumps(
        {"patches": [{"path": path, "search": search, "replace": replace}]}
    )


def _http_rpc(
    host: str, port: int, req_id: int, method: str, params: dict[str, Any] | None = None
) -> dict[str, Any]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    body = json.dumps(
        {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    ).encode("utf-8")
    req = urllib.request.Request(
        f"http://{host}:{port}/rpc",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener.open(req, timeout=15.0) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        assert isinstance(data, dict)
        return data


@requires_daemon
@requires_sqlite_vec
def test_multi_surface_live_daemon_concurrency_and_wal_safety(
    tmp_git_workspace: Path,
) -> None:
    import websockets  # type: ignore[import-not-found]

    from buddhi.daemon.server import daemon_descriptor_path

    seed_minimal_tree_graph_db(tmp_git_workspace)
    adapter = MockLiteRTAdapter(
        responses=[_patch_json("target.py", "VALUE = 1", "VALUE = 88")]
    )
    verify_cmd = make_py_verify_cmd(
        "from pathlib import Path; import time; time.sleep(0.2); "
        "assert 'VALUE = 88' in Path('target.py').read_text(encoding='utf-8')"
    )

    tui_phases: list[str] = []
    web_phases: list[str] = []
    desktop_phases: list[str] = []
    errors: list[BaseException] = []
    delegation_result: dict[str, Any] = {}

    async def _run_concurrent_scenario(host: str, port: int) -> None:
        ws_url = f"ws://{host}:{port}/ws"
        all_done = asyncio.Event()
        stop_readers = asyncio.Event()

        def _on_tui_notif(method: str, params: dict[str, Any]) -> None:
            if method == "task.stream" and isinstance(params.get("phase"), str):
                tui_phases.append(params["phase"])

        tui_client = DaemonWSClient(host=host, port=port, on_notification=_on_tui_notif)
        await tui_client.start()
        for _ in range(100):
            if tui_client.state == "connected":
                break
            await asyncio.sleep(0.02)
        assert tui_client.state == "connected"

        async def _raw_ws_listener(
            target_phases: list[str], ready: asyncio.Event
        ) -> None:
            async with websockets.connect(ws_url) as ws:
                ready.set()
                while not stop_readers.is_set():
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=0.1)
                    except asyncio.TimeoutError:
                        continue
                    msg = json.loads(raw)
                    if msg.get("method") == "task.stream":
                        phase = msg.get("params", {}).get("phase")
                        if isinstance(phase, str):
                            target_phases.append(phase)

        web_ready = asyncio.Event()
        desktop_ready = asyncio.Event()
        web_task = asyncio.create_task(_raw_ws_listener(web_phases, web_ready))
        desktop_task = asyncio.create_task(
            _raw_ws_listener(desktop_phases, desktop_ready)
        )
        await asyncio.wait_for(web_ready.wait(), timeout=5.0)
        await asyncio.wait_for(desktop_ready.wait(), timeout=5.0)

        def _delegate_via_mcp_http() -> dict[str, Any]:
            # force_in_process=False, adapter=None resolves .buddhi/daemon.json and hits /rpc.
            return delegate_task_dict(
                goal="Set VALUE to 88",
                verify_cmd=verify_cmd,
                target_files=["target.py"],
                max_attempts=2,
                parent_source="antigravity_mcp",
                root_path=tmp_git_workspace,
                force_in_process=False,
            )

        def _run_graph_sync() -> None:
            sync_code_graph_to_core(tmp_git_workspace, include_capabilities=False)

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            f_delegate = pool.submit(_delegate_via_mcp_http)
            f_sync = pool.submit(_run_graph_sync)
            f_health = pool.submit(_http_rpc, host, port, 10, "daemon.health")
            f_graph = pool.submit(
                _http_rpc, host, port, 11, "graph.query", {"query": "target"}
            )
            f_mem = pool.submit(
                _http_rpc, host, port, 12, "memory.search", {"query": "VALUE"}
            )
            f_sess = pool.submit(_http_rpc, host, port, 13, "session.create")

            for fut in (f_delegate, f_sync, f_health, f_graph, f_mem, f_sess):
                try:
                    res = fut.result(timeout=30.0)
                    if fut is f_delegate:
                        assert isinstance(res, dict)
                        delegation_result.update(res)
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

        # Allow brief fan-out flush to all WS listeners.
        await asyncio.sleep(0.25)
        stop_readers.set()
        all_done.set()
        await asyncio.gather(web_task, desktop_task, return_exceptions=True)
        await tui_client.close()

    with run_live_daemon(tmp_git_workspace, adapter=adapter) as (host, port):
        asyncio.run(_run_concurrent_scenario(host, port))

    assert not errors, f"Concurrent surface errors: {errors!r}"
    assert delegation_result.get("status") == "passed", delegation_result
    task_id = str(delegation_result["task_id"])

    for label, phases in (
        ("tui", tui_phases),
        ("web-ui", web_phases),
        ("desktop", desktop_phases),
    ):
        for expected in ("context", "reason", "tool", "verify"):
            assert expected in phases, f"{label} missing phase {expected!r}: {phases}"

    # Verify clean descriptor removal and persisted task_runs row (no SQLITE_BUSY).
    assert not daemon_descriptor_path(tmp_git_workspace).exists()
    core_db_path = tmp_git_workspace / ".buddhi" / "core.db"
    conn = sqlite3.connect(str(core_db_path))
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT status, attempts, parent_source FROM task_runs WHERE id = ?",
            (task_id,),
        ).fetchone()
    finally:
        conn.close()
    assert row is not None
    assert str(row["status"]) == "passed"
    assert int(row["attempts"]) == 1
    assert str(row["parent_source"]) == "antigravity_mcp"
