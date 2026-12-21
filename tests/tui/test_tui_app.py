"""Headless Textual pilot tests for ``BuddhiTUIApp`` (US1)."""

from __future__ import annotations

import asyncio
import importlib.util
from typing import Any

import pytest

requires_tui = pytest.mark.skipif(
    not (
        importlib.util.find_spec("textual") is not None
        and importlib.util.find_spec("websockets") is not None
    ),
    reason="Optional [tui] extras (textual, websockets) not installed",
)


@requires_tui
def test_tui_context_meter_thresholds_phases_badge_and_goal_submit() -> None:
    from textual.widgets import Input, Static

    from buddhi.tui.app import BuddhiTUIApp, ContextMeterWidget, parse_goal_input

    goal, verify_cmd, files = parse_goal_input(
        '/goal Fix parser --verify "pytest -q" --files a.py,b.py'
    )
    assert goal == "Fix parser"
    assert verify_cmd == "pytest -q"
    assert files == ["a.py", "b.py"]

    submitted: list[tuple[str, dict[str, Any]]] = []

    class _MockClient:
        session_id = "sess:pilot"
        max_token_budget = 8000
        on_notification: Any = None
        on_state_change: Any = None

        async def start(self) -> None:
            return None

        async def close(self) -> None:
            return None

        def request_reconnect(self) -> None:
            return None

        async def request(
            self, method: str, params: dict[str, Any] | None = None
        ) -> Any:
            submitted.append((method, params or {}))
            return {"task_id": "task:abc", "status": "running"}

    async def _run() -> None:
        mock = _MockClient()
        app = BuddhiTUIApp(client=mock)  # type: ignore[arg-type]
        async with app.run_test() as pilot:
            meter = app.query_one("#context-meter", ContextMeterWidget)
            banner = app.query_one("#disconnected-banner", Static)
            footer = app.query_one("#verify-footer", Static)

            app.handle_state_change("connected", "ok")
            assert not banner.has_class("visible")

            app.handle_notification(
                "task.stream",
                {
                    "task_id": "task:1",
                    "phase": "context",
                    "token_usage": 5599,
                    "log_line": "Loaded context",
                },
            )
            assert meter.has_class("pressure-normal")

            app.handle_notification(
                "task.stream",
                {
                    "task_id": "task:1",
                    "phase": "reason",
                    "token_usage": 5600,
                    "log_line": "Thinking",
                },
            )
            assert meter.has_class("pressure-warning")
            assert not meter.has_class("pressure-flush")

            app.handle_notification(
                "task.stream",
                {
                    "task_id": "task:1",
                    "phase": "tool",
                    "token_usage": 7600,
                    "log_line": "Editing file",
                },
            )
            assert meter.has_class("pressure-flush")

            app.handle_notification(
                "task.stream",
                {
                    "task_id": "task:1",
                    "phase": "verify",
                    "token_usage": 4000,
                    "log_line": "Verification PASSED (exit code 0).",
                },
            )
            assert footer.has_class("status-passed")

            app.handle_notification(
                "task.stream",
                {
                    "task_id": "task:1",
                    "phase": "verify",
                    "token_usage": 4000,
                    "log_line": "Verification ESCALATED after 3 attempt(s).",
                },
            )
            assert footer.has_class("status-escalated")

            app.handle_state_change("disconnected", "lost connection")
            assert banner.has_class("visible")

            inp = app.query_one("#goal-input", Input)
            inp.value = '/goal Repair bug --verify "pytest" --files src/x.py'
            await inp.action_submit()
            await pilot.pause()

            assert len(submitted) == 1
            assert submitted[0][0] == "task.submit"
            assert submitted[0][1]["goal"] == "Repair bug"
            assert submitted[0][1]["target_files"] == ["src/x.py"]

    asyncio.run(_run())


@requires_tui
def test_tui_disconnected_banner_escapes_rich_markup_brackets() -> None:
    from textual.widgets import Static

    from buddhi.tui.app import BuddhiTUIApp

    class _StubClient:
        state = "disconnected"
        session_id = None
        max_token_budget = 8000
        on_notification: Any = None
        on_state_change: Any = None

        async def start(self) -> None:
            return None

        async def close(self) -> None:
            return None

        def request_reconnect(self) -> None:
            return None

    async def _run() -> None:
        fake = _StubClient()
        app = BuddhiTUIApp(client=fake)  # type: ignore[arg-type]
        async with app.run_test() as pilot:
            await pilot.pause()
            app.handle_state_change(
                "disconnected", "[Errno 111] Connect call failed ['127.0.0.1']"
            )
            await pilot.pause()
            banner = app.query_one("#disconnected-banner", Static)
            assert banner.has_class("visible")
            assert "[Errno 111]" in str(banner.render())

    asyncio.run(_run())
