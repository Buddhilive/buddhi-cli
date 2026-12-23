"""Multi-line composer widget with Enter submit, Shift+Enter newline, and @file completion."""

from __future__ import annotations

from pathlib import Path

from textual import events
from textual.message import Message
from textual.widgets import TextArea

from buddhi.tui.commands import BUILTIN_COMMANDS, filter_commands

SLASH_COMMANDS = tuple(cmd.name for cmd in BUILTIN_COMMANDS)


def complete_slash_commands(prefix: str) -> list[str]:
    low = prefix.strip().lower()
    if not low.startswith("/"):
        return []
    return [cmd.name for cmd in filter_commands(low, BUILTIN_COMMANDS)]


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


class ComposerInput(TextArea):
    """Multi-line prompt composer: Enter sends, Shift+Enter inserts newline."""

    class Submitted(Message):
        """Posted when the user submits the composer text."""

        def __init__(self, composer: ComposerInput, value: str) -> None:
            super().__init__()
            self.composer = composer
            self.value = value

    def __init__(self, *, widget_id: str = "composer") -> None:
        super().__init__(
            "",
            id=widget_id,
            show_line_numbers=False,
            soft_wrap=True,
        )
        self._history: list[str] = []
        self._history_index: int | None = None

    @property
    def value(self) -> str:
        return self.text

    @value.setter
    def value(self, new_value: str) -> None:
        self.load_text(new_value)

    async def _on_key(self, event: events.Key) -> None:
        if event.key == "enter":
            event.prevent_default()
            event.stop()
            payload = self.text
            if payload.strip():
                self._history.append(payload)
            self._history_index = None
            self.post_message(self.Submitted(self, payload))
            return
        if event.key == "shift+enter":
            event.prevent_default()
            event.stop()
            self.insert("\n")
            return
        await super()._on_key(event)

    def suggestions(self, workspace: Path) -> list[str]:
        val = self.text.strip()
        if val.startswith("/"):
            return complete_slash_commands(val)
        last = val.split()[-1] if val else ""
        if last.startswith("@"):
            return complete_at_files(last, workspace)
        return []
