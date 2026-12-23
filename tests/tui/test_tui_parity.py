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


async def test_slash_palette_arrow_keys_tab_and_enter(isolated_env: dict[str, Path]) -> None:
    from buddhi.tui.widgets.composer import ComposerInput

    app = BuddhiTuiApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        palette = app.query_one("#palette-list", CommandPalette)
        composer = app.query_one("#composer", ComposerInput)

        await pilot.press("/")
        await pilot.pause()
        assert not palette.has_class("hidden")
        assert palette.highlighted == 0

        await pilot.press("down")
        await pilot.pause()
        assert palette.highlighted == 1
        second = palette.selected_command()
        assert second is not None

        await pilot.press("up")
        await pilot.pause()
        assert palette.highlighted == 0

        await pilot.press("down", "tab")
        await pilot.pause()
        assert palette.has_class("hidden")
        assert composer.text == f"{second.name} "

        # Re-open palette and submit highlighted command with Enter
        composer.value = ""
        await pilot.press("/", "down", "enter")
        await pilot.pause()
        assert palette.has_class("hidden")
        assert composer.text == ""


async def test_inline_approval_keyboard_focus_and_respond(isolated_env: dict[str, Path]) -> None:
    from buddhi.tui.widgets.composer import ComposerInput

    calls: list[tuple[str, dict[str, Any] | None]] = []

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
            calls.append((method, params))
            return {"ok": True}

    app = BuddhiTuiApp(bridge=FakeBridge())  # type: ignore[arg-type]
    async with app.run_test() as pilot:
        await pilot.pause()
        await app._handle_rpc_event(
            "approval.requested",
            {
                "approval_id": "appr_1",
                "turn_id": "turn_1",
                "call_id": "call_1",
                "tool_name": "write_file",
                "risk_level": "mutating_workspace",
                "args_summary": "index.html",
                "args_hash": "abc123",
            },
        )
        await pilot.pause()
        assert isinstance(app.focused, ApprovalView)

        await pilot.press("a")
        await pilot.pause()
        assert any(
            method == "approval/respond"
            and params is not None
            and params.get("approval_id") == "appr_1"
            and params.get("decision") == "approved_once"
            for method, params in calls
        )
        assert isinstance(app.focused, ComposerInput)


async def test_set_waiting_safe_after_unmount(isolated_env: dict[str, Path]) -> None:
    app = BuddhiTuiApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        app._set_waiting(True, "Generating response...")
    # After unmount, teardown guards must prevent NoMatches errors.
    app._set_waiting(False)
    app._on_spinner_tick()
    assert not app.controller.waiting


async def test_approval_view_keeps_height_and_risk_label_in_overflowed_log(
    isolated_env: dict[str, Path],
) -> None:
    from textual.widgets import Static

    app = BuddhiTuiApp()
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        log = app.query_one("#message-log", MessageLog)
        for i in range(30):
            log.append_assistant(f"Line {i}")
        view = ApprovalView(
            "write_file",
            "mutating_workspace",
            'write_file ({"path": "index.html", "tags": ["a"]})',
            lambda _d: None,
        )
        await log.mount(view)
        await pilot.pause()
        assert view.size.height >= 6
        statics = list(view.query(Static))
        assert "[mutating_workspace]" in str(statics[0].render())
        assert '["a"]' in str(statics[1].render())
