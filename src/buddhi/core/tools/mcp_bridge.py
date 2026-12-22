"""Local stdio MCP tool bridge discovering and invoking `.agents/mcp_config.json` tools."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

from buddhi.agents_loader.discovery import discover_agents_assets
from buddhi.agents_loader.mcp_config import McpServerSpec

MAX_FRAME_BYTES = 1024 * 1024


_ALLOWED_ENV_KEYS = frozenset(
    {
        "PATH",
        "HOME",
        "USERPROFILE",
        "SYSTEMROOT",
        "COMSPEC",
        "TEMP",
        "TMP",
        "PATHEXT",
        "LANG",
        "WINDIR",
        "SYSTEMDRIVE",
    }
)
_DENIED_EXTRA_PREFIXES = ("BUDDHI_", "DYLD_")
_DENIED_EXTRA_KEYS = frozenset(
    {
        "LD_PRELOAD",
        "LD_LIBRARY_PATH",
        "PYTHONPATH",
        "PYTHONSTARTUP",
        "NODE_OPTIONS",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "NO_PROXY",
    }
)


def _sanitized_env(extra: dict[str, str]) -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in _ALLOWED_ENV_KEYS or k.upper().startswith("LC_")
    }
    for k, v in extra.items():
        ku = k.upper()
        if (
            ku in _DENIED_EXTRA_KEYS
            or ku.startswith(_DENIED_EXTRA_PREFIXES)
            or ku.endswith("_PROXY")
        ):
            continue
        env[k] = v
    env.setdefault("HF_HUB_OFFLINE", "1")
    return env


class McpToolBridge:
    """Invokes local stdio MCP servers using newline-delimited JSON-RPC 2.0."""

    def __init__(self, workspace: Path, *, timeout_s: float = 15.0) -> None:
        self.workspace = workspace.resolve()
        self.timeout_s = timeout_s

    def configured_servers(self, workspace: Path | None = None) -> dict[str, McpServerSpec]:
        assets = discover_agents_assets(workspace or self.workspace)
        return dict(assets.mcp_servers)

    async def _rpc_exchange(
        self,
        server: McpServerSpec,
        requests: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        proc = await asyncio.create_subprocess_exec(
            server.command,
            *server.args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            cwd=str(self.workspace),
            env=_sanitized_env(server.env),
            limit=MAX_FRAME_BYTES,
        )
        assert proc.stdin is not None and proc.stdout is not None
        responses: list[dict[str, Any]] = []
        try:
            for req in requests:
                payload = (json.dumps(req) + "\n").encode("utf-8")
                if len(payload) > MAX_FRAME_BYTES:
                    raise ValueError("MCP request exceeds 1 MiB frame cap")
                proc.stdin.write(payload)
                await proc.stdin.drain()
                try:
                    line = await asyncio.wait_for(proc.stdout.readline(), timeout=self.timeout_s)
                except ValueError as exc:
                    raise ValueError("MCP response exceeds 1 MiB frame cap") from exc
                if not line:
                    break
                if len(line) > MAX_FRAME_BYTES:
                    raise ValueError("MCP response exceeds 1 MiB frame cap")
                responses.append(json.loads(line.decode("utf-8")))
        finally:
            try:
                proc.stdin.close()
            except Exception:
                pass
            if proc.returncode is None:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=2.0)
                except TimeoutError:
                    proc.kill()
        return responses

    async def list_server_tools(self, server: McpServerSpec) -> list[dict[str, Any]]:
        responses = await self._rpc_exchange(
            server,
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2024-11-05",
                        "clientInfo": {"name": "buddhi", "version": "2.0.0"},
                    },
                },
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            ],
        )
        if len(responses) < 2:
            raise RuntimeError(
                f"MCP server '{server.name}' closed before returning tools/list"
            )
        reply = responses[1]
        if "error" in reply and reply["error"] is not None:
            raise RuntimeError(f"MCP server '{server.name}' tools/list error: {reply['error']}")
        result = reply.get("result") or {}
        tools = result.get("tools") or []
        return tools if isinstance(tools, list) else []

    async def call_tool(
        self,
        server_name: str,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        workspace: Path | None = None,
    ) -> dict[str, Any]:
        servers = self.configured_servers(workspace)
        server = servers.get(server_name)
        if server is None:
            return {"error": f"Unknown MCP server: {server_name}"}
        try:
            responses = await self._rpc_exchange(
                server,
                [
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {
                            "protocolVersion": "2024-11-05",
                            "clientInfo": {"name": "buddhi", "version": "2.0.0"},
                        },
                    },
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": tool_name, "arguments": arguments},
                    },
                ],
            )
            if len(responses) < 2:
                return {"error": f"MCP server '{server_name}' closed before replying."}
            reply = responses[1]
            if "error" in reply and reply["error"] is not None:
                return {"error": str(reply["error"])}
            result = reply.get("result")
            return result if isinstance(result, dict) else {"result": result}
        except Exception as exc:
            return {"error": f"MCP tool '{server_name}.{tool_name}' failed: {exc}"}

    @staticmethod
    def parse_mcp_tool_name(full_name: str) -> tuple[str, str] | None:
        if not full_name.startswith("mcp__"):
            return None
        parts = full_name.split("__", 2)
        if len(parts) != 3 or not parts[1] or not parts[2]:
            return None
        return parts[1], parts[2]
