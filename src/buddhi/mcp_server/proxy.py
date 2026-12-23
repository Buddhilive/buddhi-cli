"""Project-isolated stdio MCP proxy to the shared loopback Buddhi daemon."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import httpx

from buddhi.app_server.dispatcher import RpcDispatcher
from buddhi.app_server.stdio import serve_stdio
from buddhi.config import BuddhiConfig
from buddhi.service.lifecycle import ensure_daemon

MCP_PROTOCOL_VERSION = "2024-11-05"


def workspace_session_id(workspace: Path) -> str:
    """Derive a deterministic, isolated session ID from the resolved workspace path."""
    resolved = str(workspace.expanduser().resolve()).lower()
    digest = hashlib.sha1(resolved.encode("utf-8"), usedforsecurity=False).hexdigest()[:16]
    return f"ws-{digest}"


def build_proxy_dispatcher(
    *,
    workspace: Path,
    base_url: str,
    token: str | None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> RpcDispatcher:
    """Create a JSON-RPC dispatcher that proxies MCP calls to the shared Buddhi daemon."""
    resolved_ws = workspace.expanduser().resolve()
    session_id = workspace_session_id(resolved_ws)
    dispatcher = RpcDispatcher()
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    async def _daemon_rpc(method: str, params: dict[str, Any]) -> Any:
        scoped = dict(params)
        scoped.setdefault("workspace", str(resolved_ws))
        scoped.setdefault("session_id", session_id)
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": scoped}
        async with httpx.AsyncClient(
            base_url=base_url, headers=headers, transport=transport, timeout=30.0
        ) as client:
            resp = await client.post("/rpc", json=payload)
            resp.raise_for_status()
            data = resp.json()
        if data.get("error"):
            err = data["error"]
            raise RuntimeError(f"Daemon RPC error {err.get('code')}: {err.get('message')}")
        return data.get("result")

    async def mcp_initialize(params: dict[str, Any]) -> dict[str, Any]:
        return {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {
                "name": "buddhi-mcp-proxy",
                "version": "2.0.0",
                "sessionId": session_id,
            },
        }

    async def mcp_initialized(params: dict[str, Any]) -> dict[str, Any]:
        return {}

    async def mcp_ping(params: dict[str, Any]) -> dict[str, Any]:
        return {}

    async def mcp_tools_list(params: dict[str, Any]) -> dict[str, Any]:
        return {
            "tools": [
                {
                    "name": "buddhi_status",
                    "description": "Report shared Buddhi daemon and workspace session status.",
                    "inputSchema": {"type": "object", "properties": {}},
                },
                {
                    "name": "buddhi_prompt",
                    "description": "Run a prompt in this workspace's isolated daemon session.",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"prompt": {"type": "string"}},
                        "required": ["prompt"],
                    },
                },
            ]
        }

    async def mcp_tools_call(params: dict[str, Any]) -> dict[str, Any]:
        name = str(params.get("name") or "")
        args = dict(params.get("arguments") or {})
        if name == "buddhi_status":
            result = await _daemon_rpc("daemon/status", {})
        elif name == "buddhi_prompt":
            result = await _daemon_rpc("turn/start", {"prompt": str(args.get("prompt") or "")})
        else:
            result = await _daemon_rpc(f"tool/{name}", args)
        return {
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
            "isError": False,
        }

    dispatcher.register("initialize", mcp_initialize)
    dispatcher.register("notifications/initialized", mcp_initialized)
    dispatcher.register("ping", mcp_ping)
    dispatcher.register("tools/list", mcp_tools_list)
    dispatcher.register("tools/call", mcp_tools_call)
    return dispatcher


async def run_mcp_proxy_stdio(cfg: BuddhiConfig, *, workspace: Path) -> None:
    """Ensure the shared daemon is running, then serve workspace-scoped MCP over stdio."""
    handle = ensure_daemon(cfg, timeout_s=20.0)
    dispatcher = build_proxy_dispatcher(
        workspace=workspace,
        base_url=handle.base_url,
        token=handle.token,
    )
    await serve_stdio(dispatcher)


def install_antigravity_mcp_config(
    workspace: Path,
    *,
    server_name: str = "buddhi",
    command: str = "buddhi",
) -> Path:
    """Idempotently register a workspace-isolated stdio MCP proxy in `.agents/mcp_config.json`."""
    resolved_ws = workspace.expanduser().resolve()
    config_path = resolved_ws / ".agents" / "mcp_config.json"
    config_path.parent.mkdir(parents=True, exist_ok=True)

    data: dict[str, Any] = {}
    if config_path.exists():
        try:
            loaded = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except json.JSONDecodeError:
            data = {}

    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers

    servers[server_name] = {
        "command": command,
        "args": ["mcp", "serve", "--proxy", "--workspace", str(resolved_ws)],
        "env": {},
    }
    config_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return config_path
