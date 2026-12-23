"""Tests for JSON-RPC 2.0 dispatcher drain mode, excluded cloud RPCs, and headless exec."""

from __future__ import annotations

from pathlib import Path

import pytest

from buddhi.app_server.dispatcher import RpcDispatcher
from buddhi.app_server.protocol import METHOD_NOT_FOUND, SERVICE_DRAINING, RpcRequest
from buddhi.config import BuddhiConfig
from buddhi.core.approvals import ApprovalService, RiskLevel
from buddhi.storage.db import DatabaseManager
from buddhi.storage.repositories import Repositories


async def test_dispatcher_blocks_excluded_cloud_methods_and_enforces_drain() -> None:
    dispatcher = RpcDispatcher(normal_pool_size=2, slow_pool_size=1)

    async def ok_handler(params: dict) -> dict:
        return {"ok": True}

    dispatcher.register("daemon.health", ok_handler)
    dispatcher.register("turn/start", ok_handler)

    # Cloud-only namespaces rejected with -32601
    resp_cloud = await dispatcher.dispatch(RpcRequest(id=1, method="provider/login/oauth"))
    assert resp_cloud.error is not None
    assert resp_cloud.error.code == METHOD_NOT_FOUND

    resp_oauth = await dispatcher.dispatch(RpcRequest(id=2, method="mcp/oauth/start"))
    assert resp_oauth.error is not None
    assert resp_oauth.error.code == METHOD_NOT_FOUND

    # Drain mode allows daemon.health, rejects turn/start with -32000 SERVICE_DRAINING
    dispatcher.set_draining(True)
    resp_health = await dispatcher.dispatch(RpcRequest(id=3, method="daemon.health"))
    assert resp_health.error is None
    assert resp_health.result == {"ok": True}

    resp_turn = await dispatcher.dispatch(RpcRequest(id=4, method="turn/start"))
    assert resp_turn.error is not None
    assert resp_turn.error.code == SERVICE_DRAINING
    assert resp_turn.error.data == {"reason": "SERVICE_DRAINING", "retryable": True}


async def test_approval_service_risk_tiers_and_non_tty_auto_deny(
    isolated_env: dict[str, Path],
) -> None:
    db = DatabaseManager(isolated_env["buddhi_home"] / "buddhi.db")
    db.initialize()
    try:
        repos = Repositories(db)
        svc = ApprovalService(repos, non_tty=True)
        ws = isolated_env["workspace"]
        assert (
            svc.classify_risk("read_file", {"path": str(ws / "README.md")}, ws)
            == RiskLevel.READ_ONLY
        )
        assert (
            svc.classify_risk("write_file", {"path": str(ws / ".agents" / "hooks.json")}, ws)
            == RiskLevel.HIGH_RISK
        )
        assert svc.classify_risk("shell", {"command": "rm -rf /"}, ws) == RiskLevel.HARD_DENY

        thread = repos.create_thread(title="non-tty")
        allowed, reason = await svc.request_approval(
            thread_id=thread.id,
            turn_id=None,
            call_id="c1",
            tool_name="write_file",
            args={"path": str(ws / "a.py")},
            workspace=ws,
        )
        assert allowed is False
        assert "non-TTY" in reason
    finally:
        db.close()


def test_config_rejects_non_loopback_host() -> None:
    with pytest.raises(ValueError, match="Non-loopback"):
        BuddhiConfig(daemon_host="0.0.0.0")
    with pytest.raises(ValueError, match="Non-loopback"):
        BuddhiConfig(litert_host="::")


def test_ws_concurrent_approval_respond_unblocks_turn(isolated_env: dict[str, Path]) -> None:
    import asyncio
    import json

    from fastapi.testclient import TestClient

    from buddhi.app_server.server import create_app
    from buddhi.core.container import AppContainer

    cfg = BuddhiConfig(
        buddhi_home=isolated_env["buddhi_home"],
        daemon_host="127.0.0.1",
        daemon_port=7420,
    )
    container = AppContainer(cfg, isolated_env["workspace"])
    app = create_app(container)

    approval_future: dict[str, asyncio.Future[str]] = {}
    turn_started = asyncio.Event()

    async def blocked_turn_start(params: dict) -> dict:
        fut: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        approval_future["f"] = fut
        turn_started.set()
        decision = await asyncio.wait_for(fut, timeout=2.0)
        return {"status": "completed", "decision": decision}

    async def handle_approval_respond(params: dict) -> dict:
        await asyncio.wait_for(turn_started.wait(), timeout=2.0)
        approval_future["f"].set_result(str(params["decision"]))
        return {"ok": True}

    container.dispatcher.register("turn/start", blocked_turn_start)
    container.dispatcher.register("approval/respond", handle_approval_respond)

    token = container.auth.local_token
    with (
        TestClient(app, base_url="http://127.0.0.1:7420") as client,
        client.websocket_connect(
            "/ws",
            subprotocols=["buddhi.rpc", f"buddhi.session.{token}"],
            headers={"host": "127.0.0.1:7420"},
        ) as ws,
    ):
        ws.send_text(
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "turn/start", "params": {}})
        )
        ws.send_text(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "approval/respond",
                    "params": {"decision": "approved_once"},
                }
            )
        )
        responses = {}
        for _ in range(2):
            msg = json.loads(ws.receive_text())
            responses[msg["id"]] = msg
        assert responses[2]["result"] == {"ok": True}
        assert responses[1]["result"] == {"status": "completed", "decision": "approved_once"}
