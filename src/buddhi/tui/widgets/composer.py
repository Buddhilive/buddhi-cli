"""Composer input widget with @file and /slash completion helpers (T034)."""

from __future__ import annotations

from pathlib import Path

from textual.widgets import Input

SLASH_COMMANDS = (
    "/goal",
    "/workflow",
    "/schedule",
    "/model",
    "/theme",
    "/clear",
    "/sessions",
    "/inspect",
)


def complete_slash_commands(prefix: str) -> list[str]:
    low = prefix.strip().lower()
    if not low.startswith("/"):
        return []
    return [cmd for cmd in SLASH_COMMANDS if cmd.startswith(low)]


def complete_at_files(token: str, workspace: Path, *, limit: int = 8) -> list[str]:
    if not token.startswith("@"):
        return []
    needle = token[1:].lower()
    matches: list[str] = []
    for path in sorted(workspace.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(workspace).as_posix()
        if rel.startswith((".git/", "node_modules/", ".venv/")):
            continue
        if needle in rel.lower():
            matches.append(f"@{rel}")
            if len(matches) >= limit:
                break
    return matches


class ComposerInput(Input):
    """Prompt input supporting @file context and /slash command completion."""

    def __init__(self, *, widget_id: str = "composer") -> None:
        super().__init__(
            placeholder="Ask Buddhi... (use @file, /goal, /model, /theme, /workflow, /schedule)",
            id=widget_id,
        )

    def suggestions(self, workspace: Path) -> list[str]:
        val = self.value.strip()
        if val.startswith("/"):
            return complete_slash_commands(val)
        last = val.split()[-1] if val else ""
        if last.startswith("@"):
            return complete_at_files(last, workspace)
        return []
