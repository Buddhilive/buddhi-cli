"""Incremental Markdown stream widget helper for live assistant responses."""

from __future__ import annotations

from textual.widget import Widget
from textual.widgets import Markdown


class MarkdownStream:
    """Manages a single live Markdown widget for streaming assistant token deltas."""

    def __init__(self, container: Widget) -> None:
        self._container = container
        self._widget: Markdown | None = None
        self._buffer: str = ""

    @property
    def is_active(self) -> bool:
        return self._widget is not None

    @property
    def buffer(self) -> str:
        return self._buffer

    def append_complete(self, text: str) -> Markdown:
        self.end()
        widget = Markdown(f"**Buddhi**\n\n{text}", classes="msg-assistant")
        self._container.mount(widget)
        return widget

    def append_delta(self, delta: str) -> Markdown | None:
        if not delta:
            return self._widget
        if self._widget is None:
            self._buffer = f"**Buddhi**\n\n{delta}"
            widget = Markdown(self._buffer, classes="msg-assistant")
            self._widget = widget
            self._container.mount(widget)
        else:
            self._buffer += delta
            self._widget.update(self._buffer)
        return self._widget

    def end(self) -> str:
        final = self._buffer
        self._widget = None
        self._buffer = ""
        return final
