"""Layout, geometry, and multi-line composer tests for the rebuilt Buddhi TUI."""

from __future__ import annotations

from pathlib import Path

import pytest

from buddhi.tui.app import BuddhiTuiApp
from buddhi.tui.widgets import ComposerInput, MessageLog, StatusBar


@pytest.mark.parametrize("size", [(80, 24), (120, 40)])
async def test_tui_layout_has_no_overlapping_regions(
    isolated_env: dict[str, Path], size: tuple[int, int]
) -> None:
    app = BuddhiTuiApp()
    async with app.run_test(size=size) as pilot:
        await pilot.pause()
        status = app.query_one("#status-bar", StatusBar).region
        log = app.query_one("#message-log", MessageLog).region
        composer = app.query_one("#composer", ComposerInput).region
        hints = app.query_one("#key-hints").region

        # Strictly stacked top-to-bottom with zero vertical overlap.
        assert status.height == 1
        assert status.bottom <= log.y
        assert log.height > 0
        assert log.bottom <= composer.y
        assert composer.bottom <= hints.y
        assert hints.height == 1
        assert hints.bottom <= size[1]


async def test_status_bar_uses_icon_and_text_states(isolated_env: dict[str, Path]) -> None:
    app = BuddhiTuiApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        bar = app.query_one("#status-bar", StatusBar)
        bar.update_state(daemon_state="ready")
        rendered = str(bar.render())
        assert "●" in rendered and "ready" in rendered

        bar.update_state(daemon_state="error", daemon_detail="refused")
        rendered = str(bar.render())
        assert "✕" in rendered and "error" in rendered and "refused" in rendered


async def test_multiline_composer_shift_enter_and_enter_submit(
    isolated_env: dict[str, Path],
) -> None:
    app = BuddhiTuiApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        composer = app.query_one("#composer", ComposerInput)
        composer.focus()
        await pilot.press(*"line1")
        await pilot.press("shift+enter")
        await pilot.press(*"line2")
        assert "\n" in composer.text
        assert composer.text == "line1\nline2"

        await pilot.press("enter")
        await pilot.pause()
        assert composer.text == ""
        log = app.query_one("#message-log", MessageLog)
        assert len(log.children) >= 2
