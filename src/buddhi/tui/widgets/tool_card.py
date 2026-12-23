"""Collapsible tool execution / diff preview card widget with icon + text status."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.widgets import Collapsible, Static

_STATUS_ICONS = {
    "ok": "✓",
    "done": "✓",
    "running": "⋯",
    "error": "✕",
    "failed": "✕",
    "denied": "⊘",
}


class ToolCard(Collapsible):
    """Displays a tool call name, icon+text status, and collapsible output/diff preview."""

    def __init__(self, tool_name: str, summary: str, *, status: str = "ok") -> None:
        icon = _STATUS_ICONS.get(status.lower(), "•")
        super().__init__(
            title=f"{icon} {tool_name} [{status}]",
            collapsed=True,
            classes="tool-card",
        )
        self._summary = summary

    def compose(self) -> ComposeResult:
        yield Static(self._summary)
