"""Contract tests for MCP capability meta-tools, list_changed promotion, and loopback HTTP/SSE."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from buddhi.app_server.protocol import RpcRequest
from buddhi.capabilities.models import DbCapabilityInput, GatePolicy
from buddhi.config import BuddhiConfig
from buddhi.core.container import AppContainer
from buddhi.mcp_server.capability_tools import CAPABILITY_META_TOOLS
from buddhi.mcp_server.http_transport import create_mcp_http_app
from buddhi.mcp_server.server import create_mcp_dispatcher
from buddhi.runtime.tokenizer import estimate_tokens


def test_constant_meta_tools_under_1000_tokens() -> None:
    assert len(CAPABILITY_META_TOOLS) == 4
    tokens = estimate_tokens(json.dumps(CAPABILITY_META_TOOLS))
    assert tokens < 1000


@pytest.mark.asyncio
async def test_mcp_capability_mode_and_list_changed_promotion(
    isolated_env: dict[str, Path],
) -> None:
    ws = isolated_env["workspace"]
    cfg = BuddhiConfig()
    container = AppContainer(cfg, workspace=ws, non_tty=True)
    container.start_sync()
    notifications: list[str] = []

    async def capture(notif) -> None:  # type: ignore[no-untyped-def]
        notifications.append(notif.method)

    try:
        tool = container.capabilities.upsert_db_capability(
            DbCapabilityInput(
                kind="tool",
                name="mcp__demo__ping",
                summary_tier1="Ping demo server",
                input_schema={"type": "object", "properties": {"msg": {"type": "string"}}},
                gate_policy=GatePolicy(required_phases=["plan"]),
            )
        )
        dispatcher = create_mcp_dispatcher(
            container,
            mode="capability",
            promote_tools=True,
            session_id="contract-s1",
            notify_cb=capture,
        )
        init = await dispatcher.dispatch(RpcRequest(id=1, method="initialize", params={}))
        assert init.result["capabilities"]["tools"]["listChanged"] is True

        listed_before = await dispatcher.dispatch(RpcRequest(id=2, method="tools/list", params={}))
        names_before = [t["name"] for t in listed_before.result["tools"]]
        assert names_before == [
            "capability_retrieve",
            "capability_hydrate",
            "capability_invoke",
            "capability_state",
        ]

        # Hydrating a tool promotes it and emits notifications/tools/list_changed
        await dispatcher.dispatch(
            RpcRequest(
                id=3,
                method="tools/call",
                params={"name": "capability_hydrate", "arguments": {"ids": [tool.id]}},
            )
        )
        assert "notifications/tools/list_changed" in notifications
        listed_after = await dispatcher.dispatch(RpcRequest(id=4, method="tools/list", params={}))
        assert "mcp__demo__ping" in [t["name"] for t in listed_after.result["tools"]]

        # Phase change evicts phase-gated promoted tool
        notifications.clear()
        await dispatcher.dispatch(
            RpcRequest(
                id=5,
                method="tools/call",
                params={"name": "capability_state", "arguments": {"phase": "verify"}},
            )
        )
        assert "notifications/tools/list_changed" in notifications
        listed_evicted = await dispatcher.dispatch(RpcRequest(id=6, method="tools/list", params={}))
        assert "mcp__demo__ping" not in [t["name"] for t in listed_evicted.result["tools"]]
    finally:
        container.db.close()


@pytest.mark.asyncio
async def test_loopback_http_transport_enforces_host_origin_bearer(
    isolated_env: dict[str, Path],
) -> None:
    ws = isolated_env["workspace"]
    cfg = BuddhiConfig()
    container = AppContainer(cfg, workspace=ws, non_tty=True)
    container.start_sync()
    try:
        with pytest.raises(ValueError, match="Non-loopback"):
            create_mcp_http_app(container, host="0.0.0.0", port=7421)

        app, auth = create_mcp_http_app(container, host="127.0.0.1", port=7421)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1:7421"
        ) as client:
            # testserver Host must be rejected in production mode
            r_bad_host = await client.post(
                "/mcp",
                headers={"Host": "evil.example", "Authorization": f"Bearer {auth.local_token}"},
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            assert r_bad_host.status_code == 403

            r_testserver = await client.post(
                "/mcp",
                headers={"Host": "testserver", "Authorization": f"Bearer {auth.local_token}"},
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            assert r_testserver.status_code == 403

            r_bad_origin = await client.post(
                "/mcp",
                headers={
                    "Host": "127.0.0.1:7421",
                    "Origin": "https://evil.example",
                    "Authorization": f"Bearer {auth.local_token}",
                },
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            assert r_bad_origin.status_code == 403

            r_unauth = await client.post(
                "/mcp",
                headers={"Host": "127.0.0.1:7421"},
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            assert r_unauth.status_code == 401

            r_ok = await client.post(
                "/mcp",
                headers={
                    "Host": "127.0.0.1:7421",
                    "Authorization": f"Bearer {auth.local_token}",
                },
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            assert r_ok.status_code == 200
            tools = r_ok.json()["result"]["tools"]
            assert len(tools) == 4
    finally:
        container.db.close()
