"""OpenAI-compatible tool schema registry and dispatcher."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from buddhi.core.tools.filesystem import (
    tool_list_dir,
    tool_read_file,
    tool_search_files,
    tool_write_file,
)
from buddhi.core.tools.git import tool_git_diff, tool_git_log, tool_git_status
from buddhi.core.tools.mcp_bridge import McpToolBridge
from buddhi.core.tools.terminal import run_terminal_command

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file inside the workspace.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file inside the workspace.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List entries in a workspace directory.",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Search for a literal pattern across workspace files.",
            "parameters": {
                "type": "object",
                "properties": {"pattern": {"type": "string"}},
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_status",
            "description": "Return git status for the workspace.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_diff",
            "description": "Return git diff for the workspace.",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "terminal_exec",
            "description": "Run a shell command in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    },
]


async def execute_tool(
    name: str,
    args: dict[str, Any],
    workspace: Path,
    *,
    mcp_bridge: McpToolBridge | None = None,
) -> dict[str, Any]:
    if name == "read_file":
        return tool_read_file(workspace, str(args.get("path", "")))
    if name == "write_file":
        return tool_write_file(workspace, str(args.get("path", "")), str(args.get("content", "")))
    if name == "list_dir":
        return tool_list_dir(workspace, str(args.get("path", ".")))
    if name == "search_files":
        return tool_search_files(workspace, str(args.get("pattern", "")))
    if name == "git_status":
        return tool_git_status(workspace)
    if name == "git_diff":
        return tool_git_diff(workspace, args.get("path"))
    if name == "git_log":
        return tool_git_log(workspace, int(args.get("count", 10)))
    if name == "terminal_exec":
        return await run_terminal_command(str(args.get("command", "")), workspace)
    parsed_mcp = McpToolBridge.parse_mcp_tool_name(name)
    if parsed_mcp is not None:
        server_name, tool_name = parsed_mcp
        bridge = mcp_bridge or McpToolBridge(workspace)
        return await bridge.call_tool(server_name, tool_name, args, workspace=workspace)
    return {"error": f"Unknown tool: {name}"}
