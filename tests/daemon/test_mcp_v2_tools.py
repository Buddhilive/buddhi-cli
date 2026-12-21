"""Tests for ``buddhi-mcp`` v2 tools and v1 regression guard (US3 / SC-004)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conftest import make_py_verify_cmd, requires_mcp, requires_sqlite_vec

from buddhi.core.context_manager import ContextManager
from buddhi.core.embeddings import HashTFIDFEmbeddingProvider
from buddhi.core.memory_engine import MemoryEngine
from buddhi.core.tool_attention import ToolVectorStore
from buddhi.daemon.litert_adapter import MockLiteRTAdapter


def _seed_tool_node(
    db: Any,
    provider: HashTFIDFEmbeddingProvider,
    node_id: str,
    name: str,
    summary: str,
    payload: dict[str, Any],
) -> None:
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO graph_nodes (id, kind, name, summary, payload_json, reliability_score, version, updated_at)
            VALUES (?, 'tool', ?, ?, ?, 0.95, 1, '2026-01-01T00:00:00+00:00')
            """,
            (node_id, name, summary, json.dumps(payload)),
        )
    ToolVectorStore(db, provider).upsert_node_embedding(node_id, f"{name} {summary}")


@requires_mcp
def test_mcp_registers_all_7_v1_and_4_v2_tools() -> None:
    from buddhi.mcp import server

    names = {t.name for t in server.mcp._tool_manager.list_tools()}
    expected_v1 = {
        "buddhi_graph",
        "buddhi_search",
        "buddhi_read",
        "buddhi_memory",
        "check_contrast",
        "verify_a11y",
        "stage_skill",
    }
    expected_v2 = {
        "buddhi_attention_route",
        "buddhi_load_schema",
        "buddhi_memory_recall",
        "buddhi_delegate_task",
    }
    assert expected_v1.issubset(names)
    assert expected_v2.issubset(names)


@requires_sqlite_vec
def test_attention_route_and_load_schema(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    from buddhi.mcp.tools.attention import execute_attention_route, execute_load_schema

    provider = HashTFIDFEmbeddingProvider(dimension=768)
    _seed_tool_node(
        daemon_core_db,
        provider,
        "tool:search_code",
        "search_code",
        "Search codebase symbols by semantic query",
        {"schema": {"type": "object", "properties": {"q": {"type": "string"}}}},
    )
    _seed_tool_node(
        daemon_core_db,
        provider,
        "tool:run_tests",
        "run_tests",
        "Execute pytest verification suite",
        {"schema": {"type": "object", "properties": {"path": {"type": "string"}}}},
    )
    daemon_core_db.close()

    routed_raw = execute_attention_route(
        "semantic codebase search", top_k=2, root_path=tmp_git_workspace
    )
    routed = json.loads(routed_raw)
    assert len(routed) == 2
    for item in routed:
        assert "payload_json" not in item
        assert {
            "id",
            "kind",
            "name",
            "summary",
            "reliability_score",
            "distance",
        } == set(item.keys())

    loaded_raw = execute_load_schema(["tool:search_code"], root_path=tmp_git_workspace)
    loaded = json.loads(loaded_raw)
    assert list(loaded.keys()) == ["tool:search_code"]
    assert loaded["tool:search_code"]["schema"]["type"] == "object"


@requires_sqlite_vec
def test_memory_recall_excludes_superseded_and_gates_archival(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    from buddhi.mcp.tools.recall import execute_memory_recall

    provider = HashTFIDFEmbeddingProvider(dimension=768)
    mem = MemoryEngine(daemon_core_db, provider)
    old = mem.create_note(
        "Deprecated sqlite cache note",
        source_type="decision",
        context_description="cache policy",
        keywords=["cache"],
    )
    new = mem.create_note(
        "Active sqlite WAL cache note",
        source_type="decision",
        context_description="cache policy v2",
        keywords=["cache", "wal"],
    )
    mem.supersede_note(old.id, new)

    # Seed an evicted archival message
    ctx = ContextManager(daemon_core_db, "sess:arch", max_token_budget=8000)
    ctx.append_message("user", "archived_token_marker cache discussion")
    with daemon_core_db.transaction() as conn:
        conn.execute(
            "UPDATE recall_messages SET is_evicted = 1 WHERE session_id = 'sess:arch'"
        )
    daemon_core_db.close()

    default_hits = json.loads(
        execute_memory_recall(
            "cache", include_archival=False, top_k=10, root_path=tmp_git_workspace
        )
    )
    ids = {h["id"] for h in default_hits}
    assert new.id in ids
    assert old.id not in ids
    assert all(h["source"] == "memory_note" for h in default_hits)

    arch_hits = json.loads(
        execute_memory_recall(
            "archived_token_marker",
            include_archival=True,
            top_k=10,
            root_path=tmp_git_workspace,
        )
    )
    assert any(h["source"] == "archival_message" for h in arch_hits)


@requires_sqlite_vec
def test_delegate_task_falls_back_in_process_when_daemon_absent(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    from buddhi.mcp.tools.delegate import execute_delegate_task

    daemon_core_db.close()
    adapter = MockLiteRTAdapter(
        responses=[
            json.dumps(
                {
                    "patches": [
                        {
                            "path": "target.py",
                            "search": "VALUE = 1",
                            "replace": "VALUE = 12",
                        }
                    ]
                }
            )
        ]
    )
    verify_cmd = make_py_verify_cmd(
        "from pathlib import Path; assert 'VALUE = 12' in Path('target.py').read_text(encoding='utf-8')"
    )
    raw = execute_delegate_task(
        goal="Set VALUE to 12",
        verify_cmd=verify_cmd,
        target_files=["target.py"],
        max_attempts=2,
        root_path=tmp_git_workspace,
        adapter=adapter,
    )
    payload = json.loads(raw)
    assert payload["status"] == "passed"
    assert payload["attempts"] == 1
    assert "VALUE = 12" in payload["diff_summary"]


def test_delegate_task_uses_daemon_http_when_available(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from buddhi.mcp.tools import delegate

    captured: dict[str, Any] = {}

    def fake_submit(host: str, port: int, **kwargs: Any) -> dict[str, Any]:
        captured["host"] = host
        captured["port"] = port
        captured.update(kwargs)
        return {
            "task_id": "task:remote1",
            "status": "passed",
            "attempts": 1,
            "diff_summary": "+VALUE = 2",
            "verification_output": "ok",
        }

    monkeypatch.setattr(delegate, "_submit_via_daemon_http", fake_submit)
    raw = delegate.execute_delegate_task(
        goal="Remote goal",
        verify_cmd="pytest",
        target_files=["target.py"],
        root_path=tmp_path,
    )
    payload = json.loads(raw)
    assert payload["task_id"] == "task:remote1"
    assert captured["parent_source"] == "antigravity_mcp"


def test_attention_route_degrades_gracefully_without_sqlite_vec(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from buddhi.core import db as core_db_mod
    from buddhi.core.errors import SqliteVecNotInstalledError
    from buddhi.mcp.tools.attention import execute_attention_route

    def fake_load(_conn: Any) -> None:
        raise SqliteVecNotInstalledError("sqlite-vec missing in test")

    monkeypatch.setattr(core_db_mod, "_load_sqlite_vec", fake_load)
    payload = json.loads(execute_attention_route("anything", root_path=tmp_path))
    assert "error" in payload
    assert "sqlite-vec" in payload["error"]


@requires_sqlite_vec
def test_load_schema_reuses_lru_cache_across_calls(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    from buddhi.core.db import CoreDatabase
    from buddhi.mcp.tools.attention import (
        _SCHEMA_LOADERS,
        clear_schema_loader_cache,
        execute_load_schema,
    )

    clear_schema_loader_cache(tmp_git_workspace)
    with daemon_core_db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO graph_nodes (id, kind, name, summary, payload_json, version, updated_at)
            VALUES (?, 'tool', ?, ?, ?, 1, '2026-12-21T00:00:00Z')
            """,
            (
                "tool:cached_tool",
                "cached_tool",
                "Cached test tool",
                json.dumps({"v": 1}),
            ),
        )
    daemon_core_db.close()

    first = json.loads(
        execute_load_schema(["tool:cached_tool"], root_path=tmp_git_workspace)
    )
    assert first["tool:cached_tool"] == {"v": 1}

    second = json.loads(
        execute_load_schema(["tool:cached_tool"], root_path=tmp_git_workspace)
    )
    assert second["tool:cached_tool"] == {"v": 1}
    loader = _SCHEMA_LOADERS[tmp_git_workspace.resolve()]
    assert loader.cache_stats()["hits"] >= 1

    # Bump version in core.db and verify fresh payload is loaded
    with (
        CoreDatabase(tmp_git_workspace, embedding_dim=768) as db,
        db.transaction() as conn,
    ):
        conn.execute(
            "UPDATE graph_nodes SET payload_json = ?, version = 2 WHERE id = ?",
            (json.dumps({"v": 2}), "tool:cached_tool"),
        )

    third = json.loads(
        execute_load_schema(["tool:cached_tool"], root_path=tmp_git_workspace)
    )
    assert third["tool:cached_tool"] == {"v": 2}
    clear_schema_loader_cache(tmp_git_workspace)
