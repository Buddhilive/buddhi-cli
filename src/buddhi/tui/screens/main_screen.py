"""Primary workspace screen composing StatusBar, MessageLog, and ComposerInput (T035)."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Footer, Header

from buddhi.tui.widgets import ComposerInput, MessageLog, StatusBar


class MainScreen(Screen[None]):
    """Main interactive TUI screen."""

    def __init__(self, *, model: str, backend: str, theme: str) -> None:
        super().__init__()
        self._model = model
        self._backend = backend
        self._theme = theme

    def compose(self) -> ComposeResult:
        yield Header()
        yield StatusBar(model=self._model, backend=self._backend, theme=self._theme)
        yield MessageLog()
        yield ComposerInput()
        yield Footer()
