"""Keyboard-navigable inline slash command palette widget."""

from __future__ import annotations

from collections.abc import Sequence

from textual.widgets import OptionList
from textual.widgets.option_list import Option

from buddhi.tui.commands import SlashCommand


class CommandPalette(OptionList):
    """Inline fuzzy palette listing matching built-in commands and workspace skills."""

    def __init__(self, *, widget_id: str = "palette-list") -> None:
        super().__init__(id=widget_id, classes="hidden")
        self._commands: list[SlashCommand] = []

    def set_commands(self, commands: Sequence[SlashCommand]) -> None:
        self._commands = list(commands)
        self.clear_options()
        if not self._commands:
            self.add_class("hidden")
            return
        for cmd in self._commands:
            tag = "[skill] " if cmd.source == "skill" else ""
            self.add_option(Option(f"{cmd.name:<18} {tag}{cmd.description}", id=cmd.name))
        self.highlighted = 0
        self.remove_class("hidden")

    def hide(self) -> None:
        self._commands = []
        self.clear_options()
        self.add_class("hidden")

    def selected_command(self) -> SlashCommand | None:
        if not self._commands or self.highlighted is None:
            return None
        if 0 <= self.highlighted < len(self._commands):
            return self._commands[self.highlighted]
        return None
