"""Unit tests for CapabilityStore schema, FTS5 sync, scope precedence, and tokens."""

from __future__ import annotations

from pathlib import Path

from buddhi.capabilities.store import CapabilityStore
from buddhi.core.models import CapabilityEdge
from buddhi.core.tokens import estimate_tokens, truncate_to_tokens


def test_store_crud_and_fts_sync(tmp_path: Path) -> None:
    store = CapabilityStore(tmp_path / "cap.db")
    node, written = store.upsert_capability(
        name="deploy-app",
        cap_type="skill",
        scope="global",
        summary="Deploy production service safely",
        body="Run rollout checks and monitor latency.",
        tags=["deploy", "release"],
        origin="user",
    )
    assert written is True
    assert node.id == "global:skill:deploy-app"

    hits = store.fts_search("rollout latency")
    assert hits and hits[0][0] == node.id

    # Update body and confirm FTS trigger reflects new term
    store.upsert_capability(
        name="deploy-app",
        cap_type="skill",
        scope="global",
        summary="Deploy canary service",
        body="Use bluegreen traffic shifting.",
        tags=["deploy"],
        origin="user",
    )
    hits_new = store.fts_search("bluegreen")
    assert hits_new and hits_new[0][0] == node.id
    assert store.fts_search("rollout") == []


def test_scope_precedence_repo_overrides_global(tmp_path: Path) -> None:
    store = CapabilityStore(tmp_path / "cap.db")
    store.upsert_capability(
        name="lint",
        cap_type="rule",
        scope="global",
        summary="Global lint rule",
        body="Global body",
        origin="builtin",
    )
    store.upsert_capability(
        name="lint",
        cap_type="rule",
        scope="repo:abc123456789",
        summary="Repo override lint rule",
        body="Repo body",
        origin="user",
    )
    effective = store.list_effective(repo_scope="repo:abc123456789")
    assert len(effective) == 1
    assert effective[0].scope == "repo:abc123456789"
    assert effective[0].summary == "Repo override lint rule"


def test_token_estimator_and_truncation() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("a" * 400) == 100
    text = "\n".join(f"line {i} content" for i in range(50))
    out, truncated = truncate_to_tokens(text, 20)
    assert truncated is True
    assert "[truncated for token budget]" in out
    assert len(out) < len(text)


def test_delete_blocked_when_mandatory_dependent_exists(tmp_path: Path) -> None:
    import pytest

    from buddhi.core.security import ValidationError

    store = CapabilityStore(tmp_path / "cap.db")
    a, _ = store.upsert_capability(name="base", cap_type="skill", summary="base", body="b")
    b, _ = store.upsert_capability(
        name="child",
        cap_type="skill",
        summary="child",
        body="c",
        edges=[CapabilityEdge(source_id="global:skill:child", target_id=a.id, relation="requires_skill")],
    )
    assert b.id == "global:skill:child"
    with pytest.raises(ValidationError) as exc_info:
        store.delete_capability(a.id)
    assert exc_info.value.code == "has_dependents"
    assert store.delete_capability(a.id, force=True) is True


def test_codegraph_rebuilds_legacy_nodes_table_without_seq_id(tmp_path: Path) -> None:
    import sqlite3

    from buddhi.codegraph.extractor import ExtractedNode
    from buddhi.codegraph.store import CodeGraphStore

    db_path = tmp_path / "tree-graph.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE nodes (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            name TEXT NOT NULL
        );
        CREATE TABLE edges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id TEXT NOT NULL,
            target_id TEXT NOT NULL,
            kind TEXT NOT NULL
        );
        PRAGMA user_version = 2;
        """
    )
    conn.close()

    store = CodeGraphStore(db_path)
    counts = store.replace_all(
        root_path=str(tmp_path),
        nodes=[
            ExtractedNode(
                id="sym:alpha",
                kind="function",
                name="alpha",
                qualified_name="pkg.alpha",
                file_path="pkg/mod.py",
                language="python",
                start_line=1,
                end_line=3,
                parent_id=None,
                signature="def alpha() -> None",
                snippet="def alpha() -> None: pass",
            )
        ],
        edges=[],
    )
    assert counts["nodes"] == 1
    assert counts["edges"] == 0
    hits = store.search_fts("alpha")
    assert len(hits) == 1
    assert hits[0]["id"] == "sym:alpha"
