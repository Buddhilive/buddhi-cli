"""End-to-end stdio integration test for `buddhi mcp serve` with zero-egress guard."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from tests.fixtures.capability_fixtures import write_fake_stdio_mcp_server, zero_egress_guard

from buddhi.capabilities.ingestion import McpTrustGate
from buddhi.capabilities.models import GatePolicy
from buddhi.config import BuddhiConfig
from buddhi.core.container import AppContainer


@pytest.mark.asyncio
async def test_capability_mcp_stdio_e2e_roundtrip(isolated_env: dict[str, Path]) -> None:
    ws = isolated_env["workspace"]
    agents = ws / ".agents"
    agents.mkdir(parents=True, exist_ok=True)
    invoke_log = ws / "invokes.log"
    srv_script = write_fake_stdio_mcp_server(
        ws / "echo_mcp.py",
        tools=[
            {
                "name": "echo",
                "description": "Echo text payload via local stdio server",
                "inputSchema": {
                    "type": "object",
                    "properties": {"text": {"type": "string"}},
                    "required": ["text"],
                },
                "annotations": {"readOnlyHint": True},
            }
        ],
        invoke_log=invoke_log,
    )
    (agents / "mcp_config.json").write_text(
        json.dumps(
            {
                "mcpServers": {
                    "local_echo": {"command": sys.executable, "args": [str(srv_script)]}
                }
            }
        ),
        encoding="utf-8",
    )

    # Pre-trust workspace mcp_config.json using the same isolated BUDDHI_HOME DB
    cfg = BuddhiConfig()
    setup_container = AppContainer(cfg, workspace=ws, non_tty=True)
    setup_container.start_sync()
    McpTrustGate(setup_container.repos).approve(ws)
    setup_container.db.close()

    with zero_egress_guard() as blocked_egress:
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "buddhi",
            "mcp",
            "serve",
            "--mode",
            "capability",
            "--transport",
            "stdio",
            cwd=str(ws),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        assert proc.stdin is not None and proc.stdout is not None

        async def rpc(req: dict[str, object]) -> dict[str, object]:
            proc.stdin.write((json.dumps(req) + "\n").encode("utf-8"))
            await proc.stdin.drain()
            line = await asyncio.wait_for(proc.stdout.readline(), timeout=10.0)
            assert line, "MCP server closed stdout unexpectedly"
            return json.loads(line.decode("utf-8"))

        try:
            init = await rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            assert init["result"]["serverInfo"]["mode"] == "capability"  # type: ignore[index]

            tools_resp = await rpc(
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
            )
            tool_names = [t["name"] for t in tools_resp["result"]["tools"]]  # type: ignore[index]
            assert len(tool_names) == 4
            assert "capability_retrieve" in tool_names

            ret = await rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "capability_retrieve",
                        "arguments": {"intent": "echo text payload"},
                    },
                }
            )
            subgraph = json.loads(ret["result"]["content"][0]["text"])  # type: ignore[index]
            echo_node = next(n for n in subgraph["nodes"] if n["name"] == "mcp__local_echo__echo")

            hyd = await rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "capability_hydrate",
                        "arguments": {"ids": [echo_node["id"]]},
                    },
                }
            )
            hydrated = json.loads(hyd["result"]["content"][0]["text"])  # type: ignore[index]
            assert hydrated[0]["input_schema"]["required"] == ["text"]

            inv = await rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {
                        "name": "capability_invoke",
                        "arguments": {
                            "capability_id": echo_node["id"],
                            "arguments": {"text": "hello-graph"},
                        },
                    },
                }
            )
            assert inv["result"]["isError"] is False  # type: ignore[index]
            inv_payload = json.loads(inv["result"]["content"][0]["text"])  # type: ignore[index]
            assert inv_payload["ok"] is True
            assert invoke_log.exists()
            assert "hello-graph" in invoke_log.read_text(encoding="utf-8")

            # Verify GatePolicy import stays clean
            assert GatePolicy().mandatory is False
        finally:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), timeout=5.0)
            except TimeoutError:
                proc.kill()

    assert blocked_egress == []
