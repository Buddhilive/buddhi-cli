"""Shared pytest fixtures isolating HOME/BUDDHI_HOME and cleaning up resources."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Path]]:
    """Redirect HOME, USERPROFILE, and BUDDHI_HOME into a scratch tmp_path."""
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    buddhi_home = home / ".buddhi"
    buddhi_home.mkdir(parents=True, exist_ok=True)
    agents_home = home / ".agents"
    agents_home.mkdir(parents=True, exist_ok=True)
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("BUDDHI_HOME", str(buddhi_home))

    yield {
        "home": home,
        "buddhi_home": buddhi_home,
        "agents_home": agents_home,
        "workspace": workspace,
    }
