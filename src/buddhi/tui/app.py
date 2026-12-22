"""Textual TUI application mirroring `buddhi-ai` light/dark theme tokens."""

from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Footer, Header, Input, RichLog, Static

from buddhi.config import load_config
from buddhi.tui.themes import BUDDHI_DARK, BUDDHI_LIGHT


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


class BuddhiTuiApp(App[None]):
    """Full-screen Textual coding-agent interface connected to local Buddhi daemon."""

    CSS_PATH = "styles/app.tcss"
    TITLE = "Buddhi"
    SUB_TITLE = "Local LiteRT-LM Agent"
    BINDINGS = [
        Binding("ctrl+t", "toggle_theme", "Theme"),
        Binding("ctrl+n", "new_thread", "New Thread"),
        Binding("ctrl+q", "quit", "Quit"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.register_theme(BUDDHI_DARK)
        self.register_theme(BUDDHI_LIGHT)
        self.cfg = load_config()
        self.theme = "buddhi-light" if self.cfg.theme == "light" else "buddhi-dark"

    def compose(self) -> ComposeResult:
        yield Header()
        model_label = self.cfg.default_model_file.removesuffix(".litertlm")
        yield Static(
            f"Model: {model_label} | Backend: {self.cfg.litert_backend} | Theme: {self.theme}",
            id="status-bar",
        )
        yield RichLog(id="message-log", markup=True, wrap=True)
        yield Input(
            placeholder="Ask Buddhi... (use @file, /goal, /model, /theme, /workflow, /schedule)",
            id="composer",
        )
        yield Footer()

    def on_mount(self) -> None:
        log = self.query_one("#message-log", RichLog)
        log.write(
            "[bold #e05d38]Buddhi:[/] Local agent ready. Use Ctrl+T to toggle light/dark theme."
        )
        self.query_one("#composer", Input).focus()

    def action_toggle_theme(self) -> None:
        self.theme = "buddhi-light" if self.theme == "buddhi-dark" else "buddhi-dark"
        model_label = self.cfg.default_model_file.removesuffix(".litertlm")
        self.query_one("#status-bar", Static).update(
            f"Model: {model_label} | Backend: {self.cfg.litert_backend} | Theme: {self.theme}"
        )

    def action_new_thread(self) -> None:
        log = self.query_one("#message-log", RichLog)
        log.clear()
        log.write("[bold #e05d38]Buddhi:[/] Started a new local thread.")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text:
            return
        event.input.value = ""
        log = self.query_one("#message-log", RichLog)
        if text == "/theme":
            self.action_toggle_theme()
            return
        if text == "/clear":
            self.action_new_thread()
            return
        if text.startswith("/"):
            log.write(f"[bold]Command:[/] {text}")
            return
        log.write(f"[bold]You:[/] {text}")
        log.write(
            "[bold #e05d38]Buddhi:[/] Queued on local daemon "
            f"({self.cfg.daemon_host}:{self.cfg.daemon_port})."
        )
