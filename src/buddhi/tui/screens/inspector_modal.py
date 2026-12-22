"""Workspace & .agents/ inspector modal screen (T035)."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static


class InspectorModal(ModalScreen[None]):
    """Shows discovered .agents/ assets, git diff summary, and active goal state."""

    BINDINGS = [Binding("escape", "close", "Close")]

    def __init__(self, summary: str) -> None:
        super().__init__()
        self.summary = summary

    def compose(self) -> ComposeResult:
        with Vertical(id="inspector-dialog"):
            yield Static("Workspace Inspector (.agents/ & Diff)")
            yield Static(self.summary)
            yield Button("Close (Esc)", id="btn-close-inspector")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-close-inspector":
            self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)
