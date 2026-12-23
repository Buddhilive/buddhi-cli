"""Multi-line composer widget with Enter submit, Shift+Enter newline, and @file completion."""

from __future__ import annotations

from pathlib import Path

from textual import events
from textual.css.query import NoMatches
from textual.message import Message
from textual.widgets import TextArea

from buddhi.tui.commands import BUILTIN_COMMANDS, filter_commands
from buddhi.tui.widgets.palette import CommandPalette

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

    def _visible_palette(self) -> CommandPalette | None:
        try:
            palette = self.app.query_one("#palette-list", CommandPalette)
        except NoMatches:
            return None
        return None if palette.has_class("hidden") else palette

    async def _on_key(self, event: events.Key) -> None:
        palette = self._visible_palette()
        if palette is not None:
            if event.key == "up":
                event.prevent_default()
                event.stop()
                palette.action_cursor_up()
                return
            if event.key == "down":
                event.prevent_default()
                event.stop()
                palette.action_cursor_down()
                return
            if event.key == "tab":
                event.prevent_default()
                event.stop()
                cmd = palette.selected_command()
                if cmd is not None:
                    self.load_text(f"{cmd.name} ")
                    self.move_cursor((0, len(self.text)))
                    palette.hide()
                return
            if event.key == "enter":
                cmd = palette.selected_command()
                if cmd is not None:
                    event.prevent_default()
                    event.stop()
                    palette.hide()
                    self._history.append(cmd.name)
                    self._history_index = None
                    self.post_message(self.Submitted(self, cmd.name))
                    return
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
