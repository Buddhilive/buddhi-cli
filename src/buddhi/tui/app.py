"""Textual split-pane thin client for the local Buddhi daemon."""

from __future__ import annotations

import shlex
from typing import Any, ClassVar

from rich.markup import escape
from textual.app import App, ComposeResult  # type: ignore[import-not-found]
from textual.binding import Binding  # type: ignore[import-not-found]
from textual.containers import (  # type: ignore[import-not-found]
    Horizontal,
    Vertical,
    VerticalScroll,
)
from textual.widgets import Input, Static  # type: ignore[import-not-found]

from buddhi.daemon.protocol import (
    DEFAULT_DAEMON_HOST,
    DEFAULT_DAEMON_PORT,
    DEFAULT_MAX_TOKEN_BUDGET,
)
from buddhi.tui.ws_client import ConnectionState, DaemonWSClient

WARN_TOKENS = 5600
FLUSH_TOKENS = 7600
PHASES: tuple[str, ...] = ("context", "reason", "tool", "verify")


def parse_goal_command(raw: str) -> tuple[str, dict[str, Any]]:
    """Parse ``/goal`` lifecycle controls, checks, or task submission."""
    text = raw.strip()
    if text.startswith("/goal"):
        text = text[len("/goal") :].strip()
    if not text:
        return "goal.status", {}

    tokens = shlex.split(text)
    head = tokens[0].lower()
    rest = tokens[1:]

    if head in ("show", "status") and not rest:
        return "goal.status", {}
    if head == "pause" and not rest:
        return "goal.pause", {}
    if head == "resume" and not rest:
        return "goal.resume", {}
    if head == "reopen":
        params: dict[str, Any] = {}
        if rest:
            params["task_id"] = rest[0]
        return "goal.reopen", params
    if head == "clear" and not rest:
        return "goal.clear", {}
    if head == "checks":
        if not rest:
            return "goal.checks", {"action": "show"}
        sub = rest[0].lower()
        if sub in ("show", "confirm", "dismiss", "clear"):
            return "goal.checks", {"action": sub}
        if sub == "add":
            cmd = " ".join(rest[1:]).strip()
            if not cmd:
                raise ValueError("Usage: /goal checks add <command>")
            return "goal.checks", {"action": "add", "cmd": cmd}
        raise ValueError(
            f"Unknown /goal checks action {sub!r}; expected show|add|confirm|dismiss|clear."
        )

    if head in ("set", "start") and rest:
        text = " ".join(rest)

    goal, verify_cmd, target_files = parse_goal_input(text)
    return "task.submit", {
        "goal": goal,
        "verify_cmd": verify_cmd,
        "target_files": target_files,
        "parent_source": "tui",
        "wait": False,
    }


def parse_goal_input(raw: str) -> tuple[str, str, list[str]]:
    """Parse ``/goal <goal> [--verify "<cmd>"] [--files a,b]`` into task.submit args."""
    text = raw.strip()
    if text.startswith("/goal"):
        text = text[len("/goal") :].strip()
    if not text:
        raise ValueError("Goal text cannot be empty.")

    tokens = shlex.split(text)
    goal_parts: list[str] = []
    verify_cmd = "pytest"
    target_files: list[str] = []

    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "--verify" and idx + 1 < len(tokens):
            verify_cmd = tokens[idx + 1]
            idx += 2
            continue
        if tok == "--files" and idx + 1 < len(tokens):
            target_files = [p.strip() for p in tokens[idx + 1].split(",") if p.strip()]
            idx += 2
            continue
        goal_parts.append(tok)
        idx += 1

    goal = " ".join(goal_parts).strip()
    if not goal:
        raise ValueError("Goal text cannot be empty.")
    return goal, verify_cmd, target_files


def context_pressure_state(used: int, budget: int = DEFAULT_MAX_TOKEN_BUDGET) -> str:
    """Return ``normal``, ``warning`` (>=70%), or ``flush`` (>=95%)."""
    warn_at = int(budget * 0.70)
    flush_at = int(budget * 0.95)
    if used >= flush_at:
        return "flush"
    if used >= warn_at:
        return "warning"
    return "normal"


class ContextMeterWidget(Static):
    """Header showing live ``used / 8000`` token usage and threshold indicator."""

    def __init__(self, budget: int = DEFAULT_MAX_TOKEN_BUDGET) -> None:
        super().__init__(id="context-meter")
        self.used = 0
        self.budget = budget
        self.session_id = "none"
        self.conn_state: ConnectionState = "connecting"

    def on_mount(self) -> None:
        self.refresh_display()

    def update_state(
        self,
        *,
        used: int | None = None,
        budget: int | None = None,
        session_id: str | None = None,
        conn_state: ConnectionState | None = None,
    ) -> None:
        if used is not None:
            self.used = max(0, used)
        if budget is not None and budget > 0:
            self.budget = budget
        if session_id is not None:
            self.session_id = session_id
        if conn_state is not None:
            self.conn_state = conn_state
        self.refresh_display()

    def refresh_display(self) -> None:
        pressure = context_pressure_state(self.used, self.budget)
        self.remove_class("pressure-normal", "pressure-warning", "pressure-flush")
        self.add_class(f"pressure-{pressure}")

        bar_width = 24
        ratio = min(1.0, self.used / max(1, self.budget))
        filled = round(ratio * bar_width)
        bar = "#" * filled + "-" * (bar_width - filled)
        tag = ""
        if pressure == "flush":
            tag = " [FLUSH >=95%]"
        elif pressure == "warning":
            tag = " [WARN >=70%]"

        text = (
            f"BuddhiAI TUI | [{bar}] {self.used}/{self.budget} tokens{tag}"
            f" | session={self.session_id} | {self.conn_state.upper()}"
        )
        self.update(escape(text))


class BuddhiTUIApp(App[None]):
    """Split-pane Textual client for the local Buddhi daemon."""

    CSS = """
    Screen {
        layout: vertical;
    }
    #context-meter {
        height: 3;
        padding: 1 2;
        background: #2a303f;
        color: #e5e5e5;
        text-style: bold;
    }
    #context-meter.pressure-warning {
        background: #92400e;
        color: #fef3c7;
    }
    #context-meter.pressure-flush {
        background: #991b1b;
        color: #fee2e2;
    }
    #disconnected-banner {
        display: none;
        height: auto;
        padding: 0 2;
        background: #7f1d1d;
        color: #fee2e2;
        text-style: bold;
    }
    #disconnected-banner.visible {
        display: block;
    }
    #main-split {
        height: 1fr;
    }
    #stream-pane {
        width: 2fr;
        border: solid #3d4354;
        padding: 0 1;
    }
    #meta-pane {
        width: 1fr;
        border: solid #3d4354;
        padding: 1 2;
    }
    .phase-box {
        border: tall #3d4354;
        margin-bottom: 1;
        padding: 0 1;
        height: auto;
    }
    #goal-input {
        height: 3;
        dock: bottom;
    }
    #verify-footer {
        height: 2;
        padding: 0 2;
        background: #1c2433;
        color: #e5e5e5;
        dock: bottom;
    }
    #verify-footer.status-passed {
        background: #065f46;
        color: #d1fae5;
    }
    #verify-footer.status-escalated, #verify-footer.status-failed {
        background: #991b1b;
        color: #fee2e2;
    }
    #verify-footer.status-running {
        background: #1e3a8a;
        color: #dbeafe;
    }
    """

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("q", "quit", "Quit"),
        Binding("r", "reconnect", "Reconnect"),
    ]

    def __init__(
        self,
        host: str = DEFAULT_DAEMON_HOST,
        port: int = DEFAULT_DAEMON_PORT,
        *,
        client: DaemonWSClient | None = None,
    ) -> None:
        super().__init__()
        self.host = host
        self.port = port
        self._owns_client = client is None
        self.client = (
            client
            if client is not None
            else DaemonWSClient(
                host=host,
                port=port,
                on_notification=self.handle_notification,
                on_state_change=self.handle_state_change,
            )
        )
        if client is not None:
            client.on_notification = self.handle_notification
            client.on_state_change = self.handle_state_change

        self.phase_logs: dict[str, list[str]] = {p: [] for p in PHASES}
        self.warnings: list[str] = []
        self.active_task_id: str | None = None
        self.active_verify_cmd: str = "-"
        self.verification_status: str = "PENDING"

    def compose(self) -> ComposeResult:
        yield ContextMeterWidget(budget=self.client.max_token_budget)
        yield Static(
            "DAEMON DISCONNECTED — waiting to reconnect...",
            id="disconnected-banner",
            markup=False,
        )
        with Horizontal(id="main-split"):
            with VerticalScroll(id="stream-pane"):
                for phase in PHASES:
                    yield Static(
                        f"[{phase.upper()}]\n(waiting)",
                        id=f"phase-{phase}",
                        classes="phase-box",
                        markup=False,
                    )
            with Vertical(id="meta-pane"):
                yield Static(
                    "Task: -\nVerify: -\nWarnings: 0", id="task-meta", markup=False
                )
        yield Static(
            "STATUS: PENDING | Press q to quit, r to reconnect",
            id="verify-footer",
            markup=False,
        )
        yield Input(
            placeholder='/goal Fix bug --verify "pytest" --files src/app.py',
            id="goal-input",
        )

    async def on_mount(self) -> None:
        if self._owns_client:
            await self.client.start()

    async def on_unmount(self) -> None:
        if self._owns_client:
            await self.client.close()

    def action_reconnect(self) -> None:
        self.client.request_reconnect()

    def handle_state_change(self, state: ConnectionState, detail: str) -> None:
        meter = self.query_one("#context-meter", ContextMeterWidget)
        meter.update_state(
            conn_state=state,
            session_id=self.client.session_id or "none",
            budget=self.client.max_token_budget,
        )
        banner = self.query_one("#disconnected-banner", Static)
        if state == "connected":
            banner.remove_class("visible")
        else:
            banner.update(f"DAEMON {state.upper()}: {escape(detail)}")
            banner.add_class("visible")

    def handle_notification(self, method: str, params: dict[str, Any]) -> None:
        if method == "task.stream":
            phase = str(params.get("phase", "reason"))
            if phase not in self.phase_logs:
                phase = "reason"
            token_usage = int(params.get("token_usage", 0))
            log_line = str(params.get("log_line", ""))
            task_id = params.get("task_id")
            if isinstance(task_id, str) and task_id:
                self.active_task_id = task_id

            self.phase_logs[phase].append(log_line)
            if len(self.phase_logs[phase]) > 200:
                self.phase_logs[phase] = self.phase_logs[phase][-200:]

            phase_widget = self.query_one(f"#phase-{phase}", Static)
            rendered = f"[{phase.upper()}]\n" + "\n".join(self.phase_logs[phase])
            phase_widget.update(rendered)

            meter = self.query_one("#context-meter", ContextMeterWidget)
            meter.update_state(used=token_usage)

            if phase == "verify":
                upper = log_line.upper()
                if "PASSED" in upper:
                    self._set_verification_status("PASSED")
                elif "ESCALATED" in upper:
                    self._set_verification_status("ESCALATED")
                elif "FAILED" in upper:
                    self._set_verification_status("FAILED")
                else:
                    self._set_verification_status("RUNNING")
            elif self.verification_status == "PENDING":
                self._set_verification_status("RUNNING")
            self._refresh_meta()
            return

        if method == "server.warning":
            message = str(params.get("message", "Context warning"))
            self.warnings.append(message)
            active_tokens = params.get("active_tokens")
            if isinstance(active_tokens, int):
                meter = self.query_one("#context-meter", ContextMeterWidget)
                meter.update_state(used=active_tokens)
            self._refresh_meta()

    def _set_verification_status(self, status: str) -> None:
        self.verification_status = status
        footer = self.query_one("#verify-footer", Static)
        footer.remove_class(
            "status-pending",
            "status-running",
            "status-passed",
            "status-escalated",
            "status-failed",
        )
        footer.add_class(f"status-{status.lower()}")
        footer.update(
            f"STATUS: {status} | task={self.active_task_id or '-'} | Press q to quit, r to reconnect"
        )

    def _refresh_meta(self) -> None:
        meta = self.query_one("#task-meta", Static)
        warn_lines = "\n".join(f"- {w}" for w in self.warnings[-5:]) or "(none)"
        meta.update(
            f"Task: {self.active_task_id or '-'}\n"
            f"Verify: {self.active_verify_cmd}\n"
            f"Warnings ({len(self.warnings)}):\n{warn_lines}"
        )

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        raw = event.value.strip()
        event.input.value = ""
        if not raw:
            return
        try:
            method, params = parse_goal_command(raw)
        except ValueError as exc:
            self.warnings.append(str(exc))
            self._refresh_meta()
            return

        if method == "task.submit":
            self.active_verify_cmd = str(params.get("verify_cmd", "pytest"))
            params["session_id"] = self.client.session_id
            self._set_verification_status("RUNNING")
            self._refresh_meta()

        try:
            result = await self.client.request(method, params)
            if method == "task.submit":
                if isinstance(result, dict) and isinstance(result.get("task_id"), str):
                    self.active_task_id = result["task_id"]
            elif method == "goal.pause":
                self._set_verification_status("PAUSED")
            elif method == "goal.resume" or method == "goal.reopen":
                self._set_verification_status("RUNNING")
            elif method == "goal.clear":
                self.active_task_id = None
                self._set_verification_status("CLEARED")
            elif method in ("goal.status", "goal.checks"):
                self.warnings.append(f"{method}: {result}")
            self._refresh_meta()
        except Exception as exc:  # noqa: BLE001
            self.warnings.append(f"{method} failed: {exc}")
            if method == "task.submit":
                self._set_verification_status("FAILED")
            self._refresh_meta()
