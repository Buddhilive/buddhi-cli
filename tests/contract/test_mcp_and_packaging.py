"""Contract tests for lean 5-tool MCP server, bootstrap skills, and packaging."""

from __future__ import annotations

from pathlib import Path

from buddhi.cli.app import app
from buddhi.cli.cmd_init import BOOTSTRAP_DIR
from buddhi.core.config import RESERVED_NATIVE_COMMANDS
from buddhi.mcp.server import mcp


def test_mcp_tool_registry_is_lean_five_tools() -> None:
    tool_names = {t.name for t in mcp._tool_manager.list_tools()}
    expected = {
        "buddhi_graph",
        "buddhi_search",
        "buddhi_read",
        "buddhi_memory",
        "tokenwise_recall",
    }
    assert tool_names == expected
    assert len(mcp._resource_manager.list_resources()) == 0
    assert len(mcp._resource_manager.list_templates()) == 0


def test_no_capabilities_or_tui_or_sdd_cli_commands() -> None:
    group_names = {g.name for g in app.registered_groups}
    cmd_names = {c.name for c in app.registered_commands}
    assert "sdd" not in group_names
    assert "capabilities" not in group_names
    assert "tui" not in cmd_names


def test_bootstrap_skills_exclude_sdd_docs_rtk_and_reserved_commands() -> None:
    skills_dir = BOOTSTRAP_DIR / "skills"
    assert skills_dir.is_dir()
    names = {p.name for p in skills_dir.iterdir() if p.is_dir()}

    # Never shadow Antigravity built-ins
    assert not (names & RESERVED_NATIVE_COMMANDS)

    # Removed SDD, doc-gen, and replaced skills
    removed = {
        "specify",
        "spec-plan",
        "spec-tasks",
        "implement",
        "close-spec",
        "handoff-spec",
        "document-codebase",
        "repoagent-doc-generation",
        "write-docs",
        "rtk",
        "quick-plan",
    }
    assert not (names & removed)

    # Key expected skills present
    for expected in (
        "tokenwise",
        "plan-checklist",
        "grill-interview-prompts",
        "code-navigation",
        "verify",
        "review",
        "agents-md",
        "audit-agents",
        "design-md",
        "asd-ste100",
        "eli5",
        "a11y",
    ):
        assert expected in names, f"Missing expected skill: {expected}"


def test_packaging_footprint_drops_v1_extras() -> None:
    pyproject = Path(__file__).resolve().parent.parent.parent / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8")
    lower = text.lower()
    for forbidden in ("pelican", "fastapi", "uvicorn", "websockets", "croniter"):
        assert forbidden not in lower
    try:
        import tomllib
    except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
        import re

        deps_match = re.search(r"dependencies\s*=\s*\[(.*?)\]", text, re.DOTALL)
        assert deps_match is not None
        assert "textual" not in deps_match.group(1).lower()
    else:
        data = tomllib.loads(text)
        core_deps = " ".join(data.get("project", {}).get("dependencies", [])).lower()
        assert "textual" not in core_deps
        tui_deps = " ".join(
            data.get("project", {}).get("optional-dependencies", {}).get("tui", [])
        ).lower()
        assert "textual" in tui_deps
