"""Session switcher modal screen (T035)."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, ListItem, ListView, Static


class SessionModal(ModalScreen[str | None]):
    """Displays recent threads so the user can resume or start a new session."""

    BINDINGS = [Binding("escape", "close", "Close")]

    def __init__(self, sessions: list[tuple[str, str]] | None = None) -> None:
        super().__init__()
        self.sessions = sessions or []

    def compose(self) -> ComposeResult:
        with Vertical(id="session-dialog"):
            yield Static("Sessions (Enter to resume, Esc to close)")
            items = [ListItem(Static(f"{sid}: {title}")) for sid, title in self.sessions]
            yield ListView(*items, id="session-list")
            yield Button("Close (Esc)", id="btn-close")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-close":
            self.dismiss(None)

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        idx = event.list_view.index
        if idx is not None and 0 <= idx < len(self.sessions):
            self.dismiss(self.sessions[idx][0])

    def action_close(self) -> None:
        self.dismiss(None)
