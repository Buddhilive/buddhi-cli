"""Smoke test verifying Phase 1 `pyproject.toml` extras and script entrypoints."""

import sys
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


def test_pyproject_preserves_scripts_and_declares_v2_extras() -> None:
    pyproject_path = Path(__file__).resolve().parents[2] / "pyproject.toml"
    data: dict[str, Any] = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))

    scripts = data["project"]["scripts"]
    assert scripts["buddhi"] == "buddhi:main"
    assert scripts["buddhi-mcp"] == "buddhi.mcp.server:main"

    extras = data["project"]["optional-dependencies"]
    assert set(extras) >= {"mcp", "core", "daemon", "tui", "all"}
    assert "sqlite-vec" in extras["core"]
    assert "pydantic>=2.0" in extras["core"]
    assert "fastapi" in extras["daemon"]
    assert "uvicorn" in extras["daemon"]
    assert "websockets" in extras["daemon"]
    assert "httpx" in extras["daemon"]
    assert "textual" in extras["tui"]
    assert "websockets" in extras["tui"]
