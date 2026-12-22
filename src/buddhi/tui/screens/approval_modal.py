"""Focus-trapped approval modal screen (1/a allow once, 2/s session, 3/d/Esc deny)."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static


class ApprovalModal(ModalScreen[str]):
    """Focus-trapped approval prompt (1/a allow once, 2/s session, 3/d/Esc deny)."""

    BINDINGS = [
        Binding("1,a", "allow_once", "Allow once"),
        Binding("2,s", "allow_session", "Allow session"),
        Binding("3,d,escape", "deny", "Deny"),
    ]

    def __init__(self, tool_name: str, risk_level: str, args_summary: str) -> None:
        super().__init__()
        self.tool_name = tool_name
        self.risk_level = risk_level
        self.args_summary = args_summary

    def compose(self) -> ComposeResult:
        with Vertical(id="approval-dialog"):
            yield Static(f"Approval required: {self.tool_name} ({self.risk_level})")
            yield Static(self.args_summary)
            yield Button("1/a Allow once", id="btn-once", variant="primary")
            yield Button("2/s Allow for session", id="btn-session")
            yield Button("3/d Deny (Esc)", id="btn-deny", variant="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-once":
            self.dismiss("approved_once")
        elif event.button.id == "btn-session":
            self.dismiss("approved_session")
        else:
            self.dismiss("denied")

    def action_allow_once(self) -> None:
        self.dismiss("approved_once")

    def action_allow_session(self) -> None:
        self.dismiss("approved_session")

    def action_deny(self) -> None:
        self.dismiss("denied")
