"""Collapsible tool execution / diff preview card widget (T034)."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.widgets import Collapsible, Static


class ToolCard(Collapsible):
    """Displays a tool call name, status, and collapsible output/diff preview."""

    def __init__(self, tool_name: str, summary: str, *, status: str = "ok") -> None:
        super().__init__(title=f"{tool_name} ({status})", collapsed=True)
        self._summary = summary

    def compose(self) -> ComposeResult:
        yield Static(self._summary)
