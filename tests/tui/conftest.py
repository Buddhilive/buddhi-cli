"""Pytest fixtures and optional-extra markers for TUI tests."""

from __future__ import annotations

import importlib.util

import pytest

HAS_TEXTUAL = importlib.util.find_spec("textual") is not None
HAS_WEBSOCKETS = importlib.util.find_spec("websockets") is not None

requires_tui = pytest.mark.skipif(
    not (HAS_TEXTUAL and HAS_WEBSOCKETS),
    reason="Optional [tui] extras (textual, websockets) not installed",
)
