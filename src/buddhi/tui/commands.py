"""Slash command registry, fuzzy matching, and `.agents/skills/` command discovery."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from buddhi.agents_loader.discovery import discover_agents_assets


@dataclass(frozen=True)
class SlashCommand:
    """Metadata for a single slash command or discovered skill."""

    name: str
    description: str
    source: str = "builtin"  # "builtin" | "skill"


BUILTIN_COMMANDS: tuple[SlashCommand, ...] = (
    SlashCommand("/goal", "Start, inspect, or pause a goal loop"),
    SlashCommand("/workflow", "Run a local workflow command"),
    SlashCommand("/schedule", "Create or list local scheduled tasks"),
    SlashCommand("/model", "Pick or switch the active LiteRT-LM model"),
    SlashCommand("/theme", "Switch between dark and light themes"),
    SlashCommand("/sessions", "Open the session picker"),
    SlashCommand("/inspect", "Open workspace capability inspector"),
    SlashCommand("/clear", "Clear the conversation transcript"),
    SlashCommand("/help", "Show available slash commands and keys"),
)


def build_command_registry(workspace: Path | None = None) -> list[SlashCommand]:
    """Return built-in commands merged with discovered `.agents/skills/` commands."""
    commands = list(BUILTIN_COMMANDS)
    seen = {cmd.name for cmd in commands}
    if workspace is None:
        return commands
    try:
        assets = discover_agents_assets(workspace)
    except Exception:
        return commands
    for skill in assets.skills:
        name = f"/{skill.name}" if not skill.name.startswith("/") else skill.name
        if name in seen:
            continue
        seen.add(name)
        desc = (skill.description or "Workspace skill").splitlines()[0][:72]
        commands.append(SlashCommand(name=name, description=desc, source="skill"))
    return commands


def _fuzzy_score(query: str, target: str) -> int | None:
    q = query.strip().lower().lstrip("/")
    t = target.lower().lstrip("/")
    if not q:
        return 0
    if t.startswith(q):
        return 100 - (len(t) - len(q))
    if q in t:
        return 60 - t.index(q)
    # Subsequence fuzzy match
    qi = 0
    score = 0
    for idx, ch in enumerate(t):
        if qi < len(q) and ch == q[qi]:
            score += 2 if idx == 0 else 1
            qi += 1
    return score if qi == len(q) else None


def filter_commands(query: str, commands: Sequence[SlashCommand]) -> list[SlashCommand]:
    """Fuzzy-filter slash commands, ordered by best match."""
    scored: list[tuple[int, int, SlashCommand]] = []
    for idx, cmd in enumerate(commands):
        score = _fuzzy_score(query, cmd.name)
        if score is not None:
            scored.append((score, -idx, cmd))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in scored]
