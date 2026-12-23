"""Inline approval card widget for keyboard-accessible tool permission decisions."""

from __future__ import annotations

from collections.abc import Callable

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Static


class ApprovalView(Vertical):
    """Inline approval card rendered in the transcript without blocking navigation."""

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
        yield Static(
            f"[bold]Approval required[/]  •  {self._tool_name}  [{self._risk_level}]",
            markup=True,
        )
        yield Static(self._summary)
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

    def on_button_pressed(self, event: Button.Pressed) -> None:
        mapping = {
            "approve-once": "approved_once",
            "approve-session": "approved_session",
            "deny": "denied",
        }
        decision = mapping.get(event.button.id or "")
        if decision:
            self.decide(decision)
