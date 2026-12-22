"""Local stdio-only MCP configuration loader for `.agents/mcp_config.json`."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class McpServerSpec:
    name: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    scope: str = "project"


_REJECTED_KEYS = frozenset({"url", "oauth", "endpoint", "baseurl", "headers", "auth"})
_REJECTED_TRANSPORTS = frozenset({"http", "https", "sse", "streamable-http", "ws", "wss"})


def load_mcp_config(path: Path, scope: str) -> tuple[dict[str, McpServerSpec], list[str]]:
    """Load local stdio MCP servers, rejecting remote/OAuth definitions with warnings."""
    servers: dict[str, McpServerSpec] = {}
    warnings: list[str] = []
    if not path.exists():
        return servers, warnings
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return servers, [f"Malformed MCP config {path}: {exc}"]
    entries = raw.get("mcpServers", {}) if isinstance(raw, dict) else {}
    if not isinstance(entries, dict):
        return servers, [f"Invalid mcpServers mapping in {path}"]
    for name, spec in entries.items():
        if not isinstance(spec, dict):
            warnings.append(f"Skipping invalid MCP entry {name!r} in {path}")
            continue
        transport = str(spec.get("transport") or spec.get("type") or "stdio").strip().lower()
        lower_keys = {str(k).lower() for k in spec}
        if (lower_keys & _REJECTED_KEYS) or transport in _REJECTED_TRANSPORTS:
            warnings.append(f"Skipping remote/OAuth MCP server {name!r} (local stdio only)")
            continue
        command = spec.get("command")
        if not isinstance(command, str) or not command.strip():
            warnings.append(f"Skipping MCP server {name!r} without stdio command")
            continue
        args = [str(a) for a in spec.get("args", [])] if isinstance(spec.get("args"), list) else []
        env = (
            {str(k): str(v) for k, v in spec.get("env", {}).items()}
            if isinstance(spec.get("env"), dict)
            else {}
        )
        servers[str(name)] = McpServerSpec(
            name=str(name),
            command=command.strip(),
            args=args,
            env=env,
            scope=scope,
        )
    return servers, warnings
