"""Primary workspace screen with clean single-line status, transcript, composer, and key hints."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import Screen
from textual.widgets import Static

from buddhi.tui.widgets import ComposerInput, MessageLog, StatusBar

KEY_HINTS = (
    "Enter send  |  Shift+Enter newline  |  / commands  |  Esc interrupt  |  "
    "Ctrl+K sessions  |  Ctrl+T theme  |  Ctrl+Q quit"
)


class MainScreen(Screen[None]):
    """Main interactive TUI screen without colliding Header/Footer widgets."""

    def __init__(self, *, model: str, backend: str, theme: str) -> None:
        super().__init__()
        self._model = model
        self._backend = backend
        self._theme = theme

    def compose(self) -> ComposeResult:
        yield StatusBar(model=self._model, backend=self._backend, theme=self._theme)
        yield MessageLog()
        yield Static("", id="waiting-indicator", classes="hidden")
        yield Static("", id="suggestions-bar", classes="hidden")
        with Vertical(id="composer-wrap"):
            yield ComposerInput()
        yield Static(KEY_HINTS, id="key-hints")
