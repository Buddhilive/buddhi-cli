"""Contract tests for lean MCP tool surface, dynamic resources, and packaging (SC-007)."""

from __future__ import annotations

import json
from pathlib import Path

from buddhi.capabilities.catalog import load_catalog_manifest
from buddhi.capabilities.session import SessionTracker
from buddhi.capabilities.store import CapabilityStore
from buddhi.cli.app import app
from buddhi.core.config import RESERVED_NATIVE_COMMANDS
from buddhi.mcp.resources import (
    render_capability_index,
    render_capability_markdown,
    render_capability_resource,
    render_current_state,
)
from buddhi.mcp.server import mcp
from buddhi.mcp.tools_capabilities import (
    exec_discover_capabilities,
    exec_load_capabilities,
    exec_set_state,
    exec_upsert_capability,
)


def test_mcp_tool_registry_is_lean_v2() -> None:
    tool_names = {t.name for t in mcp._tool_manager.list_tools()}
    expected = {
        "buddhi_discover_capabilities",
        "buddhi_load_capabilities",
        "buddhi_set_state",
        "buddhi_upsert_capability",
        "buddhi_graph",
        "buddhi_search",
        "buddhi_read",
        "buddhi_memory",
    }
    assert tool_names == expected
    assert "check_contrast" not in tool_names
    assert "verify_a11y" not in tool_names


def test_no_sdd_cli_command_and_no_shadowed_native_skills() -> None:
    group_names = {g.name for g in app.registered_groups}
    assert "sdd" not in group_names

    manifest = load_catalog_manifest()
    for cap in manifest.get("capabilities", []):
        if cap.get("type") == "skill":
            assert cap.get("name") not in RESERVED_NATIVE_COMMANDS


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


def test_mcp_resources_and_two_phase_flow(
    seeded_store: CapabilityStore, tmp_path: Path
) -> None:
    tracker = SessionTracker(seeded_store)
    repo = str(tmp_path)

    up = json.loads(
        exec_upsert_capability(
            seeded_store,
            action="upsert",
            name="custom-ops",
            cap_type="skill",
            scope="repo",
            summary="Custom operations playbook",
            body="Follow runbook steps.",
            resources={"refs/checklist.md": "- [ ] check metrics\n"},
            cwd=repo,
        )
    )
    assert up["status"] == "ok"

    idx = json.loads(render_capability_index(seeded_store, repo))
    assert idx["count"] >= 70
    assert idx["phase_entrypoints"]["plan"] == ["global:workflow:plan-support"]
    assert idx["phase_entrypoints"]["grill"] == ["global:workflow:grill-me-support"]

    md = render_capability_markdown(seeded_store, "skill", "custom-ops", repo)
    assert "Follow runbook steps." in md and "refs/checklist.md" in md
    embedded = render_capability_resource(
        seeded_store, "skill", "custom-ops", "refs/checklist.md", repo
    )
    assert "check metrics" in embedded

    st = json.loads(exec_set_state(seeded_store, tracker, phase="grill-me", cwd=repo))
    assert st["state"]["phase"] == "grill"
    assert json.loads(render_current_state(tracker, repo))["phase"] == "grill"

    disc = json.loads(
        exec_discover_capabilities(seeded_store, tracker, None, intent="custom operations", cwd=repo)
    )
    assert disc["results"][0]["name"] == "custom-ops"
    loaded = json.loads(
        exec_load_capabilities(
            seeded_store, tracker, ids=[disc["results"][0]["id"]], include_resources=True, cwd=repo
        )
    )
    assert loaded["nodes"][0]["resources"][0]["content"] == "- [ ] check metrics\n"
