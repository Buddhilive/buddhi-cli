"""Behavioural parity tests for Buddhi TUI (commands, pickers, approvals, waiting, events)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from buddhi.tui.app import BuddhiTuiApp
from buddhi.tui.commands import BUILTIN_COMMANDS, filter_commands
from buddhi.tui.controller import TuiController
from buddhi.tui.events import normalize_rpc_event
from buddhi.tui.widgets.approval_view import ApprovalView
from buddhi.tui.widgets.message_log import MessageLog
from buddhi.tui.widgets.palette import CommandPalette


def test_fuzzy_command_filtering() -> None:
    matches = filter_commands("/mod", BUILTIN_COMMANDS)
    assert matches and matches[0].name == "/model"

    fuzzy = filter_commands("/ss", BUILTIN_COMMANDS)
    assert any(cmd.name == "/sessions" for cmd in fuzzy)


def test_domain_event_normalization() -> None:
    delta = normalize_rpc_event("item.delta", {"turn_id": "t1", "delta": "hi"})
    assert delta.kind == "delta"
    assert delta.turn_id == "t1"
    assert delta.text == "hi"

    tool = normalize_rpc_event(
        "task.stream",
        {"phase": "tool", "log_line": "read_file", "token_usage": 42},
    )
    assert tool.kind == "tool"
    assert tool.tool_name == "read_file"
    assert tool.token_usage == 42

    done = normalize_rpc_event("turn.completed", {"turn_id": "t1"})
    assert done.kind == "turn_done"

    err = normalize_rpc_event(
        "thread.updated",
        {"turn_id": "t2", "status": "error", "error": "model not found"},
    )
    assert err.kind == "error"
    assert err.text == "model not found"

    completed = normalize_rpc_event("thread.updated", {"turn_id": "t2", "status": "completed"})
    assert completed.kind == "turn_done"

    warn = normalize_rpc_event(
        "server.warning",
        {"code": "LITERT_GPU_FALLBACK", "message": "GPU failed"},
    )
    assert warn.kind == "warning"
    assert warn.text == "GPU failed"

    unavail = normalize_rpc_event(
        "server.warning",
        {"code": "LITERT_UNAVAILABLE", "message": "litert-lm not running"},
    )
    assert unavail.kind == "error"
    assert unavail.text == "litert-lm not running"


def test_controller_waiting_spinner_and_goal() -> None:
    ctrl = TuiController()
    first = ctrl.start_waiting("Working")
    assert "Working" in first
    second = ctrl.tick_spinner()
    assert second != first
    ctrl.set_goal("Fix tests")
    assert ctrl.goal.label() == "running (0)"
    ctrl.stop_waiting()
    assert ctrl.current_waiting_text() == ""


async def test_slash_opens_palette_and_escape_hides_it(isolated_env: dict[str, Path]) -> None:
    app = BuddhiTuiApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        palette = app.query_one("#palette-list", CommandPalette)
        assert palette.has_class("hidden")

        await pilot.press("/")
        await pilot.pause()
        assert not palette.has_class("hidden")

        await pilot.press("escape")
        await pilot.pause()
        assert palette.has_class("hidden")


async def test_inline_approval_view_decision(isolated_env: dict[str, Path]) -> None:
    decisions: list[str] = []
    app = BuddhiTuiApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        view = ApprovalView("write_file", "mutating_workspace", "foo.py", decisions.append)
        app.mount(view)
        await pilot.pause()
        view.decide("approved_session")
        await pilot.pause()
        assert decisions == ["approved_session"]


async def test_dispatch_prompt_renders_final_text_and_error(isolated_env: dict[str, Path]) -> None:
    responses: list[dict[str, Any]] = [
        {"turn_id": "t1", "status": "passed", "final_text": "Hello from Buddhi"},
        {"turn_id": "t2", "status": "error", "error": "LiteRT connection refused"},
    ]

    class FakeBridge:
        connected = True
        on_event = None

        async def connect(self) -> bool:
            return True

        async def close(self) -> None:
            return None

        async def call(
            self,
            method: str,
            params: dict[str, Any] | None = None,
            *,
            timeout_s: float = 30.0,
        ) -> Any:
            if method == "thread/create":
                return {"id": "thr_1"}
            if method == "turn/start":
                return responses.pop(0)
            return {}

    app = BuddhiTuiApp(bridge=FakeBridge())  # type: ignore[arg-type]
    async with app.run_test() as pilot:
        await pilot.pause()
        await app._dispatch_prompt("hi")
        await pilot.pause()
        await app._dispatch_prompt("fail")
        await pilot.pause()
        log = app.query_one("#message-log", MessageLog)
        rendered = [str(w.render()) for w in log.children if hasattr(w, "render")]
        assert any("LiteRT connection refused" in r for r in rendered)
        md_sources = [str(getattr(w, "source", getattr(w, "_markdown", ""))) for w in log.children]
        assert any("Hello from Buddhi" in s for s in md_sources)
