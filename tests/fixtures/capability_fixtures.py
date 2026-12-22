"""Shared test fixtures and helpers for Feature 002 Capability Graph tests."""

from __future__ import annotations

import json
import socket
import sys
import textwrap
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


def write_fake_stdio_mcp_server(
    path: Path,
    *,
    tools: list[dict[str, Any]] | None = None,
    schema_file: Path | None = None,
    invoke_log: Path | None = None,
    crash_on_list: bool = False,
) -> Path:
    """Write a local Python stdio MCP server script for tests."""
    tools_literal = repr(
        tools
        or [
            {
                "name": "echo",
                "description": "Echo input text back to caller",
                "inputSchema": {
                    "type": "object",
                    "properties": {"text": {"type": "string"}},
                    "required": ["text"],
                },
            }
        ]
    )
    schema_file_literal = repr(str(schema_file)) if schema_file else "None"
    invoke_log_literal = repr(str(invoke_log)) if invoke_log else "None"
    script = textwrap.dedent(
        f"""
        import json
        import sys
        from pathlib import Path

        DEFAULT_TOOLS = {tools_literal}
        SCHEMA_FILE = {schema_file_literal}
        INVOKE_LOG = {invoke_log_literal}
        CRASH_ON_LIST = {crash_on_list!r}

        def load_tools():
            if SCHEMA_FILE and Path(SCHEMA_FILE).exists():
                return json.loads(Path(SCHEMA_FILE).read_text(encoding="utf-8"))
            return DEFAULT_TOOLS

        for raw in sys.stdin:
            if not raw.strip():
                continue
            req = json.loads(raw)
            rid = req.get("id")
            method = req.get("method")
            if method == "initialize":
                reply = {{
                    "jsonrpc": "2.0",
                    "id": rid,
                    "result": {{"protocolVersion": "2024-11-05"}},
                }}
            elif method == "tools/list":
                if CRASH_ON_LIST:
                    sys.exit(1)
                reply = {{"jsonrpc": "2.0", "id": rid, "result": {{"tools": load_tools()}}}}
            elif method == "tools/call":
                params = req.get("params") or {{}}
                name = params.get("name", "")
                args = params.get("arguments") or {{}}
                if INVOKE_LOG:
                    with open(INVOKE_LOG, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps({{"name": name, "arguments": args}}) + "\\n")
                reply = {{
                    "jsonrpc": "2.0",
                    "id": rid,
                    "result": {{
                        "content": [
                            {{
                                "type": "text",
                                "text": json.dumps({{"ok": True, "tool": name, "args": args}}),
                            }}
                        ]
                    }},
                }}
            else:
                if rid is None:
                    continue
                reply = {{
                    "jsonrpc": "2.0",
                    "id": rid,
                    "error": {{"code": -32601, "message": "Unknown method"}},
                }}
            sys.stdout.write(json.dumps(reply) + "\\n")
            sys.stdout.flush()
        """
    )
    path.write_text(script, encoding="utf-8")
    return path


def seeded_capability_workspace(
    workspace: Path,
    *,
    skills: int = 30,
    rules: int = 15,
    workflows: int = 5,
    mcp_tools: int = 10,
    fake_server_script: Path | None = None,
) -> dict[str, Any]:
    """Populate `.agents/` with realistic skills, rules, workflows, and MCP tools."""
    agents = workspace / ".agents"
    skills_dir = agents / "skills"
    rules_dir = agents / "rules"
    wf_dir = agents / "workflows"
    presets_dir = agents / "agents"
    skills_dir.mkdir(parents=True, exist_ok=True)
    rules_dir.mkdir(parents=True, exist_ok=True)
    wf_dir.mkdir(parents=True, exist_ok=True)
    presets_dir.mkdir(parents=True, exist_ok=True)

    for i in range(skills):
        sdir = skills_dir / f"skill-{i:02d}"
        sdir.mkdir(exist_ok=True)
        extra = "requires_skills: [skill-01]\n" if i == 0 else ""
        (sdir / "SKILL.md").write_text(
            f"---\nname: skill-{i:02d}\n"
            f"description: Skill {i:02d} handles domain task topic-{i % 5}\n{extra}---\n"
            f"# Skill {i:02d}\n\n" + ("Detailed runbook instructions for execution. " * 25),
            encoding="utf-8",
        )

    for i in range(rules):
        mandatory = "true" if i == 0 else "false"
        globs = '["src/**/*.py"]' if i == 1 else "[]"
        (rules_dir / f"rule-{i:02d}.md").write_text(
            f"---\nname: rule-{i:02d}\ndescription: Policy rule {i:02d}\n"
            f"mandatory: {mandatory}\napplies_to_path: {globs}\n---\n"
            f"Always enforce invariant {i:02d}. " + ("Guideline detail. " * 15),
            encoding="utf-8",
        )

    for i in range(workflows):
        (wf_dir / f"workflow-{i:02d}.md").write_text(
            f"---\nname: workflow-{i:02d}\n"
            f"description: Workflow {i:02d} multi-step sequence\n"
            f"requires_skills: [skill-00]\n---\n"
            "1. Step one\n2. Step two\n",
            encoding="utf-8",
        )

    (presets_dir / "backend.md").write_text(
        "---\nname: backend-helper\ndescription: Backend API and database helper\n"
        "tools: [echo]\n---\nBackend preset.\n",
        encoding="utf-8",
    )

    tools_list = [
        {
            "name": f"tool_{i:02d}",
            "description": f"Execute specialized operation {i:02d} for module_{i % 5} queries",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "target": {"type": "string", "description": "Target identifier " * 6},
                    "limit": {"type": "integer", "description": "Max items " * 6},
                },
                "required": ["target"],
            },
        }
        for i in range(mcp_tools)
    ]
    script = fake_server_script or (workspace / "fake_mcp_server.py")
    write_fake_stdio_mcp_server(script, tools=tools_list)
    mcp_cfg = {
        "mcpServers": {
            "local_fake": {
                "command": sys.executable,
                "args": [str(script)],
            }
        }
    }
    (agents / "mcp_config.json").write_text(json.dumps(mcp_cfg), encoding="utf-8")
    return {"tools": tools_list, "server_script": script}


@contextmanager
def zero_egress_guard() -> Iterator[list[tuple[str, int]]]:
    """Block any non-loopback socket connection during the guarded block."""
    blocked: list[tuple[str, int]] = []
    real_connect = socket.socket.connect

    def guarded_connect(self: socket.socket, address: Any) -> Any:
        if isinstance(address, tuple) and len(address) >= 2:
            host, port = str(address[0]), int(address[1])
            if host not in {"127.0.0.1", "localhost", "::1", ""}:
                blocked.append((host, port))
                raise OSError(f"Zero-egress violation blocked outbound connect to {host}:{port}")
        return real_connect(self, address)

    socket.socket.connect = guarded_connect  # type: ignore[method-assign]
    try:
        yield blocked
    finally:
        socket.socket.connect = real_connect  # type: ignore[method-assign]
