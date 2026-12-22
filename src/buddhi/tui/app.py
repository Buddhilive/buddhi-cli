"""Textual TUI application mirroring `buddhi-ai` light/dark theme tokens."""

from __future__ import annotations

from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import Footer, Header, Input

from buddhi.agents_loader.discovery import discover_agents_assets
from buddhi.config import load_config
from buddhi.tui.rpc_bridge import TuiRpcBridge
from buddhi.tui.screens import ApprovalModal, InspectorModal, SessionModal
from buddhi.tui.themes import BUDDHI_DARK, BUDDHI_LIGHT
from buddhi.tui.widgets import ComposerInput, MessageLog, StatusBar

__all__ = ["ApprovalModal", "BuddhiTuiApp"]


class BuddhiTuiApp(App[None]):
    """Full-screen Textual coding-agent interface connected to local Buddhi daemon."""

    CSS_PATH = "styles/app.tcss"
    TITLE = "Buddhi"
    SUB_TITLE = "Local LiteRT-LM Agent"
    BINDINGS = [
        Binding("ctrl+t", "toggle_theme", "Theme"),
        Binding("ctrl+n", "new_thread", "New Thread"),
        Binding("ctrl+s", "open_sessions", "Sessions"),
        Binding("ctrl+i", "open_inspector", "Inspector"),
        Binding("ctrl+q", "quit", "Quit"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.register_theme(BUDDHI_DARK)
        self.register_theme(BUDDHI_LIGHT)
        self.cfg = load_config()
        self.theme = "buddhi-light" if self.cfg.theme == "light" else "buddhi-dark"
        self.bridge = TuiRpcBridge(self.cfg)

    def compose(self) -> ComposeResult:
        yield Header()
        model_label = self.cfg.default_model_file.removesuffix(".litertlm")
        yield StatusBar(
            model=model_label,
            backend=self.cfg.litert_backend,
            theme=self.theme,
        )
        yield MessageLog()
        yield ComposerInput()
        yield Footer()

    def on_mount(self) -> None:
        log = self.query_one("#message-log", MessageLog)
        log.append_assistant("Local agent ready. Use Ctrl+T to toggle light/dark theme.")
        self.query_one("#composer", Input).focus()

    def action_toggle_theme(self) -> None:
        self.theme = "buddhi-light" if self.theme == "buddhi-dark" else "buddhi-dark"
        self.query_one("#status-bar", StatusBar).update_state(theme=self.theme)

    def action_new_thread(self) -> None:
        log = self.query_one("#message-log", MessageLog)
        log.clear()
        log.append_assistant("Started a new local thread.")

    def action_open_sessions(self) -> None:
        self.push_screen(SessionModal())

    def action_open_inspector(self) -> None:
        assets = discover_agents_assets(Path.cwd())
        summary = (
            f"Workspace: {Path.cwd()}\n"
            f"Skills: {len(assets.skills)}\n"
            f"Rules: {len(assets.rules)}\n"
            f"MCP servers: {len(assets.mcp_servers)}"
        )
        self.push_screen(InspectorModal(summary))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text:
            return
        event.input.value = ""
        log = self.query_one("#message-log", MessageLog)
        if text == "/theme":
            self.action_toggle_theme()
            return
        if text == "/clear":
            self.action_new_thread()
            return
        if text == "/sessions":
            self.action_open_sessions()
            return
        if text == "/inspect":
            self.action_open_inspector()
            return
        if text.startswith("/goal"):
            objective = text.removeprefix("/goal").strip()
            log.append_system("Goal", objective or "(use: /goal <objective>)")
            return
        if text.startswith("/workflow"):
            title = text.removeprefix("/workflow").strip()
            log.append_system("Workflow (Paper2Code)", title or "(use: /workflow <paper-title>)")
            return
        if text.startswith("/schedule"):
            expr = text.removeprefix("/schedule").strip()
            log.append_system("Schedule", expr or "(use: /schedule <cron-expr>)")
            return
        if text.startswith("/"):
            log.write(f"[bold]Command:[/] {text}")
            return
        log.append_user(text)
        log.append_assistant(
            f"Queued on local daemon ({self.cfg.daemon_host}:{self.cfg.daemon_port})."
        )
