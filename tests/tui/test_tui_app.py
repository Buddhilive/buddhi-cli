"""Headless Textual Pilot tests for Buddhi TUI (theme toggle, slash commands, approval modal)."""

from __future__ import annotations

from textual.widgets import RichLog

from buddhi.tui.app import ApprovalModal, BuddhiTuiApp


async def test_tui_theme_toggle_and_input() -> None:
    app = BuddhiTuiApp()
    async with app.run_test() as pilot:
        assert app.theme == "buddhi-dark"
        await pilot.press("ctrl+t")
        assert app.theme == "buddhi-light"
        await pilot.press("ctrl+t")
        assert app.theme == "buddhi-dark"

        await pilot.click("#composer")
        await pilot.press(*"hello", "enter")
        log = app.query_one("#message-log", RichLog)
        assert len(log.lines) >= 2


async def test_approval_modal_keyboard_decision() -> None:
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
