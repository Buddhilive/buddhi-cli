"""Tests for ``buddhi.core.graph_sync`` and CLI conditional hooks (US2 / SC-004, SC-005)."""

from __future__ import annotations

import builtins
import hashlib
import sys
from pathlib import Path
from typing import Any

import pytest
from conftest import requires_sqlite_vec
from typer.testing import CliRunner

from buddhi.cli import app
from buddhi.core.db import CoreDatabase
from buddhi.core.errors import GraphSyncError
from buddhi.core.graph_sync import (
    maybe_sync_core_db,
    sync_capabilities_to_core,
    sync_code_graph_to_core,
)
from buddhi.graph.model import (
    FILE,
    CodeGraph,
    GraphNode,
    file_node_id,
)
from buddhi.persist.sqlite_writer import write_sqlite

runner = CliRunner()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@requires_sqlite_vec
def test_sync_projects_tree_graph_nodes_and_edges_read_only(
    tmp_path: Path, core_db: CoreDatabase, sample_tree_graph_db: Path
) -> None:
    before_hash = _sha256(sample_tree_graph_db)

    stats = sync_code_graph_to_core(tmp_path, core_db, include_capabilities=False)

    assert _sha256(sample_tree_graph_db) == before_hash
    assert stats.files_synced == 2
    assert stats.symbols_synced == 5
    assert stats.edges_upserted == 3

    nodes = {
        row["id"]: row
        for row in core_db.conn.execute(
            "SELECT id, kind, name, summary, payload_json, owner_node_id, version FROM graph_nodes"
        ).fetchall()
    }
    assert nodes["file:src/app.py"]["kind"] == "file"
    assert nodes["file:src/base.py"]["kind"] == "file"
    assert nodes["class:src/app.py::AppService"]["kind"] == "code_symbol"
    assert nodes["function:src/app.py::run"]["kind"] == "code_symbol"
    assert nodes["method:src/app.py::AppService.execute"]["kind"] == "code_symbol"
    assert nodes["module:src/app.py::app"]["kind"] == "code_symbol"
    assert nodes["file:src/app.py"]["owner_node_id"] is None  # skipped dir parent
    assert "external:os" not in nodes
    assert "dir:src" not in nodes

    edges = {
        (row["source_id"], row["target_id"], row["relation"]): row["is_valid"]
        for row in core_db.conn.execute(
            "SELECT source_id, target_id, relation, is_valid FROM graph_edges"
        ).fetchall()
    }
    assert edges[("file:src/app.py", "file:src/base.py", "imports")] == 1
    assert (
        edges[
            (
                "class:src/app.py::AppService",
                "class:src/base.py::BaseService",
                "depends_on",
            )
        ]
        == 1
    )
    assert (
        edges[
            (
                "function:src/app.py::run",
                "method:src/app.py::AppService.execute",
                "calls",
            )
        ]
        == 1
    )


@requires_sqlite_vec
def test_sync_conditional_version_bump_and_soft_edge_invalidation(
    tmp_path: Path, core_db: CoreDatabase, sample_tree_graph_db: Path
) -> None:
    # Pre-seed non-code nodes and live session state
    with core_db.transaction() as conn:
        for nid, kind in [
            ("tool:keep", "tool"),
            ("skill:keep", "skill"),
            ("agent:keep", "agent"),
            ("workflow:keep", "workflow"),
            ("mem:keep", "memory_note"),
        ]:
            conn.execute(
                "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (nid, kind, nid, "keep me", "{}", "2026-12-20T00:00:00Z"),
            )
        conn.execute(
            "INSERT INTO session_state (session_id, working_context, updated_at) "
            "VALUES (?, ?, ?)",
            ("live-sess", "active work", "2026-12-20T00:00:00Z"),
        )

    sync_code_graph_to_core(tmp_path, core_db, include_capabilities=False)

    # Second identical sync must NOT bump versions
    sync_code_graph_to_core(tmp_path, core_db, include_capabilities=False)
    v_unchanged = core_db.conn.execute(
        "SELECT version FROM graph_nodes WHERE id = ?", ("file:src/app.py",)
    ).fetchone()[0]
    assert v_unchanged == 1

    # Rewrite tree-graph.db with modified file node and removed edges
    smaller = CodeGraph(built_at_commit="def456")
    f_app = file_node_id("src/app.py")
    smaller.nodes[f_app] = GraphNode(
        id=f_app,
        kind=FILE,
        name="app.py",
        qualified_name="src/app.py",
        file_path="src/app.py",
        language="python",
        snippet="# changed",
    )
    write_sqlite(smaller, sample_tree_graph_db, root_path=str(tmp_path))

    stats = sync_code_graph_to_core(tmp_path, core_db, include_capabilities=False)
    assert stats.edges_invalidated == 3

    v_bumped = core_db.conn.execute(
        "SELECT version FROM graph_nodes WHERE id = ?", ("file:src/app.py",)
    ).fetchone()[0]
    assert v_bumped == 2

    valid_edges = core_db.conn.execute(
        "SELECT COUNT(*) FROM graph_edges WHERE is_valid = 1"
    ).fetchone()[0]
    invalid_edges = core_db.conn.execute(
        "SELECT COUNT(*) FROM graph_edges WHERE is_valid = 0"
    ).fetchone()[0]
    assert valid_edges == 0
    assert invalid_edges == 3

    # Non-code nodes & session_state survive intact
    kept = {
        r[0]
        for r in core_db.conn.execute(
            "SELECT id FROM graph_nodes WHERE id LIKE '%:keep'"
        ).fetchall()
    }
    assert kept == {
        "tool:keep",
        "skill:keep",
        "agent:keep",
        "workflow:keep",
        "mem:keep",
    }
    sess = core_db.conn.execute(
        "SELECT working_context FROM session_state WHERE session_id = ?",
        ("live-sess",),
    ).fetchone()
    assert sess is not None and sess[0] == "active work"


@requires_sqlite_vec
def test_capability_sync_indexes_skills_agents_and_mcp_tools(
    sample_capabilities_workspace: Path, core_db: CoreDatabase
) -> None:
    tools = [
        {
            "name": "buddhi_search",
            "description": "Search the code graph.",
            "inputSchema": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
            },
        }
    ]
    stats = sync_capabilities_to_core(
        sample_capabilities_workspace, core_db, mcp_tools=tools
    )
    assert stats.skills_synced == 1
    assert stats.agents_synced == 1
    assert stats.tools_synced == 1

    skill = core_db.conn.execute(
        "SELECT kind, summary, payload_json FROM graph_nodes WHERE id = ?",
        ("skill:demo-skill",),
    ).fetchone()
    assert skill is not None
    assert skill["kind"] == "skill"
    assert "skill indexing" in skill["summary"]
    assert "Detailed instructions" in skill["payload_json"]

    agent = core_db.conn.execute(
        "SELECT kind, summary, payload_json FROM graph_nodes WHERE id = ?",
        ("agent:demo-agent",),
    ).fetchone()
    assert agent is not None
    assert agent["kind"] == "agent"
    assert "agent indexing" in agent["summary"]

    tool = core_db.conn.execute(
        "SELECT kind, summary, payload_json FROM graph_nodes WHERE id = ?",
        ("tool:buddhi_search",),
    ).fetchone()
    assert tool is not None
    assert tool["kind"] == "tool"
    assert "Search the code graph." in tool["summary"]
    assert "inputSchema" in tool["payload_json"]


@requires_sqlite_vec
def test_capability_sync_preserves_frontmatter_description_when_body_empty(
    tmp_path: Path, core_db: CoreDatabase
) -> None:
    skill_dir = tmp_path / ".agents" / "skills" / "empty-body"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: empty-body\ndescription: Frontmatter-only skill description\n---\n",
        encoding="utf-8",
    )
    agents_dir = tmp_path / ".agents" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "empty-body.md").write_text(
        "---\nname: empty-body\ndescription: Frontmatter-only agent description\n---\n",
        encoding="utf-8",
    )

    stats = sync_capabilities_to_core(tmp_path, core_db)
    assert stats.skills_synced == 1
    assert stats.agents_synced == 1

    skill_summary = core_db.conn.execute(
        "SELECT summary FROM graph_nodes WHERE id = ?", ("skill:empty-body",)
    ).fetchone()[0]
    agent_summary = core_db.conn.execute(
        "SELECT summary FROM graph_nodes WHERE id = ?", ("agent:empty-body",)
    ).fetchone()[0]
    assert skill_summary == "Frontmatter-only skill description"
    assert agent_summary == "Frontmatter-only agent description"


@requires_sqlite_vec
def test_sync_missing_tree_graph_fails_cleanly_without_corrupting_core_db(
    tmp_path: Path, core_db: CoreDatabase
) -> None:
    with core_db.transaction() as conn:
        conn.execute(
            "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("tool:existing", "tool", "existing", "", "{}", "2026-12-20T00:00:00Z"),
        )

    with pytest.raises(GraphSyncError, match="tree-graph.db"):
        sync_code_graph_to_core(tmp_path, core_db, include_capabilities=False)

    assert core_db.conn.execute("SELECT COUNT(*) FROM graph_nodes").fetchone()[0] == 1


def test_cli_generate_without_core_db_does_not_create_it_or_import_sqlite_vec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "hello.py").write_text(
        "def greet() -> str:\n    return 'hi'\n", encoding="utf-8"
    )

    real_import = builtins.__import__

    def forbid_sqlite_vec(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "sqlite_vec":
            raise AssertionError("sqlite_vec must not be imported without core.db")
        return real_import(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, "sqlite_vec", raising=False)
    monkeypatch.setattr(builtins, "__import__", forbid_sqlite_vec)

    result = runner.invoke(app, ["generate", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert not (tmp_path / ".buddhi" / "core.db").exists()
    assert maybe_sync_core_db(tmp_path) is None


@requires_sqlite_vec
def test_cli_generate_with_existing_core_db_auto_syncs(tmp_path: Path) -> None:
    (tmp_path / "hello.py").write_text(
        "def greet() -> str:\n    return 'hi'\n", encoding="utf-8"
    )

    with CoreDatabase(tmp_path) as db, db.transaction() as conn:
        conn.execute(
            "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("tool:keep", "tool", "keep", "Keep me", "{}", "2026-12-20T00:00:00Z"),
        )
        conn.execute(
            "INSERT INTO session_state (session_id, working_context, updated_at) "
            "VALUES (?, ?, ?)",
            ("sess-keep", "active", "2026-12-20T00:00:00Z"),
        )

    result = runner.invoke(app, ["generate", str(tmp_path)])
    assert result.exit_code == 0, result.output

    with CoreDatabase(tmp_path) as db:
        symbols = db.conn.execute(
            "SELECT COUNT(*) FROM graph_nodes WHERE kind = 'code_symbol'"
        ).fetchone()[0]
        assert symbols >= 1
        tool = db.conn.execute(
            "SELECT id FROM graph_nodes WHERE id = 'tool:keep'"
        ).fetchone()
        assert tool is not None
        sess = db.conn.execute(
            "SELECT working_context FROM session_state WHERE session_id = 'sess-keep'"
        ).fetchone()
        assert sess is not None and sess[0] == "active"
