"""Canonical `.agents/` asset discovery (builtin -> ~/.agents/ -> workspace hierarchy)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from buddhi.agents_loader.mcp_config import McpServerSpec, load_mcp_config
from buddhi.agents_loader.parsers import (
    AgentPresetAsset,
    RuleAsset,
    SkillAsset,
    WorkflowAsset,
    parse_agent_preset_file,
    parse_rule_file,
    parse_skill_file,
    parse_workflow_file,
)
from buddhi.config import get_agents_home

BUILTIN_AGENTS_DIR = Path(__file__).resolve().parent.parent / "builtin_agents"


@dataclass
class DiscoveredAgentsAssets:
    skills: list[SkillAsset] = field(default_factory=list)
    rules: list[RuleAsset] = field(default_factory=list)
    workflows: list[WorkflowAsset] = field(default_factory=list)
    agents: list[AgentPresetAsset] = field(default_factory=list)
    mcp_servers: dict[str, McpServerSpec] = field(default_factory=dict)
    memory_index: Path | None = None
    hooks_file: Path | None = None
    warnings: list[str] = field(default_factory=list)


def _walk_workspace_roots(start: Path) -> list[Path]:
    """Return directories from root boundary down to start (low -> high precedence)."""
    resolved = start.resolve()
    chain = [resolved]
    for parent in resolved.parents:
        chain.append(parent)
        if (parent / ".git").exists():
            break
    chain.reverse()
    return chain


def discover_agents_assets(workspace: Path) -> DiscoveredAgentsAssets:
    """Discover skills, rules, agents, memory, hooks, and MCP canonically from `.agents/`."""
    skills_by_name: dict[str, SkillAsset] = {}
    rules_by_name: dict[str, RuleAsset] = {}
    workflows_by_name: dict[str, WorkflowAsset] = {}
    agents_by_name: dict[str, AgentPresetAsset] = {}
    mcp_servers: dict[str, McpServerSpec] = {}
    warnings: list[str] = []
    memory_index: Path | None = None
    hooks_file: Path | None = None

    sources: list[tuple[str, Path]] = []
    if BUILTIN_AGENTS_DIR.exists():
        sources.append(("builtin", BUILTIN_AGENTS_DIR))
    user_agents = get_agents_home()
    if user_agents.exists():
        sources.append(("user", user_agents))
    for root in _walk_workspace_roots(workspace):
        ws_agents = root / ".agents"
        if ws_agents.exists():
            sources.append(("project", ws_agents))

    for scope, base in sources:
        skills_dir = base / "skills"
        if skills_dir.exists():
            for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
                try:
                    asset = parse_skill_file(skill_md, scope)
                    skills_by_name[asset.name] = asset
                except Exception as exc:
                    warnings.append(f"Malformed skill {skill_md}: {exc}")

        rules_dir = base / "rules"
        if rules_dir.exists():
            for rule_md in sorted(rules_dir.glob("*.md")):
                try:
                    rules_by_name[rule_md.name] = parse_rule_file(rule_md, scope)
                except Exception as exc:
                    warnings.append(f"Unreadable rule {rule_md}: {exc}")

        workflows_dir = base / "workflows"
        if workflows_dir.exists():
            for wf_md in sorted(workflows_dir.glob("*.md")):
                try:
                    wf_asset = parse_workflow_file(wf_md, scope)
                    workflows_by_name[wf_asset.name] = wf_asset
                except Exception as exc:
                    warnings.append(f"Malformed workflow {wf_md}: {exc}")

        agents_dir = base / "agents"
        if agents_dir.exists():
            for agent_md in sorted(agents_dir.glob("*.md")):
                try:
                    preset = parse_agent_preset_file(agent_md, scope)
                    agents_by_name[preset.name] = preset
                except Exception as exc:
                    warnings.append(f"Malformed agent preset {agent_md}: {exc}")

        mcp_path = base / "mcp_config.json"
        if mcp_path.exists():
            found_mcp, mcp_warnings = load_mcp_config(mcp_path, scope)
            mcp_servers.update(found_mcp)
            warnings.extend(mcp_warnings)

        mem = base / "memory" / "MEMORY.md"
        if mem.exists():
            memory_index = mem

        hooks = base / "hooks.json"
        if hooks.exists():
            hooks_file = hooks

    # Repository AGENTS.md takes high precedence as a rule
    agents_md = workspace.resolve() / "AGENTS.md"
    if agents_md.exists():
        try:
            rules_by_name["AGENTS.md"] = RuleAsset(
                name="AGENTS.md",
                path=agents_md,
                scope="project",
                content=agents_md.read_text(encoding="utf-8"),
            )
        except OSError as exc:
            warnings.append(f"Unreadable {agents_md}: {exc}")

    return DiscoveredAgentsAssets(
        skills=list(skills_by_name.values()),
        rules=list(rules_by_name.values()),
        workflows=list(workflows_by_name.values()),
        agents=list(agents_by_name.values()),
        mcp_servers=mcp_servers,
        memory_index=memory_index,
        hooks_file=hooks_file,
        warnings=warnings,
    )
