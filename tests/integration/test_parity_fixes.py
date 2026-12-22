"""Regression tests for P0/P1/P2 DeepCode parity fixes (Phases A–E)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from buddhi.app_server.handlers.core import register_core_handlers
from buddhi.app_server.protocol import RpcRequest
from buddhi.app_server.ws_hub import WebSocketHub
from buddhi.cli.app import app as cli_app
from buddhi.config import BuddhiConfig
from buddhi.core.approvals import args_digest
from buddhi.core.container import AppContainer
from buddhi.core.goal_engine import GoalEngine, GoalVerdictInput
from buddhi.mcp_server.server import create_mcp_dispatcher
from buddhi.service.installers import get_service_manager


@pytest.mark.asyncio
async def test_approval_binding_enforced_and_valid_decisions_only(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setenv("BUDDHI_HOME", str(tmp_path / "home"))
    cfg = BuddhiConfig()
    container = AppContainer(cfg, workspace=tmp_path, non_tty=False)
    container.start_sync()
    try:
        proj = container.repos.upsert_project(str(tmp_path))
        thread = container.repos.create_thread(project_id=proj.id, title="Approval test")
        turn = container.repos.create_turn(thread.id, "write a.txt")
        args = {"path": "a.txt", "content": "hi"}
        req_task = asyncio.create_task(
            container.approvals.request_approval(
                thread_id=thread.id,
                turn_id=turn.id,
                call_id="call-1",
                tool_name="write_file",
                args=args,
                workspace=tmp_path,
                timeout_s=5.0,
            )
        )
        await asyncio.sleep(0.05)
        pending = container.repos.list_approvals(pending_only=True)
        assert len(pending) == 1
        appr = pending[0]

        with pytest.raises(ValueError, match="Invalid approval decision"):
            await container.approvals.respond(appr.id, "allow_once")

        with pytest.raises(ValueError, match="Approval binding mismatch"):
            await container.approvals.respond(appr.id, "approved_once")

        await container.approvals.respond(
            appr.id,
            "approved_once",
            turn_id=turn.id,
            call_id="call-1",
            args_hash=args_digest(args),
        )
        allowed, reason = await req_task
        assert allowed is True
        assert reason == "approved_once"
    finally:
        await container.drain_and_shutdown()


@pytest.mark.asyncio
async def test_shutdown_rpc_invokes_server_exit_callback(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setenv("BUDDHI_HOME", str(tmp_path / "home"))
    cfg = BuddhiConfig()
    container = AppContainer(cfg, workspace=tmp_path, non_tty=True)
    container.start_sync()
    register_core_handlers(container)
    exited = asyncio.Event()
    container.request_shutdown = exited.set
    try:
        resp = await container.dispatcher.dispatch(RpcRequest(id=1, method="shutdown", params={}))
        assert resp.result == {"status": "draining"}
        assert container.dispatcher.draining is True
        await asyncio.wait_for(exited.wait(), timeout=1.0)
    finally:
        await container.drain_and_shutdown()


@pytest.mark.asyncio
async def test_mcp_server_exposes_tools_list_and_call(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setenv("BUDDHI_HOME", str(tmp_path / "home"))
    (tmp_path / "hello.txt").write_text("buddhi-mcp-ok", encoding="utf-8")
    cfg = BuddhiConfig()
    container = AppContainer(cfg, workspace=tmp_path, non_tty=True)
    container.start_sync()
    dispatcher = create_mcp_dispatcher(container)
    try:
        init_resp = await dispatcher.dispatch(RpcRequest(id=1, method="initialize", params={}))
        assert init_resp.result is not None
        assert "tools" in init_resp.result["capabilities"]

        list_resp = await dispatcher.dispatch(RpcRequest(id=2, method="tools/list", params={}))
        assert list_resp.result is not None
        tool_names = {t["name"] for t in list_resp.result["tools"]}
        expected_tools = {
            "buddhi_exec",
            "buddhi_goal",
            "buddhi_read_file",
            "buddhi_list_skills",
        }
        assert expected_tools <= tool_names

        call_resp = await dispatcher.dispatch(
            RpcRequest(
                id=3,
                method="tools/call",
                params={"name": "buddhi_read_file", "arguments": {"path": "hello.txt"}},
            )
        )
        assert call_resp.result is not None
        assert call_resp.result["isError"] is False
        assert "buddhi-mcp-ok" in call_resp.result["content"][0]["text"]
    finally:
        await container.drain_and_shutdown()


@pytest.mark.asyncio
async def test_ws_heartbeat_closes_unresponsive_client() -> None:
    class _FakeWS:
        def __init__(self) -> None:
            self.sent: list[str] = []
            self.closed_code: int | None = None

        async def send_text(self, text: str) -> None:
            self.sent.append(text)

        async def close(self, code: int = 1000, reason: str = "") -> None:
            self.closed_code = code

    ws = _FakeWS()
    hub = WebSocketHub(heartbeat_interval_s=0.02, heartbeat_timeout_s=0.05)
    conn = await hub.connect(ws)  # type: ignore[arg-type]
    assert conn is not None
    writer = asyncio.create_task(hub.writer_loop(conn))
    hb = asyncio.create_task(hub.heartbeat_loop(conn))
    await asyncio.wait_for(hb, timeout=1.0)
    writer.cancel()
    assert ws.closed_code == 1001
    assert hub.client_count == 0


@pytest.mark.asyncio
async def test_goal_settle_held_cap_and_reviewer_stage(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setenv("BUDDHI_HOME", str(tmp_path / "home"))
    cfg = BuddhiConfig()
    container = AppContainer(cfg, workspace=tmp_path, non_tty=True)
    container.start_sync()
    try:
        proj = container.repos.upsert_project(str(tmp_path))
        thread = container.repos.create_thread(project_id=proj.id, title="Goal settle")
        engine = GoalEngine(container.repos)
        goal = engine.create_goal(thread.id, "Verify settle and reviewer", verify_cmds=[])

        # Hold claim 3 times -> escalates
        g1 = engine.settle(goal.id, active_subagents=1)
        assert g1.state == "running" and g1.held_claim_count == 1
        g2 = engine.settle(goal.id, active_subagents=1)
        assert g2.state == "running" and g2.held_claim_count == 2
        g3 = engine.settle(goal.id, active_subagents=1)
        assert g3.state == "escalated" and g3.escalation_reason == "held_claim_cap"

        # Reopen and test reviewer tier
        engine.reopen(goal.id)
        engine.settle(goal.id, active_subagents=0)

        async def _reviewer(g: Any, _evidence: dict[str, Any]) -> GoalVerdictInput:
            return GoalVerdictInput(
                objective_version=g.objective_version,
                stage="reviewer",
                confirmed=True,
                justification="Independent reviewer approved.",
            )

        passed = await engine.run_verification_pipeline(
            goal.id, workspace=tmp_path, reviewer=_reviewer
        )
        assert passed.state == "passed"
    finally:
        await container.drain_and_shutdown()


def test_new_cli_subcommands_and_service_manifest_only(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("BUDDHI_HOME", str(tmp_path / "home"))
    runner = CliRunner()

    help_res = runner.invoke(cli_app, ["--help"])
    assert help_res.exit_code == 0
    for cmd in ("approval", "plugin", "session", "model", "service", "exec", "loop"):
        assert cmd in help_res.output

    exec_help = runner.invoke(cli_app, ["exec", "--help"])
    assert exec_help.exit_code == 0
    assert "--transcript" in exec_help.output

    model_help = runner.invoke(cli_app, ["model", "--help"])
    for sub in ("describe", "delete", "use"):
        assert sub in model_help.output

    cfg = BuddhiConfig()
    mgr = get_service_manager(cfg)
    manifest = mgr.install(register=False)
    assert manifest.exists()
    assert mgr.uninstall(unregister=False) is True
