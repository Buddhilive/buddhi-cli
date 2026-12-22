"""Standards-compliant MCP stdio server (`buddhi-mcp`)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from buddhi import __version__
from buddhi.agents_loader.discovery import discover_agents_assets
from buddhi.app_server.dispatcher import RpcDispatcher
from buddhi.app_server.protocol import INVALID_PARAMS, RpcError
from buddhi.app_server.stdio import serve_stdio
from buddhi.config import load_config
from buddhi.core.container import AppContainer
from buddhi.core.goal_engine import GoalEngine
from buddhi.core.tools.filesystem import tool_read_file
from buddhi.core.tools.git import tool_git_diff, tool_git_status

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "buddhi_exec",
        "description": "Execute a local coding task with Buddhi's LiteRT-LM agent.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Task prompt to execute"},
                "model": {"type": "string", "description": "Optional local model ID"},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "buddhi_goal",
        "description": "Create and verify a /goal objective (default max_attempts=3).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "objective": {"type": "string"},
                "verify_cmds": {"type": "array", "items": {"type": "string"}},
                "max_attempts": {"type": "integer", "default": 3},
            },
            "required": ["objective"],
        },
    },
    {
        "name": "buddhi_read_file",
        "description": "Read a file inside the active workspace.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "buddhi_git_status",
        "description": "Return git status for the active workspace.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "buddhi_git_diff",
        "description": "Return git diff for the active workspace or a specific path.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
        },
    },
    {
        "name": "buddhi_list_skills",
        "description": "List discovered .agents/ skills, rules, and local MCP servers.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _text_result(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    text = payload if isinstance(payload, str) else json.dumps(payload, indent=2)
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


def register_mcp_handlers(dispatcher: RpcDispatcher, container: AppContainer) -> None:
    """Register MCP 2024-11-05 JSON-RPC 2.0 handlers onto a dispatcher."""

    async def mcp_initialize(params: dict[str, Any]) -> dict[str, Any]:
        return {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "buddhi-mcp", "version": __version__},
        }

    async def mcp_initialized(params: dict[str, Any]) -> dict[str, Any]:
        return {}

    async def mcp_ping(params: dict[str, Any]) -> dict[str, Any]:
        return {}

    async def mcp_tools_list(params: dict[str, Any]) -> dict[str, Any]:
        return {"tools": MCP_TOOLS}

    async def mcp_tools_call(params: dict[str, Any]) -> dict[str, Any]:
        name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            raise RpcError(INVALID_PARAMS, "Tool arguments must be an object.")

        try:
            if name == "buddhi_read_file":
                return _text_result(tool_read_file(container.workspace, str(arguments["path"])))
            if name == "buddhi_git_status":
                return _text_result(tool_git_status(container.workspace))
            if name == "buddhi_git_diff":
                return _text_result(tool_git_diff(container.workspace, arguments.get("path")))
            if name == "buddhi_list_skills":
                assets = discover_agents_assets(container.workspace)
                return _text_result(
                    {
                        "skills": [
                            {"name": s.name, "description": s.description, "scope": s.scope}
                            for s in assets.skills
                        ],
                        "rules": [{"name": r.name, "scope": r.scope} for r in assets.rules],
                        "mcp_servers": list(assets.mcp_servers.keys()),
                    }
                )
            if name == "buddhi_exec":
                prompt = str(arguments["prompt"])
                proj = container.repos.upsert_project(str(container.workspace))
                thread = container.repos.create_thread(
                    project_id=proj.id, title=prompt[:80], source="mcp"
                )
                outcome = await container.runner.run_turn(
                    thread_id=thread.id,
                    prompt=prompt,
                    workspace=container.workspace,
                    model=arguments.get("model"),
                )
                return _text_result(outcome, is_error=outcome.get("status") != "passed")
            if name == "buddhi_goal":
                objective = str(arguments["objective"])
                verify_cmds = [str(c) for c in (arguments.get("verify_cmds") or [])]
                max_attempts = int(arguments.get("max_attempts", 3))
                proj = container.repos.upsert_project(str(container.workspace))
                thread = container.repos.create_thread(
                    project_id=proj.id, title=objective[:60], source="mcp"
                )
                engine = GoalEngine(container.repos)
                goal = engine.create_goal(
                    thread.id, objective, verify_cmds=verify_cmds, max_attempts=max_attempts
                )
                current = await engine.run_verification_pipeline(
                    goal.id, workspace=container.workspace
                )
                digest = {
                    "status": current.state,
                    "attempts": current.rejection_count + 1,
                    "escalation_reason": current.escalation_reason,
                    "goal_id": current.id,
                }
                return _text_result(digest, is_error=current.state != "passed")
        except KeyError as exc:
            raise RpcError(INVALID_PARAMS, f"Missing required argument: {exc}") from exc
        except Exception as exc:
            return _text_result(str(exc), is_error=True)

        raise RpcError(INVALID_PARAMS, f"Unknown MCP tool: {name}")

    dispatcher.register("initialize", mcp_initialize)
    dispatcher.register("notifications/initialized", mcp_initialized)
    dispatcher.register("ping", mcp_ping)
    dispatcher.register("tools/list", mcp_tools_list)
    dispatcher.register("tools/call", mcp_tools_call)


def create_mcp_dispatcher(container: AppContainer) -> RpcDispatcher:
    dispatcher = RpcDispatcher()
    register_mcp_handlers(dispatcher, container)
    return dispatcher


def main() -> None:
    cfg = load_config()
    container = AppContainer(cfg, workspace=Path.cwd(), non_tty=True)
    container.start_sync()
    dispatcher = create_mcp_dispatcher(container)
    try:
        asyncio.run(serve_stdio(dispatcher))
    finally:
        container.db.close()
