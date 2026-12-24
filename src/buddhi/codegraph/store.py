"""Lean SQLite STRICT + WAL + FTS5 store for per-repo `tree-graph.db`."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from buddhi.codegraph.extractor import ExtractedEdge, ExtractedNode
from buddhi.core.hashing import utc_now_iso
from buddhi.core.security import sanitize_fts_query

CODEGRAPH_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS nodes (
    seq_id         INTEGER PRIMARY KEY,
    id             TEXT NOT NULL UNIQUE,
    kind           TEXT NOT NULL,
    name           TEXT NOT NULL,
    qualified_name TEXT,
    file_path      TEXT,
    language       TEXT,
    start_line     INTEGER,
    end_line       INTEGER,
    parent_id      TEXT,
    signature      TEXT,
    external       INTEGER NOT NULL DEFAULT 0 CHECK (external IN (0, 1)),
    snippet        TEXT,
    community_id   INTEGER
) STRICT;

CREATE TABLE IF NOT EXISTS edges (
    id               INTEGER PRIMARY KEY,
    source_id        TEXT NOT NULL,
    target_id        TEXT NOT NULL,
    kind             TEXT NOT NULL,
    resolved         INTEGER NOT NULL DEFAULT 1 CHECK (resolved IN (0, 1)),
    confidence       TEXT NOT NULL DEFAULT 'EXTRACTED',
    confidence_score REAL NOT NULL DEFAULT 1.0,
    context          TEXT NOT NULL DEFAULT 'contains'
) STRICT;

CREATE TABLE IF NOT EXISTS communities (
    id          INTEGER PRIMARY KEY,
    label       TEXT NOT NULL,
    node_count  INTEGER NOT NULL,
    cohesion    REAL NOT NULL,
    hub_node_id TEXT,
    top_files   TEXT NOT NULL DEFAULT '[]'
) STRICT;

CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(
    name,
    qualified_name,
    signature,
    file_path,
    content='nodes',
    content_rowid='seq_id',
    tokenize='unicode61'
);

CREATE INDEX IF NOT EXISTS idx_nodes_parent ON nodes(parent_id);
CREATE INDEX IF NOT EXISTS idx_nodes_kind   ON nodes(kind);
CREATE INDEX IF NOT EXISTS idx_nodes_file   ON nodes(file_path);
CREATE INDEX IF NOT EXISTS idx_edges_src    ON edges(source_id, kind);
CREATE INDEX IF NOT EXISTS idx_edges_tgt    ON edges(target_id, kind);
"""


class CodeGraphStore:
    """Per-repo SQLite code graph store."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path).resolve()

    def _connect(self, *, read_only: bool = False) -> sqlite3.Connection:
        if read_only:
            uri = f"file:{self.db_path.as_posix()}?mode=ro"
            conn = sqlite3.connect(uri, uri=True, timeout=5.0, isolation_level=None)
        else:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000;")
        conn.execute("PRAGMA trusted_schema = OFF;")
        if not read_only:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    def _ensure_schema(self, conn: sqlite3.Connection) -> None:
        node_cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(nodes);").fetchall()}
        if node_cols and "seq_id" not in node_cols:
            conn.executescript(
                """
                DROP TABLE IF EXISTS nodes_fts;
                DROP TABLE IF EXISTS edges;
                DROP TABLE IF EXISTS nodes;
                DROP TABLE IF EXISTS communities;
                DROP TABLE IF EXISTS meta;
                """
            )
        conn.executescript(CODEGRAPH_SCHEMA_SQL)
        conn.execute("PRAGMA user_version = 2;")

    def replace_all(
        self,
        *,
        root_path: str,
        nodes: list[ExtractedNode],
        edges: list[ExtractedEdge],
    ) -> dict[str, int]:
        conn = self._connect()
        try:
            self._ensure_schema(conn)
            conn.execute("BEGIN IMMEDIATE;")
            conn.execute("DELETE FROM edges;")
            conn.execute("DELETE FROM nodes;")
            conn.execute("DELETE FROM communities;")
            conn.executemany(
                """
                INSERT OR REPLACE INTO nodes(
                    id, kind, name, qualified_name, file_path, language,
                    start_line, end_line, parent_id, signature, external, snippet
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?);
                """,
                [
                    (
                        n.id,
                        n.kind,
                        n.name,
                        n.qualified_name,
                        n.file_path,
                        n.language,
                        n.start_line,
                        n.end_line,
                        n.parent_id,
                        n.signature,
                        n.snippet,
                    )
                    for n in nodes
                ],
            )
            conn.executemany(
                """
                INSERT INTO edges(
                    source_id, target_id, kind, resolved, confidence, confidence_score, context
                ) VALUES (?, ?, ?, 1, ?, ?, ?);
                """,
                [
                    (
                        e.source_id,
                        e.target_id,
                        e.kind,
                        e.confidence,
                        e.confidence_score,
                        e.context,
                    )
                    for e in edges
                ],
            )
            conn.execute("INSERT INTO nodes_fts(nodes_fts) VALUES('rebuild');")
            meta_rows = [
                ("schema_version", "2"),
                ("generated_at", utc_now_iso()),
                ("root_path", root_path),
                ("node_count", str(len(nodes))),
                ("edge_count", str(len(edges))),
            ]
            conn.executemany("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?);", meta_rows)
            conn.execute("COMMIT;")
            return {"nodes": len(nodes), "edges": len(edges)}
        except Exception:
            try:
                conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    def stats(self) -> dict[str, Any]:
        if not self.db_path.is_file():
            return {"nodes": 0, "edges": 0, "db_exists": False}
        conn = self._connect(read_only=True)
        try:
            n = int(conn.execute("SELECT COUNT(*) FROM nodes;").fetchone()[0])
            e = int(conn.execute("SELECT COUNT(*) FROM edges;").fetchone()[0])
            return {"nodes": n, "edges": e, "db_exists": True, "db_path": str(self.db_path)}
        finally:
            conn.close()

    def search_fts(self, query: str, *, limit: int = 10) -> list[dict[str, Any]]:
        if not self.db_path.is_file():
            return []
        fts_q = sanitize_fts_query(query)
        if not fts_q:
            return []
        conn = self._connect(read_only=True)
        try:
            rows = conn.execute(
                """
                SELECT n.id, n.kind, n.name, n.qualified_name, n.file_path,
                       n.start_line, n.end_line, n.signature,
                       bm25(nodes_fts) AS score
                FROM nodes_fts
                JOIN nodes n ON n.seq_id = nodes_fts.rowid
                WHERE nodes_fts MATCH ?
                ORDER BY score ASC
                LIMIT ?;
                """,
                (fts_q, limit),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def god_nodes(self, *, top_n: int = 10) -> list[dict[str, Any]]:
        if not self.db_path.is_file():
            return []
        conn = self._connect(read_only=True)
        try:
            rows = conn.execute(
                """
                SELECT n.id, n.kind, n.name, n.file_path,
                       COUNT(e.id) AS degree
                FROM nodes n
                LEFT JOIN edges e ON e.source_id = n.id OR e.target_id = n.id
                GROUP BY n.id
                ORDER BY degree DESC, n.id ASC
                LIMIT ?;
                """,
                (top_n,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def find_symbol(self, symbol: str, *, rel_path: str | None = None) -> dict[str, Any] | None:
        if not self.db_path.is_file():
            return None
        conn = self._connect(read_only=True)
        try:
            if rel_path:
                row = conn.execute(
                    "SELECT * FROM nodes WHERE name = ? AND file_path = ? LIMIT 1;",
                    (symbol, rel_path),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM nodes WHERE name = ? OR qualified_name = ? LIMIT 1;",
                    (symbol, symbol),
                ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()
