"""Textual TUI application mirroring `buddhi-ai` light/dark theme tokens."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import Footer, Header, Input, Static

from buddhi.agents_loader.discovery import discover_agents_assets
from buddhi.config import load_config
from buddhi.tui.rpc_bridge import TuiRpcBridge
from buddhi.tui.screens import ApprovalModal, InspectorModal, MainScreen, SessionModal
from buddhi.tui.themes import BUDDHI_DARK, BUDDHI_LIGHT
from buddhi.tui.widgets import ComposerInput, MessageLog, StatusBar, ToolCard

__all__ = ["ApprovalModal", "BuddhiTuiApp", "MainScreen", "ToolCard"]


class BuddhiTuiApp(App[None]):
    """Full-screen Textual coding-agent interface connected to local Buddhi daemon."""

    CSS_PATH = "styles/app.tcss"
    TITLE = "Buddhi"
    SUB_TITLE = "Local LiteRT-LM Agent"
    BINDINGS = [
        Binding("ctrl+k", "focus_composer", "Command"),
        Binding("ctrl+t", "toggle_theme", "Theme"),
        Binding("ctrl+n", "new_thread", "New Thread"),
        Binding("ctrl+s", "open_sessions", "Sessions"),
        Binding("ctrl+i", "open_inspector", "Inspector"),
        Binding("escape", "interrupt_turn", "Stop"),
        Binding("ctrl+q", "quit", "Quit"),
    ]

    def __init__(self, *, bridge: TuiRpcBridge | None = None) -> None:
        super().__init__()
        self.register_theme(BUDDHI_DARK)
        self.register_theme(BUDDHI_LIGHT)
        self.cfg = load_config()
        self.theme = "buddhi-light" if self.cfg.theme == "light" else "buddhi-dark"
        self.bridge = bridge or TuiRpcBridge(self.cfg, on_event=self._handle_rpc_event)
        if bridge is not None and bridge.on_event is None:
            bridge.on_event = self._handle_rpc_event
        self.active_thread_id: str | None = None
        self.active_turn_id: str | None = None
        self._stream_chunks: list[str] = []
        self._bg_tasks: set[asyncio.Task[Any]] = set()

    def _spawn(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)
        return task

    def compose(self) -> ComposeResult:
        yield Header()
        model_label = self.cfg.default_model_file.removesuffix(".litertlm")
        yield StatusBar(
            model=model_label,
            backend=self.cfg.litert_backend,
            theme=self.theme,
        )
        yield MessageLog()
        yield Static("", id="suggestions-bar")
        yield ComposerInput()
        yield Footer()

    def on_mount(self) -> None:
        log = self.query_one("#message-log", MessageLog)
        log.append_assistant("Local agent ready. Use Ctrl+T to toggle light/dark theme.")
        self.query_one("#composer", Input).focus()
        self._spawn(self._connect_daemon())

    async def on_unmount(self) -> None:
        for task in list(self._bg_tasks):
            task.cancel()
        await self.bridge.close()

    async def _connect_daemon(self) -> None:
        connected = await self.bridge.connect()
        if connected:
            log = self.query_one("#message-log", MessageLog)
            log.append_system(
                "Daemon",
                f"Connected to {self.cfg.daemon_host}:{self.cfg.daemon_port}",
            )

    async def _handle_rpc_event(self, method: str, params: dict[str, Any]) -> None:
        log = self.query_one("#message-log", MessageLog)
        if method == "item.delta":
            turn_id = params.get("turn_id")
            if isinstance(turn_id, str) and turn_id:
                self.active_turn_id = turn_id
            delta = str(params.get("delta") or "")
            if delta:
                self._stream_chunks.append(delta)
                log.append_delta(delta)
        elif method == "task.stream" and params.get("phase") == "tool":
            log.append_tool_card(
                str(params.get("log_line") or "tool"),
                f"Tokens: {params.get('token_usage', 0)}",
                status="running",
            )
        elif method == "replay.gap":
            if self.active_thread_id:
                self._spawn(self._resume_thread(self.active_thread_id))
        elif method == "approval.requested":
            approval_id = str(params.get("approval_id") or "")
            tool_name = str(params.get("tool_name") or "tool")
            risk_level = str(params.get("risk_level") or "mutating_workspace")
            summary = str(params.get("args_summary") or "")
            turn_id = params.get("turn_id")
            call_id = params.get("call_id")
            args_hash = params.get("args_hash")

            def _on_decision(decision: str | None) -> None:
                resolved = decision or "denied"
                self._spawn(
                    self.bridge.call(
                        "approval/respond",
                        {
                            "approval_id": approval_id,
                            "decision": resolved,
                            "turn_id": turn_id,
                            "call_id": call_id,
                            "args_hash": args_hash,
                        },
                    )
                )

            self.push_screen(ApprovalModal(tool_name, risk_level, summary), _on_decision)
        elif method == "server.warning":
            log.append_system("Warning", str(params.get("message") or params.get("code") or ""))
        elif method == "goal.updated":
            state = str(params.get("state") or "")
            log.append_system("Goal", f"State -> {state}")
        elif method == "workflow.updated":
            stage = str(params.get("stage") or params.get("status") or "")
            log.append_system("Workflow", f"Status: {stage}")

    def action_focus_composer(self) -> None:
        self.query_one("#composer", Input).focus()

    def action_toggle_theme(self) -> None:
        self.theme = "buddhi-light" if self.theme == "buddhi-dark" else "buddhi-dark"
        self.query_one("#status-bar", StatusBar).update_state(theme=self.theme)

    def action_new_thread(self) -> None:
        self.active_thread_id = None
        self.active_turn_id = None
        log = self.query_one("#message-log", MessageLog)
        log.clear()
        log.append_assistant("Started a new local thread.")

    def action_interrupt_turn(self) -> None:
        if self.bridge.connected and self.active_turn_id:
            turn_id = self.active_turn_id
            self._spawn(self._send_interrupt(turn_id))

    async def _send_interrupt(self, turn_id: str) -> None:
        try:
            await self.bridge.call("turn/interrupt", {"turn_id": turn_id})
            self.query_one("#message-log", MessageLog).append_system(
                "Turn", f"Interrupt requested for {turn_id}"
            )
        except Exception as exc:
            self.query_one("#message-log", MessageLog).append_system("Error", str(exc))

    def action_open_sessions(self) -> None:
        if not self.bridge.connected:
            self.push_screen(SessionModal())
            return
        self._spawn(self._load_and_open_sessions())

    async def _load_and_open_sessions(self) -> None:
        try:
            res = await self.bridge.call("thread/list", {"limit": 30})
            threads = res.get("threads") or []
            sessions = [(str(t["id"]), str(t.get("title") or "(untitled)")) for t in threads]
        except Exception:
            sessions = []

        def _on_pick(selected_id: str | None) -> None:
            if selected_id:
                self.active_thread_id = selected_id
                self._spawn(self._resume_thread(selected_id))

        self.push_screen(SessionModal(sessions), _on_pick)

    async def _resume_thread(self, thread_id: str) -> None:
        log = self.query_one("#message-log", MessageLog)
        log.clear()
        try:
            res = await self.bridge.call("thread/get", {"thread_id": thread_id})
            for item in res.get("items") or []:
                itype = item.get("item_type")
                content = str(item.get("content_text") or "")
                if itype == "user_message":
                    log.append_user(content)
                elif itype == "assistant_message":
                    log.append_assistant(content)
            log.append_system("Session", f"Resumed thread {thread_id}")
        except Exception as exc:
            log.append_system("Error", f"Could not resume {thread_id}: {exc}")

    def action_open_inspector(self) -> None:
        assets = discover_agents_assets(Path.cwd())
        summary = (
            f"Workspace: {Path.cwd()}\n"
            f"Daemon: {'connected' if self.bridge.connected else 'offline'}\n"
            f"Active thread: {self.active_thread_id or 'none'}\n"
            f"Skills: {len(assets.skills)}\n"
            f"Rules: {len(assets.rules)}\n"
            f"MCP servers: {len(assets.mcp_servers)}"
        )
        self.push_screen(InspectorModal(summary))

    async def _ensure_thread(self, title: str) -> str:
        if self.active_thread_id:
            return self.active_thread_id
        created = await self.bridge.call(
            "thread/create", {"title": title[:60], "source": "tui"}
        )
        self.active_thread_id = str(created["id"])
        return self.active_thread_id

    async def _dispatch_prompt(self, text: str) -> None:
        log = self.query_one("#message-log", MessageLog)
        if not self.bridge.connected:
            log.append_assistant(
                f"Daemon offline ({self.cfg.daemon_host}:{self.cfg.daemon_port}). "
                "Start with `buddhi serve`."
            )
            return
        self._stream_chunks.clear()
        try:
            thread_id = await self._ensure_thread(text)
            res = await self.bridge.call(
                "turn/start",
                {"thread_id": thread_id, "prompt": text, "workspace": str(Path.cwd())},
            )
            self.active_turn_id = None
            log.end_stream()
            final_text = str(res.get("final_text") or "")
            if not self._stream_chunks and final_text:
                log.append_assistant(final_text)
            elif res.get("status") == "error":
                log.append_system("Error", str(res.get("error") or "Turn failed"))
        except Exception as exc:
            self.active_turn_id = None
            log.append_system("Error", str(exc))

    async def _dispatch_slash(self, cmd: str, arg: str) -> None:
        log = self.query_one("#message-log", MessageLog)
        if not self.bridge.connected:
            log.append_system(cmd, arg or f"(daemon offline; start `buddhi serve` to run {cmd})")
            return
        try:
            if cmd == "/goal":
                if not arg:
                    log.append_system("Goal", "(use: /goal <objective>)")
                    return
                thread_id = await self._ensure_thread(f"Goal: {arg}")
                res = await self.bridge.call(
                    "thread/goal/set", {"thread_id": thread_id, "objective": arg}
                )
                goal_obj = res.get("goal") if isinstance(res.get("goal"), dict) else res
                log.append_system("Goal", f"Set ({goal_obj.get('id')}): {arg}")
            elif cmd == "/workflow":
                if not arg:
                    log.append_system("Workflow (Paper2Code)", "(use: /workflow <paper-title>)")
                    return
                res = await self.bridge.call("workflow/run", {"title": arg, "dry_run": False})
                wf_obj = res.get("workflow") if isinstance(res.get("workflow"), dict) else res
                log.append_system(
                    "Workflow (Paper2Code)", f"{wf_obj.get('id')} -> {wf_obj.get('status')}"
                )
            elif cmd == "/schedule":
                if not arg:
                    log.append_system("Schedule", "(use: /schedule <cron-expr>)")
                    return
                res = await self.bridge.call(
                    "automation/create",
                    {
                        "name": f"TUI Schedule ({arg})",
                        "schedule_kind": "cron",
                        "schedule_expr": arg,
                        "target_kind": "prompt",
                        "target_payload": {"prompt": arg},
                    },
                )
                auto_obj = (
                    res.get("automation") if isinstance(res.get("automation"), dict) else res
                )
                log.append_system("Schedule", f"Created automation {auto_obj.get('id')}")
            elif cmd == "/model":
                res = await self.bridge.call("model/status")
                log.append_system(
                    "Model",
                    f"{res.get('default_model')} ({res.get('backend')}, "
                    f"healthy={res.get('healthy')})",
                )
        except Exception as exc:
            log.append_system("Error", str(exc))

    def on_input_changed(self, event: Input.Changed) -> None:
        composer = self.query_one("#composer", ComposerInput)
        bar = self.query_one("#suggestions-bar", Static)
        hints = composer.suggestions(Path.cwd())
        bar.update("Suggestions: " + "  ".join(hints[:6]) if hints else "")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.query_one("#suggestions-bar", Static).update("")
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
        for prefix in ("/goal", "/workflow", "/schedule", "/model"):
            if text == prefix or text.startswith(f"{prefix} "):
                arg = text.removeprefix(prefix).strip()
                self._spawn(self._dispatch_slash(prefix, arg))
                return
        if text.startswith("/"):
            log.write(f"[bold]Command:[/] {text}")
            return
        log.append_user(text)
        self._spawn(self._dispatch_prompt(text))
