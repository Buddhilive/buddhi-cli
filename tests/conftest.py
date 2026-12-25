"""Shared pytest fixtures for BuddhiAI CLI v2.0.0."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def isolated_buddhi_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolate `BUDDHI_HOME` and `BUDDHI_METRICS_DB` per test."""
    home = tmp_path / ".buddhi_home"
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("BUDDHI_HOME", str(home))
    monkeypatch.setenv("BUDDHI_METRICS_DB", str(home / "metrics.duckdb"))
    monkeypatch.setenv("BUDDHI_METRICS", "0")
    return home
