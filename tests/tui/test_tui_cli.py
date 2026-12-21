"""CLI contract tests for ``buddhi tui`` (always runs without optional extras)."""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from buddhi.cli import app
from buddhi.commands import tui as tui_cmd_mod


def test_tui_cli_exits_1_with_hint_when_extras_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _raise_import_error() -> type:
        raise ImportError("No module named 'textual'")

    monkeypatch.setattr(tui_cmd_mod, "_load_tui_app", _raise_import_error)
    runner = CliRunner()
    result = runner.invoke(app, ["tui"])
    assert result.exit_code == 1
    assert "uv sync --extra tui" in result.output


def test_tui_cli_rejects_non_loopback_host() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["tui", "--host", "0.0.0.0"])
    assert result.exit_code == 1
    assert "loopback" in result.output.lower()
