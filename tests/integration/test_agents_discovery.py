"""Tests for canonical .agents/ discovery, fault tolerance, and SHA-256 hook trust gate."""

from __future__ import annotations

import json
from pathlib import Path

from buddhi.agents_loader.discovery import discover_agents_assets
from buddhi.agents_loader.hooks import HookTrustGate, compute_hook_bundle_digest
from buddhi.storage.db import DatabaseManager
from buddhi.storage.repositories import Repositories


def test_agents_discovery_precedence_and_fault_tolerance(isolated_env: dict[str, Path]) -> None:
    ws = isolated_env["workspace"]
    agents_dir = ws / ".agents"
    (agents_dir / "skills" / "demo-skill").mkdir(parents=True)
    (agents_dir / "skills" / "demo-skill" / "SKILL.md").write_text(
        "---\nname: demo-skill\ndescription: Demo skill\n---\n\n# Demo\n",
        encoding="utf-8",
    )
    (agents_dir / "rules").mkdir(parents=True)
    (agents_dir / "rules" / "style.md").write_text("# Style\nKeep it concise.\n", encoding="utf-8")
    (agents_dir / "mcp_config.json").write_text(
        json.dumps({"mcpServers": {"local": {"command": "python", "args": ["-V"]}}}),
        encoding="utf-8",
    )
    # Malformed skill should warn, never crash
    (agents_dir / "skills" / "broken").mkdir(parents=True)
    (agents_dir / "skills" / "broken" / "SKILL.md").write_text(
        "---\nname: [unclosed\n---\n", encoding="utf-8"
    )

    assets = discover_agents_assets(ws)
    assert "demo-skill" in {s.name for s in assets.skills}
    assert any(r.name == "style.md" for r in assets.rules)
    assert "local" in assets.mcp_servers
    assert assets.warnings


def test_hook_trust_gate_blocks_untrusted_and_modified(isolated_env: dict[str, Path]) -> None:
    ws = isolated_env["workspace"]
    hooks_dir = ws / ".agents" / "hooks"
    hooks_dir.mkdir(parents=True)
    script = hooks_dir / "check.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    hooks_json = ws / ".agents" / "hooks.json"
    hooks_json.write_text(
        json.dumps(
            {"PreToolUse": [{"type": "command", "command": "python .agents/hooks/check.py"}]}
        ),
        encoding="utf-8",
    )

    db = DatabaseManager(isolated_env["buddhi_home"] / "buddhi.db")
    db.initialize()
    try:
        repos = Repositories(db)
        gate = HookTrustGate(repos)
        digest1 = compute_hook_bundle_digest(ws)
        assert digest1 is not None
        assert gate.is_trusted(ws) is False

        gate.approve(ws)
        assert gate.is_trusted(ws) is True

        # Mutating referenced script invalidates trust
        script.write_text("print('tampered')\n", encoding="utf-8")
        assert gate.is_trusted(ws) is False
    finally:
        db.close()
