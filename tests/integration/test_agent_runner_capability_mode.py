"""Integration test for AgentRunner dynamic capability subgraph mode."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.fixtures.capability_fixtures import seeded_capability_workspace

from buddhi.config import BuddhiConfig
from buddhi.core.container import AppContainer
from buddhi.runtime.litert_client import ChatResult
from buddhi.runtime.tokenizer import estimate_tokens


@pytest.mark.asyncio
async def test_agent_runner_capability_mode_reduces_system_prompt(
    isolated_env: dict[str, Path],
) -> None:
    ws = isolated_env["workspace"]
    seeded_capability_workspace(ws, skills=30, rules=15, workflows=5, mcp_tools=10)

    eager_cfg = BuddhiConfig(capability_subgraph_mode=False)
    eager_container = AppContainer(eager_cfg, workspace=ws, non_tty=True)
    eager_container.start_sync()
    eager_prompt = eager_container.runner.build_system_prompt(ws)
    eager_tokens = estimate_tokens(eager_prompt)
    eager_container.db.close()

    dyn_cfg = BuddhiConfig(capability_subgraph_mode=True, capability_token_budget=600)
    dyn_container = AppContainer(dyn_cfg, workspace=ws, non_tty=True)
    dyn_container.start_sync()
    captured_messages: list[dict[str, object]] = []
    captured_tools: list[str] = []

    async def fake_stream_chat(*, model, messages, tools, on_delta, cancel_event):  # type: ignore[no-untyped-def]
        captured_messages.extend(messages)
        captured_tools.extend(t["function"]["name"] for t in tools)
        return ChatResult(text="Done.", tool_calls=[], prompt_tokens=10, completion_tokens=5)

    dyn_container.litert_client.stream_chat = fake_stream_chat  # type: ignore[method-assign]
    try:
        await dyn_container.capabilities.sync_workspace(introspect_mcp=False)
        proj = dyn_container.repos.upsert_project(str(ws))
        thread = dyn_container.repos.create_thread(project_id=proj.id, title="cap-mode")
        outcome = await dyn_container.runner.run_turn(
            thread_id=thread.id,
            prompt="help with topic-2 skill-02",
            workspace=ws,
        )
        assert outcome["status"] == "passed"
        sys_msg = str(captured_messages[0]["content"])
        dyn_tokens = estimate_tokens(sys_msg)
        assert dyn_tokens < eager_tokens
        assert "capability_retrieve" in captured_tools
        assert "capability_hydrate" in captured_tools
        assert "capability_invoke" in captured_tools
        assert "capability_state" in captured_tools
        # Sanity check serialized JSON
        assert json.loads(json.dumps(captured_tools))
    finally:
        dyn_container.db.close()
