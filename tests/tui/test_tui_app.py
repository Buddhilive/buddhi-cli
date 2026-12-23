"""Headless Textual Pilot tests for Buddhi TUI (theme toggle, slash commands, approval modal)."""

from __future__ import annotations

from pathlib import Path

from buddhi.tui.app import ApprovalModal, BuddhiTuiApp
from buddhi.tui.widgets import MessageLog


async def test_tui_theme_toggle_and_input(isolated_env: dict[str, Path]) -> None:
    app = BuddhiTuiApp()
    async with app.run_test() as pilot:
        assert app.theme == "buddhi-dark"
        await pilot.press("ctrl+t")
        assert app.theme == "buddhi-light"
        await pilot.press("ctrl+t")
        assert app.theme == "buddhi-dark"

        await pilot.click("#composer")
        await pilot.press(*"hello", "enter")
        log = app.query_one("#message-log", MessageLog)
        assert len(log.children) >= 2

        # Incremental Markdown streaming appends into one active widget
        before = len(log.children)
        log.append_delta("Part 1 ")
        log.append_delta("Part 2")
        assert len(log.children) == before + 1
        log.end_stream()


async def test_approval_modal_keyboard_decision(isolated_env: dict[str, Path]) -> None:
    decisions: list[str | None] = []
    app = BuddhiTuiApp()
    async with app.run_test() as pilot:
        app.push_screen(
            ApprovalModal("write_file", "mutating_workspace", "README.md"), decisions.append
        )
        await pilot.pause()
        await pilot.press("a")
        await pilot.pause()
        assert decisions == ["approved_once"]
