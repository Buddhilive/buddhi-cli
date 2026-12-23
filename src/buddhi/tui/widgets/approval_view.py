"""Inline approval card widget for keyboard-accessible tool permission decisions."""

from __future__ import annotations

from collections.abc import Callable

from rich.markup import escape
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Static


class ApprovalView(Vertical, can_focus=True):
    """Inline approval card rendered in the transcript without blocking navigation."""

    BINDINGS = [
        Binding("a,1", "approve_once", "Approve once"),
        Binding("s,2", "approve_session", "Approve session"),
        Binding("d,3,escape", "deny", "Deny"),
    ]

    def __init__(
        self,
        tool_name: str,
        risk_level: str,
        summary: str,
        on_decision: Callable[[str], None],
    ) -> None:
        super().__init__(classes="approval-inline")
        self._tool_name = tool_name
        self._risk_level = risk_level
        self._summary = summary
        self._on_decision = on_decision
        self._resolved = False

    def compose(self) -> ComposeResult:
        tool = escape(self._tool_name)
        risk = escape(self._risk_level)
        yield Static(
            f"[bold]Approval required[/]  •  {tool}  \\[{risk}]",
            markup=True,
        )
        yield Static(self._summary, markup=False)
        with Horizontal(classes="approval-inline-actions"):
            yield Button("Approve once (a)", id="approve-once", variant="primary")
            yield Button("Approve session (s)", id="approve-session")
            yield Button("Deny (d)", id="deny", variant="error")

    def decide(self, decision: str) -> None:
        if self._resolved:
            return
        self._resolved = True
        self._on_decision(decision)
        self.remove()

    def action_approve_once(self) -> None:
        self.decide("approved_once")

    def action_approve_session(self) -> None:
        self.decide("approved_session")

    def action_deny(self) -> None:
        self.decide("denied")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        mapping = {
            "approve-once": "approved_once",
            "approve-session": "approved_session",
            "deny": "denied",
        }
        decision = mapping.get(event.button.id or "")
        if decision:
            self.decide(decision)
