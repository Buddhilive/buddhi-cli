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
    assert any(dep.startswith("sqlite-vec>=") for dep in extras["core"])
    assert "pydantic>=2.0" in extras["core"]
    assert "fastapi" in extras["daemon"]
    assert "uvicorn" in extras["daemon"]
    assert "websockets" in extras["daemon"]
    assert "httpx" in extras["daemon"]
    assert "textual" in extras["tui"]
    assert "websockets" in extras["tui"]


def test_sqlite_vec_pinned_and_desktop_manifests_aligned_to_v2() -> None:
    import json

    repo_root = Path(__file__).resolve().parents[2]
    desktop_pkg = json.loads(
        (repo_root / "desktop" / "package.json").read_text(encoding="utf-8")
    )
    assert desktop_pkg["version"] == "2.0.0"
    assert desktop_pkg["scripts"]["tauri:dev"] == "tauri dev"
    assert desktop_pkg["scripts"]["tauri:build"] == "tauri build"

    tauri_conf = json.loads(
        (repo_root / "desktop" / "src-tauri" / "tauri.conf.json").read_text(
            encoding="utf-8"
        )
    )
    assert tauri_conf["version"] == "2.0.0"
    assert tauri_conf["app"]["withGlobalTauri"] is True

    cargo = tomllib.loads(
        (repo_root / "desktop" / "src-tauri" / "Cargo.toml").read_text(encoding="utf-8")
    )
    assert cargo["package"]["version"] == "2.0.0"
