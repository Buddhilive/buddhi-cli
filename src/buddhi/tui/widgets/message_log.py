"""Conversation message log widget with streaming Markdown and ToolCard support."""

from __future__ import annotations

from textual.containers import VerticalScroll
from textual.widgets import Static

from buddhi.tui.widgets.markdown_stream import MarkdownStream
from buddhi.tui.widgets.tool_card import ToolCard


class MessageLog(VerticalScroll):
    """Streaming-friendly message log rendering Markdown blocks and collapsible ToolCards."""

    def __init__(self, *, widget_id: str = "message-log") -> None:
        super().__init__(id=widget_id)
        self._stream = MarkdownStream(self)

    def write(self, text: str) -> None:
        self.mount(Static(text, markup=True))
        self.scroll_end(animate=False)

    def append_user(self, text: str) -> None:
        self.end_stream()
        self.mount(Static(f"[bold]You[/]\n{text}", markup=True, classes="msg-user"))
        self.scroll_end(animate=False)

    def append_assistant(self, text: str) -> None:
        self.end_stream()
        self._stream.append_complete(text)
        self.scroll_end(animate=False)

    def append_delta(self, delta: str) -> None:
        """Append incremental streaming tokens into a single live Markdown widget."""
        if not delta:
            return
        self._stream.append_delta(delta)
        self.scroll_end(animate=False)

    def end_stream(self) -> None:
        self._stream.end()

    def append_system(self, label: str, text: str) -> None:
        self.end_stream()
        self.mount(Static(f"[bold]{label}[/]: {text}", markup=True, classes="msg-system"))
        self.scroll_end(animate=False)

    def append_tool_card(self, tool_name: str, summary: str, *, status: str = "ok") -> None:
        self.end_stream()
        self.mount(ToolCard(tool_name, summary, status=status))
        self.scroll_end(animate=False)

    def clear(self) -> None:
        self.end_stream()
        for child in list(self.children):
            child.remove()
