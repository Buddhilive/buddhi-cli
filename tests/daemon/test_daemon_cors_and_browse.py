"""Phase 4 daemon seam contract tests: CORS, origin regex, browse, lineage, health."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from conftest import requires_daemon, requires_sqlite_vec

from buddhi.core.context_manager import ContextManager
from buddhi.core.db import CoreDatabase
from buddhi.core.embeddings import HashTFIDFEmbeddingProvider
from buddhi.core.memory_engine import MemoryEngine
from buddhi.core.tool_attention import ToolVectorStore
from buddhi.daemon.goal_loop import GoalRunner
from buddhi.daemon.litert_adapter import MockLiteRTAdapter

try:
    from fastapi.testclient import TestClient  # type: ignore[import-not-found]

    from buddhi.daemon.server import create_app
except ImportError:  # pragma: no cover - optional daemon extra
    TestClient = None  # type: ignore[assignment,misc]
    create_app = None  # type: ignore[assignment,misc]


def _rpc(client: TestClient, method: str, params: dict[str, Any] | None = None) -> Any:
    resp = client.post(
        "/rpc",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "error" not in body, f"Unexpected RPC error: {body}"
    return body["result"]


@requires_daemon
@requires_sqlite_vec
def test_cors_preflight_and_strict_origin_whitelist(
    tmp_git_workspace: Path, daemon_core_db: CoreDatabase
) -> None:
    app = create_app(
        tmp_git_workspace,
        db=daemon_core_db,
        adapter=MockLiteRTAdapter(responses=[]),
        write_descriptor=False,
    )
    with TestClient(app) as client:
        for origin in (
            "http://localhost:4200",
            "http://127.0.0.1:4200",
            "http://tauri.localhost",
            "tauri://localhost",
        ):
            opt = client.options(
                "/rpc",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
            assert opt.status_code in (200, 204), f"Failed preflight for {origin}"
            assert opt.headers.get("access-control-allow-origin") == origin

            health = client.get("/health", headers={"Origin": origin})
            assert health.status_code == 200
            assert health.headers.get("access-control-allow-origin") == origin

        for bad_origin in (
            "https://evil.example",
            "http://localhost.evil.com",
            "http://127.0.0.1.evil.com",
        ):
            rejected = client.post(
                "/rpc",
                headers={"Origin": bad_origin},
                json={"jsonrpc": "2.0", "id": 1, "method": "daemon.health"},
            )
            assert rejected.status_code == 403
            assert "access-control-allow-origin" not in rejected.headers


@requires_daemon
@requires_sqlite_vec
def test_empty_query_browse_and_superseded_lineage(
    tmp_git_workspace: Path, daemon_core_db: CoreDatabase
) -> None:
    provider = HashTFIDFEmbeddingProvider(dimension=768)
    store = ToolVectorStore(daemon_core_db, provider)
    mem = MemoryEngine(daemon_core_db, provider)

    with daemon_core_db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("tool:a", "tool", "alpha", "Alpha tool", "{}", "2026-12-21T00:00:00Z"),
        )
        conn.execute(
            """
            INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("skill:b", "skill", "beta", "Beta skill", "{}", "2026-12-21T00:01:00Z"),
        )
        conn.execute(
            """
            INSERT INTO graph_edges (source_id, target_id, relation, weight, is_valid)
            VALUES ('tool:a', 'skill:b', 'calls', 1.0, 1)
            """
        )
    store.upsert_node_embedding("tool:a", "alpha tool")
    store.upsert_node_embedding("skill:b", "beta skill")

    old_note = mem.create_note(
        content="Old decision content",
        source_type="decision",
        context_description="Old decision",
        keywords=["old"],
        tags=["v1"],
    )
    new_note = mem.create_note(
        content="New decision content",
        source_type="decision",
        context_description="New decision",
        keywords=["new"],
        tags=["v2"],
    )
    mem.supersede_note(old_note.id, new_note.id)

    app = create_app(
        tmp_git_workspace,
        db=daemon_core_db,
        adapter=MockLiteRTAdapter(responses=[]),
        write_descriptor=False,
    )
    with TestClient(app) as client:
        all_nodes = _rpc(client, "graph.query", {"query": "", "top_k": 10})
        ids = {n["id"] for n in all_nodes["nodes"]}
        assert {"tool:a", "skill:b"} <= ids
        assert len(all_nodes["edges"]) == 1

        only_tools = _rpc(
            client, "graph.query", {"query": "", "kind": "tool", "top_k": 10}
        )
        assert [n["id"] for n in only_tools["nodes"]] == ["tool:a"]

        active_mem = _rpc(client, "memory.search", {"query": "", "top_k": 10})
        active_ids = {n["id"] for n in active_mem["notes"]}
        assert new_note.id in active_ids
        assert old_note.id not in active_ids

        all_mem = _rpc(
            client,
            "memory.search",
            {"query": "", "top_k": 10, "include_superseded": True},
        )
        by_id = {n["id"]: n for n in all_mem["notes"]}
        assert old_note.id in by_id
        assert by_id[old_note.id]["metadata"]["superseded_by"] == new_note.id


@requires_daemon
@requires_sqlite_vec
def test_daemon_health_exposes_active_tokens(
    tmp_git_workspace: Path, daemon_core_db: CoreDatabase
) -> None:
    cm = ContextManager(daemon_core_db, "sess:healthcheck", max_token_budget=8000)
    cm.append_message("user", "hello " * 20)

    app = create_app(
        tmp_git_workspace,
        db=daemon_core_db,
        adapter=MockLiteRTAdapter(responses=[]),
        write_descriptor=False,
    )
    with TestClient(app) as client:
        health = client.get("/health").json()
        assert health["active_session_id"] == "sess:healthcheck"
        assert health["active_tokens"] > 0


@requires_daemon
@requires_sqlite_vec
def test_goal_runner_emits_verify_stream_on_escalated(
    tmp_git_workspace: Path, daemon_core_db: CoreDatabase
) -> None:
    events: list[dict[str, Any]] = []

    async def _on_event(env: dict[str, Any]) -> None:
        events.append(env)

    runner = GoalRunner(
        db=daemon_core_db,
        workspace=tmp_git_workspace,
        adapter=MockLiteRTAdapter(responses=["no-op", "no-op"]),
        verify_timeout=10.0,
    )
    res = asyncio.run(
        runner.run(
            goal="Always fail check",
            verify_cmd="python -c \"import sys; sys.exit(1)\"",
            target_files=[],
            max_attempts=2,
            on_event=_on_event,
        )
    )
    assert res.status == "escalated"
    verify_logs = [
        e["params"]["log_line"]
        for e in events
        if e.get("method") == "task.stream" and e["params"]["phase"] == "verify"
    ]
    assert any("ESCALATED" in line for line in verify_logs)
