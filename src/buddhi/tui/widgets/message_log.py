"""Conversation message log widget with labeled You/Buddhi entries (T034)."""

from __future__ import annotations

from textual.widgets import RichLog


class MessageLog(RichLog):
    """Streaming-friendly message log preserving crisp You:/Buddhi: labels."""

    def __init__(self, *, widget_id: str = "message-log") -> None:
        super().__init__(id=widget_id, markup=True, wrap=True)

    def append_user(self, text: str) -> None:
        self.write(f"[bold]You:[/] {text}")

    def append_assistant(self, text: str) -> None:
        self.write(f"[bold #e05d38]Buddhi:[/] {text}")

    def append_system(self, label: str, text: str) -> None:
        self.write(f"[bold #e05d38]{label}:[/] {text}")
