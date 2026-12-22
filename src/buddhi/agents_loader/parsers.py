"""YAML frontmatter and markdown parsers for `.agents/` assets."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_MAX_ASSET_BYTES = 16 * 1024 * 1024
_MAX_FRONTMATTER_BYTES = 64 * 1024


def _read_text_bounded(path: Path, max_bytes: int = _MAX_ASSET_BYTES) -> str:
    """Read UTF-8 text with stat pre-check and bounded streaming byte cap."""
    size = path.stat().st_size
    if size > max_bytes:
        raise ValueError(f"Asset file exceeds {max_bytes} byte cap ({size} bytes): {path}")
    buf = bytearray()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(min(65536, max_bytes + 1 - len(buf)))
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise ValueError(f"Asset file exceeds {max_bytes} byte cap: {path}")
    return buf.decode("utf-8")


@dataclass
class SkillAsset:
    name: str
    description: str
    path: Path
    scope: str
    enabled: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class RuleAsset:
    name: str
    path: Path
    scope: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class WorkflowAsset:
    name: str
    description: str
    path: Path
    scope: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentPresetAsset:
    name: str
    description: str
    path: Path
    scope: str
    tools: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Split optional YAML frontmatter from markdown body."""
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    raw_yaml = parts[1].strip()
    body = parts[2].lstrip("\r\n")
    if not raw_yaml:
        return {}, body
    if len(raw_yaml.encode("utf-8")) > _MAX_FRONTMATTER_BYTES:
        raise ValueError(f"YAML frontmatter exceeds {_MAX_FRONTMATTER_BYTES} byte cap")
    parsed = yaml.safe_load(raw_yaml)
    if parsed is None:
        return {}, body
    if not isinstance(parsed, dict):
        raise ValueError("Frontmatter must be a YAML mapping")
    return parsed, body


def parse_skill_file(path: Path, scope: str) -> SkillAsset:
    text = _read_text_bounded(path)
    meta, _ = parse_frontmatter(text)
    name = str(meta.get("name") or path.parent.name)
    description = str(meta.get("description") or "")
    return SkillAsset(name=name, description=description, path=path, scope=scope, metadata=meta)


def parse_rule_file(path: Path, scope: str) -> RuleAsset:
    text = _read_text_bounded(path)
    meta, _body = parse_frontmatter(text)
    return RuleAsset(name=path.name, path=path, scope=scope, content=text, metadata=meta)


def parse_workflow_file(path: Path, scope: str) -> WorkflowAsset:
    text = _read_text_bounded(path)
    meta, _body = parse_frontmatter(text)
    name = str(meta.get("name") or path.stem)
    description = str(meta.get("description") or "")
    return WorkflowAsset(
        name=name,
        description=description,
        path=path,
        scope=scope,
        content=text,
        metadata=meta,
    )


def parse_agent_preset_file(path: Path, scope: str) -> AgentPresetAsset:
    text = _read_text_bounded(path)
    meta, _ = parse_frontmatter(text)
    name = str(meta.get("name") or path.stem)
    description = str(meta.get("description") or "")
    raw_tools = meta.get("tools") or []
    tools = [str(t) for t in raw_tools] if isinstance(raw_tools, list) else []
    return AgentPresetAsset(
        name=name,
        description=description,
        path=path,
        scope=scope,
        tools=tools,
        metadata=meta,
    )
