"""Tests for ``buddhi.core.db`` (US1 / SC-001)."""

from __future__ import annotations

import builtins
import sqlite3
import sys
from pathlib import Path
from typing import Any

import pytest
from conftest import requires_sqlite_vec

from buddhi.core.db import CoreDatabase
from buddhi.core.errors import (
    EmbeddingDimensionMismatchError,
    SqliteVecNotInstalledError,
)


@requires_sqlite_vec
def test_init_creates_db_pragmas_and_schema(tmp_path: Path) -> None:
    db_path = tmp_path / ".buddhi" / "core.db"
    with CoreDatabase(tmp_path) as db:
        assert db_path.is_file()
        assert db.db_path == db_path.resolve()

        journal = db.conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert str(journal).lower() == "wal"

        fk = db.conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk == 1

        busy = db.conn.execute("PRAGMA busy_timeout").fetchone()[0]
        assert busy == 5000

        vec_ver = db.conn.execute("SELECT vec_version()").fetchone()[0]
        assert isinstance(vec_ver, str) and vec_ver

        tables = {
            row[0]
            for row in db.conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        expected = {
            "schema_migrations",
            "graph_nodes",
            "graph_edges",
            "node_embeddings",
            "memory_notes",
            "recall_messages",
            "session_state",
            "task_runs",
        }
        assert expected.issubset(tables)


@requires_sqlite_vec
def test_migrations_are_idempotent_and_preserve_rows(tmp_path: Path) -> None:
    with CoreDatabase(tmp_path) as db:
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "tool:alpha",
                    "tool",
                    "alpha",
                    "Alpha tool",
                    "{}",
                    "2026-12-20T00:00:00Z",
                ),
            )
            conn.execute(
                "INSERT INTO session_state (session_id, working_context, updated_at) "
                "VALUES (?, ?, ?)",
                ("sess-1", "ctx", "2026-12-20T00:00:00Z"),
            )
        count_first = db.conn.execute(
            "SELECT COUNT(*) FROM schema_migrations"
        ).fetchone()[0]

    with CoreDatabase(tmp_path) as db:
        count_second = db.conn.execute(
            "SELECT COUNT(*) FROM schema_migrations"
        ).fetchone()[0]
        assert count_second == count_first == 1

        node = db.conn.execute(
            "SELECT id, kind, name FROM graph_nodes WHERE id = ?", ("tool:alpha",)
        ).fetchone()
        assert node is not None
        assert node["name"] == "alpha"

        sess = db.conn.execute(
            "SELECT session_id, working_context FROM session_state WHERE session_id = ?",
            ("sess-1",),
        ).fetchone()
        assert sess is not None
        assert sess["working_context"] == "ctx"


@requires_sqlite_vec
def test_node_embeddings_dimension_default_768_and_configurable_384(
    tmp_path: Path,
) -> None:
    with CoreDatabase(tmp_path / "d768") as db768:
        assert db768.embedding_dim == 768
        sql768 = db768.conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'node_embeddings'"
        ).fetchone()[0]
        assert "FLOAT[768]" in sql768.upper()

    with CoreDatabase(tmp_path / "d384", embedding_dim=384) as db384:
        assert db384.embedding_dim == 384
        sql384 = db384.conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'node_embeddings'"
        ).fetchone()[0]
        assert "FLOAT[384]" in sql384.upper()


def test_invalid_embedding_dimension_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="embedding_dim"):
        CoreDatabase(tmp_path, embedding_dim=123)


@requires_sqlite_vec
def test_dimension_mismatch_on_reopen_raises_explicit_error(tmp_path: Path) -> None:
    with CoreDatabase(tmp_path, embedding_dim=768):
        pass

    with pytest.raises(EmbeddingDimensionMismatchError, match="768"):
        CoreDatabase(tmp_path, embedding_dim=384)


@requires_sqlite_vec
def test_transaction_rolls_back_on_error(core_db: CoreDatabase) -> None:
    with (
        pytest.raises(RuntimeError, match="boom"),
        core_db.transaction() as conn,
    ):
        conn.execute(
            "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("n1", "tool", "one", "", "{}", "2026-12-20T00:00:00Z"),
        )
        conn.execute(
            "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("n2", "tool", "two", "", "{}", "2026-12-20T00:00:00Z"),
        )
        raise RuntimeError("boom")

    count = core_db.conn.execute("SELECT COUNT(*) FROM graph_nodes").fetchone()[0]
    assert count == 0


@requires_sqlite_vec
def test_nested_savepoint_rollback_preserves_outer_write(core_db: CoreDatabase) -> None:
    with core_db.transaction() as conn:
        conn.execute(
            "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("outer", "tool", "outer", "", "{}", "2026-12-20T00:00:00Z"),
        )
        with (
            pytest.raises(ValueError, match="inner"),
            core_db.transaction() as inner,
        ):
            inner.execute(
                "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ("inner", "tool", "inner", "", "{}", "2026-12-20T00:00:00Z"),
            )
            raise ValueError("inner")

    ids = {r[0] for r in core_db.conn.execute("SELECT id FROM graph_nodes").fetchall()}
    assert ids == {"outer"}


def test_missing_sqlite_vec_raises_actionable_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "sqlite_vec":
            raise ImportError("No module named 'sqlite_vec'")
        return real_import(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, "sqlite_vec", raising=False)
    monkeypatch.setattr(builtins, "__import__", fake_import)

    with pytest.raises(SqliteVecNotInstalledError, match=r"buddhi-ai\[core\]"):
        CoreDatabase(tmp_path)


@requires_sqlite_vec
def test_concurrent_connections_respect_wal_and_busy_timeout(tmp_path: Path) -> None:
    with CoreDatabase(tmp_path) as db1, CoreDatabase(tmp_path) as db2:
        with db1.transaction() as c1:
            c1.execute(
                "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ("c1", "tool", "c1", "", "{}", "2026-12-20T00:00:00Z"),
            )
        row = db2.conn.execute(
            "SELECT id FROM graph_nodes WHERE id = ?", ("c1",)
        ).fetchone()
        assert row is not None and row[0] == "c1"

        with db2.transaction() as c2:
            c2.execute(
                "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ("c2", "tool", "c2", "", "{}", "2026-12-20T00:00:00Z"),
            )
        rows = {r[0] for r in db1.conn.execute("SELECT id FROM graph_nodes").fetchall()}
        assert rows == {"c1", "c2"}


@requires_sqlite_vec
def test_foreign_keys_enforced(core_db: CoreDatabase) -> None:
    with (
        pytest.raises(sqlite3.IntegrityError),
        core_db.transaction() as conn,
    ):
        conn.execute(
            "INSERT INTO graph_edges (source_id, target_id, relation) VALUES (?, ?, ?)",
            ("missing-a", "missing-b", "calls"),
        )
