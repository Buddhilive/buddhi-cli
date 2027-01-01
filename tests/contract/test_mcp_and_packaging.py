"""Contract tests for v3.0 5-tool MCP server, a11y bootstrap, and packaging."""

from __future__ import annotations

from pathlib import Path

from buddhi.cli.app import app
from buddhi.cli.cmd_init import BOOTSTRAP_DIR
from buddhi.core.config import RESERVED_NATIVE_COMMANDS
from buddhi.mcp.server import mcp


def test_mcp_tool_registry_is_v3_five_tools() -> None:
    tool_names = {t.name for t in mcp._tool_manager.list_tools()}
    expected = {
        "buddhi_get_context",
        "buddhi_impact_analysis",
        "buddhi_symbol_skeleton",
        "buddhi_trace_path",
        "buddhi_graph_overview",
    }
    assert tool_names == expected
    assert len(mcp._resource_manager.list_resources()) == 0
    assert len(mcp._resource_manager.list_templates()) == 0


def test_cli_exposes_only_v3_commands() -> None:
    group_names = {g.name for g in app.registered_groups}
    cmd_names = {c.name for c in app.registered_commands}
    assert group_names == {"metrics"}
    assert cmd_names == {"init", "sync", "query", "view", "tour", "doctor", "mcp"}


def test_bootstrap_skills_preserve_only_a11y() -> None:
    skills_dir = BOOTSTRAP_DIR / "skills"
    assert skills_dir.is_dir()
    names = {p.name for p in skills_dir.iterdir() if p.is_dir()}
    assert names == {"a11y"}
    assert not (names & RESERVED_NATIVE_COMMANDS)


def test_packaging_footprint_drops_v1_extras() -> None:
    pyproject = Path(__file__).resolve().parent.parent.parent / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8")
    lower = text.lower()
    for forbidden in ("pelican", "fastapi", "uvicorn", "websockets", "croniter"):
        assert forbidden not in lower
    import tomllib

    data = tomllib.loads(text)
    assert data["project"]["version"] == "3.0.0"
    core_deps = " ".join(data.get("project", {}).get("dependencies", [])).lower()
    assert "onnxruntime" in core_deps
    assert "textual" not in core_deps
    tui_deps = " ".join(
        data.get("project", {}).get("optional-dependencies", {}).get("tui", [])
    ).lower()
    assert "textual" in tui_deps


def test_wheel_bundles_trm_onnx_model(tmp_path: Path) -> None:
    import zipfile

    import pytest

    hatchling_build = pytest.importorskip("hatchling.build")
    repo_root = Path(__file__).resolve().parent.parent.parent
    wheel_name = hatchling_build.build_wheel(str(tmp_path))
    wheel_path = tmp_path / wheel_name
    assert wheel_path.is_file()
    with zipfile.ZipFile(wheel_path, "r") as zf:
        names = set(zf.namelist())
    assert "buddhi/assets/models/buddhi-trm.onnx" in names
    assert (repo_root / "src" / "buddhi" / "assets" / "models" / "buddhi-trm.onnx").is_file()
