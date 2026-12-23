"""Textual interactive TUI application for Buddhi CLI (`buddhi tui`)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.timer import Timer
from textual.widgets import Static

from buddhi.config import load_config
from buddhi.tui.commands import (
    SlashCommand,
    build_command_registry,
    filter_commands,
)
from buddhi.tui.controller import TuiController
from buddhi.tui.events import normalize_rpc_event
from buddhi.tui.rpc_bridge import TuiRpcBridge
from buddhi.tui.screens.approval_modal import ApprovalModal
from buddhi.tui.screens.inspector_modal import InspectorModal
from buddhi.tui.screens.main_screen import KEY_HINTS
from buddhi.tui.screens.session_modal import SessionModal
from buddhi.tui.themes import BUDDHI_DARK, BUDDHI_LIGHT
from buddhi.tui.widgets import (
    ComposerInput,
    MessageLog,
    StatusBar,
)
from buddhi.tui.widgets.approval_view import ApprovalView
from buddhi.tui.widgets.palette import CommandPalette
from buddhi.tui.widgets.picker import PickerItem, PickerModal

__all__ = ["ApprovalModal", "BuddhiTuiApp"]


class BuddhiTuiApp(App[None]):
    """Keyboard-first Textual TUI connected to the local Buddhi daemon."""

    CSS_PATH = "styles/app.tcss"
    TITLE = "Buddhi CLI"
    BINDINGS = [
        Binding("ctrl+t", "toggle_theme", "Theme"),
        Binding("ctrl+k", "open_sessions", "Sessions"),
        Binding("ctrl+i", "open_inspector", "Inspect"),
        Binding("escape", "interrupt", "Interrupt"),
        Binding("ctrl+q", "quit", "Quit"),
    ]

    def __init__(self, bridge: TuiRpcBridge | None = None) -> None:
        super().__init__()
        self.register_theme(BUDDHI_DARK)
        self.register_theme(BUDDHI_LIGHT)
        self.cfg = load_config()
        self.theme = "buddhi-light" if self.cfg.theme == "light" else "buddhi-dark"
        self.bridge = bridge or TuiRpcBridge(self.cfg, on_event=self._handle_rpc_event)
        if bridge is not None and bridge.on_event is None:
            bridge.on_event = self._handle_rpc_event
        self.controller = TuiController()
        self.commands: list[SlashCommand] = build_command_registry(Path.cwd())
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        self._spinner_timer: Timer | None = None
        self._closing = False

    @property
    def active_thread_id(self) -> str | None:
        return self.controller.active_thread_id

    @active_thread_id.setter
    def active_thread_id(self, value: str | None) -> None:
        self.controller.active_thread_id = value

    @property
    def active_turn_id(self) -> str | None:
        return self.controller.active_turn_id

    @active_turn_id.setter
    def active_turn_id(self, value: str | None) -> None:
        self.controller.active_turn_id = value

    def _spawn(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)
        return task

    def compose(self) -> ComposeResult:
        yield StatusBar(
            model=self.cfg.resolved_model_id,
            backend=self.cfg.litert_backend,
            theme=self.theme,
            daemon_state="connecting",
        )
        yield MessageLog()
        yield Static("", id="waiting-indicator", classes="hidden")
        yield CommandPalette()
        yield Static("", id="suggestions-bar", classes="hidden")
        with Vertical(id="composer-wrap"):
            yield ComposerInput()
        yield Static(KEY_HINTS, id="key-hints")

    def on_mount(self) -> None:
        log = self.query_one("#message-log", MessageLog)
        log.append_assistant("Local agent ready. Type `/` for commands or `Ctrl+T` for theme.")
        self.query_one("#composer", ComposerInput).focus()
        self._spinner_timer = self.set_interval(0.12, self._on_spinner_tick)
        self._spawn(self._connect_daemon())

    async def on_unmount(self) -> None:
        self._closing = True
        if self._spinner_timer is not None:
            self._spinner_timer.stop()
        for task in list(self._bg_tasks):
            task.cancel()
        await self.bridge.close()

    def _on_spinner_tick(self) -> None:
        if self._closing or not self.controller.waiting:
            return
        indicators = self.query("#waiting-indicator")
        if not indicators:
            return
        indicators.first(Static).update(self.controller.tick_spinner())

    def _set_waiting(self, waiting: bool, label: str = "Thinking...") -> None:
        if not waiting:
            self.controller.stop_waiting()
        if self._closing:
            return
        indicators = self.query("#waiting-indicator")
        if not indicators:
            return
        indicator = indicators.first(Static)
        if waiting:
            indicator.update(self.controller.start_waiting(label))
            indicator.remove_class("hidden")
        else:
            indicator.update("")
            indicator.add_class("hidden")

    async def _connect_daemon(self) -> None:
        bar = self.query_one("#status-bar", StatusBar)
        log = self.query_one("#message-log", MessageLog)
        if hasattr(self.bridge, "connect_with_status"):
            connected, error = await self.bridge.connect_with_status()
        else:
            connected = await self.bridge.connect()
            error = None
        if connected:
            bar.update_state(daemon_state="ready", daemon_detail=None)
            log.append_system(
                "Daemon",
                f"Connected to {self.cfg.daemon_host}:{self.cfg.daemon_port}",
            )
        else:
            reason = error or "Daemon unreachable"
            bar.update_state(daemon_state="error", daemon_detail=reason)
            log.append_system("Daemon offline", reason)

    async def _handle_rpc_event(self, method: str, params: dict[str, Any]) -> None:
        ev = normalize_rpc_event(method, params)
        log = self.query_one("#message-log", MessageLog)
        if ev.turn_id:
            self.controller.active_turn_id = ev.turn_id

        if ev.kind == "delta":
            self.controller.record_delta(ev.text)
            log.append_delta(ev.text)
        elif ev.kind == "tool":
            log.append_tool_card(
                ev.tool_name,
                f"Tokens: {ev.token_usage}",
                status=ev.status or "running",
            )
        elif ev.kind == "replay_gap":
            if self.controller.active_thread_id:
                self._spawn(self._resume_thread(self.controller.active_thread_id))
        elif ev.kind == "approval":
            raw = ev.raw or {}
            approval_id = str(raw.get("approval_id") or "")
            turn_id = raw.get("turn_id")
            call_id = raw.get("call_id")
            args_hash = raw.get("args_hash")

            def _on_decision(decision: str) -> None:
                self._spawn(
                    self._send_approval_response(
                        approval_id=approval_id,
                        decision=decision,
                        turn_id=turn_id,
                        call_id=call_id,
                        args_hash=args_hash,
                    )
                )
                if not self._closing:
                    composers = self.query("#composer")
                    if composers:
                        composers.first(ComposerInput).focus()

            view = ApprovalView(ev.tool_name, ev.status, ev.text, _on_decision)
            await log.mount(view)
            log.scroll_end(animate=False)
            view.focus()
        elif ev.kind == "turn_done":
            self._set_waiting(False)
            log.end_stream()
        elif ev.kind == "error":
            self._set_waiting(False)
            log.append_system("Error", ev.text)
        elif ev.kind == "warning":
            log.append_system("Warning", ev.text)

    def action_toggle_theme(self) -> None:
        self.theme = "buddhi-light" if self.theme == "buddhi-dark" else "buddhi-dark"
        self.query_one("#status-bar", StatusBar).update_state(theme=self.theme)

    def action_interrupt(self) -> None:
        palette = self.query_one("#palette-list", CommandPalette)
        if not palette.has_class("hidden"):
            palette.hide()
            return
        self._set_waiting(False)
        log = self.query_one("#message-log", MessageLog)
        if self.controller.active_turn_id and self.bridge.connected:
            turn_id = self.controller.active_turn_id
            log.append_system("Interrupt", f"Sending interrupt for turn {turn_id}")
            self._spawn(self._send_interrupt(turn_id))
        else:
            log.append_system("Interrupt", "No active turn to interrupt.")

    async def _send_approval_response(
        self,
        *,
        approval_id: str,
        decision: str,
        turn_id: Any,
        call_id: Any,
        args_hash: Any,
    ) -> None:
        try:
            await self.bridge.call(
                "approval/respond",
                {
                    "approval_id": approval_id,
                    "decision": decision,
                    "turn_id": turn_id,
                    "call_id": call_id,
                    "args_hash": args_hash,
                },
            )
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            if not self._closing:
                logs = self.query("#message-log")
                if logs:
                    logs.first(MessageLog).append_system(
                        "Approval error", "Timed out waiting for daemon response."
                    )
        except Exception as exc:
            if not self._closing:
                logs = self.query("#message-log")
                if logs:
                    logs.first(MessageLog).append_system(
                        "Approval error", str(exc) or type(exc).__name__
                    )

    async def _send_interrupt(self, turn_id: str) -> None:
        try:
            await self.bridge.call("turn/interrupt", {"turn_id": turn_id})
        except Exception as exc:
            self.query_one("#message-log", MessageLog).append_system("Interrupt error", str(exc))

    def action_open_sessions(self) -> None:
        if not self.bridge.connected:
            self.query_one("#message-log", MessageLog).append_system(
                "Sessions", "Daemon not connected."
            )
            return
        self._spawn(self._load_and_open_sessions())

    async def _load_and_open_sessions(self) -> None:
        try:
            res = await self.bridge.call("thread/list", {"limit": 20})
            threads = res.get("threads", []) if isinstance(res, dict) else []
        except Exception as exc:
            self.query_one("#message-log", MessageLog).append_system("Sessions error", str(exc))
            return

        def _on_select(selected_id: str | None) -> None:
            if selected_id:
                self._spawn(self._resume_thread(selected_id))

        self.push_screen(SessionModal(threads), _on_select)

    def action_open_inspector(self) -> None:
        self.push_screen(InspectorModal(str(Path.cwd())))

    def open_model_picker(self) -> None:
        items = [PickerItem(self.cfg.resolved_model_id, self.cfg.resolved_model_id, "configured")]
        self._spawn(self._load_and_open_model_picker(items))

    async def _load_and_open_model_picker(self, fallback: list[PickerItem]) -> None:
        items = fallback
        if self.bridge.connected:
            try:
                res = await self.bridge.call("model/list", {})
                models = res.get("models", []) if isinstance(res, dict) else []
                parsed = [
                    PickerItem(
                        str(m.get("id", "")),
                        str(m.get("id", "")),
                        "default" if m.get("default") else str(m.get("size", "")),
                    )
                    for m in models
                    if isinstance(m, dict) and m.get("id")
                ]
                if parsed:
                    items = parsed
            except Exception:
                pass

        def _on_pick(model_id: str | None) -> None:
            if model_id:
                self.query_one("#status-bar", StatusBar).update_state(model=model_id)
                self.query_one("#message-log", MessageLog).append_system(
                    "Model", f"Active model set to {model_id}"
                )

        self.push_screen(PickerModal("Select LiteRT-LM Model", items), _on_pick)

    def open_theme_picker(self) -> None:
        items = [
            PickerItem("buddhi-dark", "Dark", "Design system dark palette"),
            PickerItem("buddhi-light", "Light", "Design system light palette"),
        ]

        def _on_pick(theme_id: str | None) -> None:
            if theme_id in {"buddhi-dark", "buddhi-light"}:
                self.theme = theme_id
                self.query_one("#status-bar", StatusBar).update_state(theme=theme_id)

        self.push_screen(PickerModal("Select Theme", items), _on_pick)

    async def _ensure_thread(self, title: str) -> str:
        if self.controller.active_thread_id:
            return self.controller.active_thread_id
        res = await self.bridge.call("thread/create", {"title": title[:80], "source": "tui"})
        thread_id = ""
        if isinstance(res, dict):
            raw_id = res.get("id") or (res.get("thread") or {}).get("id")
            thread_id = str(raw_id or "")
        self.controller.active_thread_id = thread_id
        return thread_id

    async def _resume_thread(self, thread_id: str) -> None:
        log = self.query_one("#message-log", MessageLog)
        try:
            res = await self.bridge.call("thread/resume", {"thread_id": thread_id})
        except Exception as exc:
            log.append_system("Resume error", str(exc))
            return
        self.controller.active_thread_id = thread_id
        log.clear()
        log.append_system("Session", f"Resumed {thread_id}")
        items = res.get("items", []) if isinstance(res, dict) else []
        for item in items:
            if not isinstance(item, dict):
                continue
            kind = str(item.get("item_kind") or "")
            content = str(item.get("content") or "")
            if kind == "user_message":
                log.append_user(content)
            elif kind == "assistant_message":
                log.append_assistant(content)
            elif kind == "tool_call":
                log.append_tool_card(kind, content)

    async def _dispatch_prompt(self, text: str) -> None:
        log = self.query_one("#message-log", MessageLog)
        if not self.bridge.connected:
            log.append_system(
                "Offline",
                "Daemon not connected. Launch `buddhi serve` or check `~/.buddhi/logs/daemon.log`.",
            )
            return
        self.controller.reset_stream()
        self._set_waiting(True, "Generating response...")
        try:
            thread_id = await self._ensure_thread(text)
            res = await self.bridge.call(
                "turn/start",
                {"thread_id": thread_id, "prompt": text},
                timeout_s=330.0,
            )
            if isinstance(res, dict):
                turn_id = res.get("turn_id")
                if isinstance(turn_id, str) and turn_id:
                    self.controller.active_turn_id = turn_id
                if res.get("status") == "error":
                    log.append_system("Error", str(res.get("error") or "Turn failed"))
                    return
                content = str(res.get("final_text") or res.get("content") or "")
                if content and not self.controller._stream_chunks:
                    log.append_assistant(content)
                else:
                    log.end_stream()
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            if not self._closing:
                log.append_system("Error", "Request timed out waiting for the daemon (330s).")
        except Exception as exc:
            if not self._closing:
                log.append_system("Error", str(exc) or type(exc).__name__)
        finally:
            self._set_waiting(False)

    async def _dispatch_slash(self, prefix: str, arg: str) -> None:
        log = self.query_one("#message-log", MessageLog)
        bar = self.query_one("#status-bar", StatusBar)
        if prefix == "/theme":
            if arg in {"dark", "light"}:
                self.theme = f"buddhi-{arg}"
                bar.update_state(theme=self.theme)
            else:
                self.open_theme_picker()
            return
        if prefix == "/clear":
            log.clear()
            self.controller.active_thread_id = None
            return
        if prefix == "/sessions":
            self.action_open_sessions()
            return
        if prefix == "/inspect":
            self.action_open_inspector()
            return
        if prefix == "/model":
            self.open_model_picker()
            return
        if prefix == "/help":
            lines = "\n".join(f"- `{c.name}` — {c.description}" for c in self.commands)
            log.append_assistant(f"### Commands\n\n{lines}")
            return
        if prefix == "/goal" and arg:
            self.controller.set_goal(arg)
            bar.update_state(goal_state=self.controller.goal.label())
        if not self.bridge.connected:
            log.append_system("Offline", f"Daemon not connected for {prefix}.")
            return
        try:
            if prefix == "/goal":
                thread_id = await self._ensure_thread(arg or "Goal")
                res = await self.bridge.call(
                    "thread/goal/set",
                    {"thread_id": thread_id, "objective": arg or "Default goal"},
                )
                goal_id = ""
                if isinstance(res, dict):
                    raw_gid = res.get("id") or (res.get("goal") or {}).get("id")
                    goal_id = str(raw_gid or "")
                log.append_system("Goal", f"Created {goal_id}")
            elif prefix == "/schedule":
                res = await self.bridge.call("schedule/list", {})
                log.append_system("Schedule", str(res))
            elif prefix == "/workflow":
                log.append_system("Workflow", f"Queued: {arg or 'default'}")
            else:
                log.append_system("Skill", f"Running {prefix} {arg}".strip())
                await self._dispatch_prompt(f"{prefix} {arg}".strip())
        except Exception as exc:
            log.append_system("Error", str(exc))

    def on_text_area_changed(self, event: ComposerInput.Changed) -> None:
        if event.text_area.id != "composer":
            return
        palette = self.query_one("#palette-list", CommandPalette)
        sug_bar = self.query_one("#suggestions-bar", Static)
        text = event.text_area.text.lstrip()
        if text.startswith("/") and " " not in text:
            palette.set_commands(filter_commands(text, self.commands))
            sug_bar.add_class("hidden")
            return
        palette.hide()
        matches = self.query_one("#composer", ComposerInput).suggestions(Path.cwd())
        if matches:
            sug_bar.update("  ".join(matches[:6]))
            sug_bar.remove_class("hidden")
        else:
            sug_bar.update("")
            sug_bar.add_class("hidden")

    def on_option_list_option_selected(self, event: CommandPalette.OptionSelected) -> None:
        if event.option_list.id != "palette-list":
            return
        palette = self.query_one("#palette-list", CommandPalette)
        cmd = palette.selected_command()
        palette.hide()
        if cmd is not None:
            composer = self.query_one("#composer", ComposerInput)
            composer.value = ""
            self._spawn(self._dispatch_slash(cmd.name, ""))
            composer.focus()

    def on_composer_input_submitted(self, event: ComposerInput.Submitted) -> None:
        text = event.value.strip()
        composer = event.composer
        composer.value = ""
        self.query_one("#palette-list", CommandPalette).hide()
        self.query_one("#suggestions-bar", Static).add_class("hidden")
        if not text:
            return
        log = self.query_one("#message-log", MessageLog)
        if text.startswith("/"):
            parts = text.split(maxsplit=1)
            prefix = parts[0].lower()
            arg = parts[1] if len(parts) > 1 else ""
            self._spawn(self._dispatch_slash(prefix, arg))
            return
        log.append_user(text)
        self._spawn(self._dispatch_prompt(text))
