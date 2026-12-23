"""Tests for workspace-scoped stdio MCP proxy and idempotent Antigravity installer."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from buddhi.app_server.protocol import RpcRequest
from buddhi.mcp_server.proxy import (
    build_proxy_dispatcher,
    install_antigravity_mcp_config,
    workspace_session_id,
)


def test_workspace_session_id_is_deterministic_and_isolated(tmp_path: Path) -> None:
    ws_a = tmp_path / "project-a"
    ws_b = tmp_path / "project-b"
    ws_a.mkdir()
    ws_b.mkdir()

    sid_a1 = workspace_session_id(ws_a)
    sid_a2 = workspace_session_id(ws_a / "." )
    sid_b = workspace_session_id(ws_b)

    assert sid_a1 == sid_a2
    assert sid_a1 != sid_b
    assert sid_a1.startswith("ws-")


async def test_proxy_forwards_workspace_scoped_rpc_without_leaking_token(tmp_path: Path) -> None:
    captured: list[dict[str, object]] = []
    secret_token = "super-secret-local-token"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("authorization") == f"Bearer {secret_token}"
        body = json.loads(request.content.decode("utf-8"))
        captured.append(body)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"ok": True}})

    transport = httpx.MockTransport(handler)
    ws_a = tmp_path / "alpha"
    ws_b = tmp_path / "beta"
    ws_a.mkdir()
    ws_b.mkdir()

    disp_a = build_proxy_dispatcher(
        workspace=ws_a,
        base_url="http://127.0.0.1:7420",
        token=secret_token,
        transport=transport,
    )
    disp_b = build_proxy_dispatcher(
        workspace=ws_b,
        base_url="http://127.0.0.1:7420",
        token=secret_token,
        transport=transport,
    )

    res_a = await disp_a.dispatch(
        RpcRequest(
            id=1,
            method="tools/call",
            params={"name": "buddhi_status", "arguments": {}},
        )
    )
    res_b = await disp_b.dispatch(
        RpcRequest(
            id=2,
            method="tools/call",
            params={"name": "buddhi_status", "arguments": {}},
        )
    )

    assert secret_token not in json.dumps(res_a.to_wire())
    assert secret_token not in json.dumps(res_b.to_wire())
    assert len(captured) == 2
    p_a = captured[0]["params"]
    p_b = captured[1]["params"]
    assert isinstance(p_a, dict) and isinstance(p_b, dict)
    assert p_a["session_id"] != p_b["session_id"]
    assert p_a["workspace"] == str(ws_a.resolve())
    assert p_b["workspace"] == str(ws_b.resolve())


def test_install_antigravity_mcp_config_is_idempotent(tmp_path: Path) -> None:
    ws = tmp_path / "repo"
    ws.mkdir()

    first_path = install_antigravity_mcp_config(ws)
    second_path = install_antigravity_mcp_config(ws)
    assert first_path == second_path
    data = json.loads(first_path.read_text(encoding="utf-8"))
    assert list(data["mcpServers"].keys()) == ["buddhi"]
    entry = data["mcpServers"]["buddhi"]
    assert entry["command"] == "buddhi"
    assert entry["args"] == ["mcp", "serve", "--proxy", "--workspace", str(ws.resolve())]
