"""Integration tests covering High Priority DeepCode parity fixes."""

from __future__ import annotations

import asyncio
import importlib
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from buddhi.app_server.handlers.core import register_core_handlers
from buddhi.app_server.protocol import RpcRequest
from buddhi.config import BuddhiConfig
from buddhi.core.approvals import RiskLevel, args_digest
from buddhi.core.container import AppContainer
from buddhi.core.tools.mcp_bridge import McpToolBridge
from buddhi.core.tools.registry import execute_tool
from buddhi.runtime.litert_client import LiteRTClient
from buddhi.service.installers import render_windows_task_xml
from buddhi.tui.app import BuddhiTuiApp


def _mock_sse_transport(chunks: list[str], delay_s: float = 0.0) -> httpx.MockTransport:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gemma-4-E4B-it"}]})
        if delay_s > 0:
            await asyncio.sleep(delay_s)
        lines = []
        for ch in chunks:
            payload = {"choices": [{"delta": {"content": ch}, "finish_reason": None}]}
            lines.append(f"data: {json.dumps(payload)}\n\n")
        lines.append("data: [DONE]\n\n")
        return httpx.Response(
            200,
            content="".join(lines).encode("utf-8"),
            headers={"content-type": "text/event-stream"},
        )

    return httpx.MockTransport(handler)


def test_module_entrypoint_and_windows_xml_encoding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BUDDHI_HOME", str(tmp_path / ".buddhi"))
    mod = importlib.import_module("buddhi.__main__")
    assert hasattr(mod, "main")
    cfg = BuddhiConfig()
    xml = render_windows_task_xml(cfg)
    assert 'encoding="UTF-8"' in xml
    assert "-m buddhi serve" in xml


@pytest.mark.asyncio
async def test_approval_relative_path_binding_and_terminal_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BUDDHI_HOME", str(tmp_path / ".buddhi"))
    ws = tmp_path / "workspace"
    ws.mkdir()
    (ws / "README.md").write_text("hello", encoding="utf-8")

    cfg = BuddhiConfig()
    container = AppContainer(cfg, workspace=ws, non_tty=False)
    container.start_sync()
    register_core_handlers(container)

    # Relative path inside workspace must classify as READ_ONLY even when cwd != workspace
    risk = container.approvals.classify_risk("read_file", {"path": "README.md"}, ws)
    assert risk == RiskLevel.READ_ONLY

    # Approval binding rejects mismatched args_hash and accepts exact binding
    proj = container.repos.upsert_project(str(ws))
    thread = container.repos.create_thread(project_id=proj.id, title="bind-test")
    turn = container.repos.create_turn(thread.id, "write out.txt")
    args = {"path": "out.txt", "content": "x"}
    expected_hash = args_digest(args)

    captured_events: list[dict[str, Any]] = []

    async def _cap(method: str, params: dict[str, Any]) -> None:
        captured_events.append({"method": method, "params": params})

    container.event_bus.register_broadcaster(_cap)

    req_task = asyncio.create_task(
        container.approvals.request_approval(
            thread_id=thread.id,
            turn_id=turn.id,
            call_id="call_1",
            tool_name="write_file",
            args=args,
            workspace=ws,
            timeout_s=5.0,
        )
    )
    await asyncio.sleep(0.05)
    req_ev = next(e for e in captured_events if e["method"] == "approval.requested")
    approval_id = req_ev["params"]["approval_id"]

    with pytest.raises(ValueError, match="args_hash"):
        await container.approvals.respond(
            approval_id, "approved_once", turn_id=turn.id, call_id="call_1", args_hash="wrong"
        )

    await container.approvals.respond(
        approval_id,
        "approved_once",
        turn_id=turn.id,
        call_id="call_1",
        args_hash=expected_hash,
    )
    allowed, _ = await req_task
    assert allowed is True

    # terminal/exec RPC handler enforces ApprovalService (auto-denied in non_tty mode)
    container.approvals.non_tty = True
    resp = await container.dispatcher.dispatch(
        RpcRequest(id=1, method="terminal/exec", params={"command": "echo hi"})
    )
    assert resp.error is not None
    assert "denied" in resp.error.message.lower()
    await container.drain_and_shutdown()


@pytest.mark.asyncio
async def test_live_streaming_deltas_and_turn_interrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BUDDHI_HOME", str(tmp_path / ".buddhi"))
    ws = tmp_path / "ws"
    ws.mkdir()
    cfg = BuddhiConfig()
    container = AppContainer(cfg, workspace=ws, non_tty=True)
    container.start_sync()
    register_core_handlers(container)

    # Replace client with mock SSE transport and bypass external litert-lm binary spawn
    container.runner.litert_client = LiteRTClient(
        "http://127.0.0.1:8080",
        transport=_mock_sse_transport(["Hello", " ", "world"], delay_s=0.01),
    )
    container.runner._ensure_runtime = None

    deltas: list[str] = []

    async def _cap(method: str, params: dict[str, Any]) -> None:
        if method == "item.delta":
            deltas.append(str(params["delta"]))

    container.event_bus.register_broadcaster(_cap)
    proj = container.repos.upsert_project(str(ws))
    thread = container.repos.create_thread(project_id=proj.id, title="stream-test")

    outcome = await container.runner.run_turn(thread_id=thread.id, prompt="Hi", workspace=ws)
    assert outcome["status"] == "passed"
    assert outcome["final_text"] == "Hello world"
    assert deltas == ["Hello", " ", "world"]

    # Verify turn/interrupt RPC handler is registered
    int_resp = await container.dispatcher.dispatch(
        RpcRequest(id=2, method="turn/interrupt", params={"turn_id": "trn_missing"})
    )
    assert int_resp.error is None
    assert int_resp.result == {"turn_id": "trn_missing", "interrupted": False}
    await container.drain_and_shutdown()


@pytest.mark.asyncio
async def test_paper2code_real_stages_and_prompt_automation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BUDDHI_HOME", str(tmp_path / ".buddhi"))
    ws = tmp_path / "ws"
    ws.mkdir()
    cfg = BuddhiConfig()
    container = AppContainer(cfg, workspace=ws, non_tty=True)
    container.start_sync()
    container.runner.litert_client = LiteRTClient(
        "http://127.0.0.1:8080",
        transport=_mock_sse_transport(["Stage completed OK."]),
    )
    container.runner._ensure_runtime = None

    proj = container.repos.upsert_project(str(ws))
    run = await container.workflows.start_paper2code(
        title="Attention Paper",
        input_spec={"summary": "Transformer architecture"},
        project_id=proj.id,
        dry_run=False,
    )
    assert run.status == "completed"
    stages = container.repos.list_workflow_stages(run.id)
    assert len(stages) == 5
    assert all(s["status"] == "completed" for s in stages)
    assert stages[0]["output"]["final_text"] == "Stage completed OK."

    # Prompt automation invokes AgentRunner and records real summary
    auto = container.repos.create_automation(
        project_id=proj.id,
        name="Daily Check",
        schedule_kind="interval",
        schedule_expr="60",
        target_kind="prompt",
        target_payload={"prompt": "Summarize status"},
    )
    trigger_res = await container._on_automation_trigger(auto)
    assert trigger_res["status"] == "passed"
    assert trigger_res["summary"] == "Stage completed OK."
    assert trigger_res["thread_id"]
    await container.drain_and_shutdown()


@pytest.mark.asyncio
async def test_mcp_tool_bridge_stdio_roundtrip(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    (ws / ".agents").mkdir(parents=True)
    server_script = tmp_path / "echo_mcp.py"
    server_script.write_text(
        "import json, sys\n"
        "for line in sys.stdin:\n"
        "    req = json.loads(line)\n"
        "    m = req.get('method')\n"
        "    if m == 'initialize':\n"
        "        res = {'protocolVersion': '2024-11-05'}\n"
        "    elif m == 'tools/list':\n"
        "        res = {'tools': [{'name': 'ping', 'description': 'Ping tool'}]}\n"
        "    elif m == 'tools/call':\n"
        "        res = {'echo': req['params']['arguments']}\n"
        "    else:\n"
        "        res = {}\n"
        "    reply = {'jsonrpc': '2.0', 'id': req['id'], 'result': res}\n"
        "    sys.stdout.write(json.dumps(reply) + '\\n')\n"
        "    sys.stdout.flush()\n",
        encoding="utf-8",
    )
    (ws / ".agents" / "mcp_config.json").write_text(
        json.dumps(
            {
                "mcpServers": {
                    "echo": {"command": sys.executable, "args": [str(server_script)]},
                }
            }
        ),
        encoding="utf-8",
    )

    bridge = McpToolBridge(ws)
    servers = bridge.configured_servers()
    assert "echo" in servers
    tools = await bridge.list_server_tools(servers["echo"])
    assert tools[0]["name"] == "ping"

    result = await execute_tool("mcp__echo__ping", {"msg": "ok"}, ws, mcp_bridge=bridge)
    assert result == {"echo": {"msg": "ok"}}


@pytest.mark.asyncio
async def test_tui_wires_prompts_and_slash_commands_to_rpc() -> None:
    calls: list[tuple[str, dict[str, Any]]] = []

    class FakeBridge:
        connected = True
        on_event = None

        async def connect(self) -> bool:
            return True

        async def close(self) -> None:
            return None

        async def call(
            self,
            method: str,
            params: dict[str, Any] | None = None,
            *,
            timeout_s: float = 30.0,
        ) -> Any:
            calls.append((method, params or {}))
            if method == "thread/create":
                return {"id": "thr_tui_1"}
            if method == "turn/start":
                return {"turn_id": "trn_1", "status": "passed", "final_text": "Done from daemon"}
            if method == "thread/goal/set":
                return {"id": "gol_1", "state": "pending"}
            return {}

    app = BuddhiTuiApp(bridge=FakeBridge())  # type: ignore[arg-type]
    async with app.run_test() as pilot:
        composer = app.query_one("#composer")
        composer.value = "Explain this repo"  # type: ignore[attr-defined]
        await pilot.press("enter")
        await pilot.pause()

        composer.value = "/goal Pass all tests"  # type: ignore[attr-defined]
        await pilot.press("enter")
        await pilot.pause()

    methods = [m for m, _ in calls]
    assert "thread/create" in methods
    assert "turn/start" in methods
    assert "thread/goal/set" in methods
