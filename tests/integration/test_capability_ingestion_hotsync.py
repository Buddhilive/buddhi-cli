"""Integration tests for `.agents/` ingestion, MCP isolation, hydrate refresh, and hot-sync."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import pytest
from tests.fixtures.capability_fixtures import write_fake_stdio_mcp_server

from buddhi.agents_loader.watcher import AgentsWatcher
from buddhi.capabilities.ingestion import McpTrustGate
from buddhi.capabilities.models import RetrievalQuery
from buddhi.capabilities.service import CapabilityGraphService
from buddhi.storage.db import DatabaseManager
from buddhi.storage.repositories import Repositories


@pytest.mark.asyncio
async def test_mcp_introspection_trust_gate_and_crash_isolation(
    isolated_env: dict[str, Path],
) -> None:
    ws = isolated_env["workspace"]
    agents = ws / ".agents"
    agents.mkdir(parents=True, exist_ok=True)
    ok_script = write_fake_stdio_mcp_server(ws / "ok_srv.py")
    bad_script = write_fake_stdio_mcp_server(ws / "bad_srv.py", crash_on_list=True)
    (agents / "mcp_config.json").write_text(
        json.dumps(
            {
                "mcpServers": {
                    "healthy": {"command": sys.executable, "args": [str(ok_script)]},
                    "crashing": {"command": sys.executable, "args": [str(bad_script)]},
                }
            }
        ),
        encoding="utf-8",
    )

    db = DatabaseManager(isolated_env["buddhi_home"] / "buddhi.db")
    db.initialize()
    repos = Repositories(db)
    svc = CapabilityGraphService(db, ws, repos=repos)
    try:
        # Before trust approval, project MCP servers must NOT be spawned
        untrusted_report = await svc.sync_workspace(introspect_mcp=True)
        assert untrusted_report.mcp_servers_ok == 0
        assert untrusted_report.mcp_servers_unavailable == 2

        # Approve digest and re-sync: healthy succeeds, crashing is isolated
        McpTrustGate(repos).approve(ws)
        report = await svc.sync_workspace(introspect_mcp=True)
        assert report.mcp_servers_ok == 1
        assert report.mcp_servers_unavailable == 1

        sub = svc.retrieve(RetrievalQuery(intent="echo input text"))
        assert any(n.name == "mcp__healthy__echo" for n in sub.nodes)
    finally:
        db.close()


@pytest.mark.asyncio
async def test_agents_watcher_hotsync_under_500ms_and_mid_turn_hydrate_refresh(
    isolated_env: dict[str, Path],
) -> None:
    ws = isolated_env["workspace"]
    skill_dir = ws / ".agents" / "skills" / "live-skill"
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_file = skill_dir / "SKILL.md"
    skill_file.write_text(
        "---\nname: live-skill\ndescription: Initial live skill description\n---\nBody v1.\n",
        encoding="utf-8",
    )

    db = DatabaseManager(isolated_env["buddhi_home"] / "buddhi.db")
    db.initialize()
    svc = CapabilityGraphService(db, ws)
    changed_event = asyncio.Event()

    async def on_paths(paths: set[Path]) -> None:
        await svc.sync_workspace(paths=paths, introspect_mcp=False)
        changed_event.set()

    async def on_change(_method: str) -> None:
        pass

    watcher = AgentsWatcher(ws, on_change, on_paths_changed=on_paths, poll_interval_s=0.1)
    try:
        await svc.sync_workspace(introspect_mcp=False)
        sub1 = svc.retrieve(RetrievalQuery(intent="live skill"))
        first_stub = next(n for n in sub1.nodes if n.name == "live-skill")
        watcher.start()

        started = time.perf_counter()
        skill_file.write_text(
            "---\nname: live-skill\ndescription: Updated hot synced description\n---\nBody v2.\n",
            encoding="utf-8",
        )
        await asyncio.wait_for(changed_event.wait(), timeout=0.5)
        elapsed_ms = (time.perf_counter() - started) * 1000
        assert elapsed_ms < 500.0

        hydrated = await svc.hydrate([first_stub.id])
        assert hydrated[0].version_hash != first_stub.version_hash
        assert "Body v2." in hydrated[0].payload
    finally:
        await watcher.stop()
        db.close()
