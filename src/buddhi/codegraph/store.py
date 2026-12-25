"""SQLite STRICT + WAL + FTS5 store (schema v3) for per-repo `tree-graph.db`."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from buddhi.codegraph.models import (
    SCHEMA_VERSION,
    CommunityInfo,
    ExtractedEdge,
    ExtractedNode,
    FileHashRecord,
)
from buddhi.core.hashing import utc_now_iso
from buddhi.core.security import sanitize_fts_query

TABLES_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS file_hashes (
    file_path    TEXT PRIMARY KEY,
    content_hash TEXT NOT NULL,
    mtime_ns     INTEGER NOT NULL,
    size_bytes   INTEGER NOT NULL,
    language     TEXT NOT NULL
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
"""

INDEXES_SQL = """
CREATE INDEX IF NOT EXISTS idx_nodes_parent    ON nodes(parent_id);
CREATE INDEX IF NOT EXISTS idx_nodes_kind      ON nodes(kind);
CREATE INDEX IF NOT EXISTS idx_nodes_file      ON nodes(file_path);
CREATE INDEX IF NOT EXISTS idx_nodes_name      ON nodes(name);
CREATE INDEX IF NOT EXISTS idx_nodes_community ON nodes(community_id);
CREATE INDEX IF NOT EXISTS idx_edges_src       ON edges(source_id, kind);
CREATE INDEX IF NOT EXISTS idx_edges_tgt       ON edges(target_id, kind);
CREATE INDEX IF NOT EXISTS idx_edges_kind_conf ON edges(kind, confidence_score);
"""

DROP_INDEXES_SQL = """
DROP INDEX IF EXISTS idx_nodes_parent;
DROP INDEX IF EXISTS idx_nodes_kind;
DROP INDEX IF EXISTS idx_nodes_file;
DROP INDEX IF EXISTS idx_nodes_name;
DROP INDEX IF EXISTS idx_nodes_community;
DROP INDEX IF EXISTS idx_edges_src;
DROP INDEX IF EXISTS idx_edges_tgt;
DROP INDEX IF EXISTS idx_edges_kind_conf;
"""


class CodeGraphStore:
    """Per-repo SQLite code graph store (schema v3)."""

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
        conn.execute("PRAGMA cache_size = -16000;")
        if not read_only:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    @contextmanager
    def read_session(self) -> Iterator[sqlite3.Connection]:
        """Yield a reusable read-only SQLite connection for sub-ms multi-query sessions."""
        conn = self._connect(read_only=True)
        try:
            yield conn
        finally:
            conn.close()

    def _ensure_schema(self, conn: sqlite3.Connection, *, create_indexes: bool = True) -> None:
        tables = {
            str(r[0])
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()
        }
        node_cols = (
            {str(r[1]) for r in conn.execute("PRAGMA table_info(nodes);").fetchall()}
            if "nodes" in tables
            else set()
        )
        if node_cols and "seq_id" not in node_cols:
            conn.executescript(
                """
                DROP TABLE IF EXISTS nodes_fts;
                DROP TABLE IF EXISTS edges;
                DROP TABLE IF EXISTS nodes;
                DROP TABLE IF EXISTS communities;
                DROP TABLE IF EXISTS file_hashes;
                DROP TABLE IF EXISTS meta;
                """
            )
        conn.executescript(TABLES_SCHEMA_SQL)
        if create_indexes:
            conn.executescript(INDEXES_SQL)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")

    def replace_all(
        self,
        *,
        root_path: str,
        nodes: list[ExtractedNode],
        edges: list[ExtractedEdge],
        file_hashes: list[FileHashRecord] | None = None,
        communities: list[CommunityInfo] | None = None,
        built_at_commit: str | None = None,
        languages: list[str] | None = None,
    ) -> dict[str, int]:
        """Bulk-replace graph contents in a single transaction with deferred index creation."""
        conn = self._connect()
        try:
            self._ensure_schema(conn, create_indexes=False)
            conn.execute("BEGIN IMMEDIATE;")
            for stmt in DROP_INDEXES_SQL.strip().split(";"):
                s = stmt.strip()
                if s:
                    conn.execute(s)
            conn.execute("DELETE FROM edges;")
            conn.execute("DELETE FROM nodes;")
            conn.execute("DELETE FROM communities;")
            conn.execute("DELETE FROM file_hashes;")

            if nodes:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO nodes(
                        id, kind, name, qualified_name, file_path, language,
                        start_line, end_line, parent_id, signature, external,
                        snippet, community_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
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
                            1 if n.external else 0,
                            n.snippet,
                            n.community_id,
                        )
                        for n in nodes
                    ],
                )

            if edges:
                conn.executemany(
                    """
                    INSERT INTO edges(
                        source_id, target_id, kind, resolved, confidence, confidence_score, context
                    ) VALUES (?, ?, ?, ?, ?, ?, ?);
                    """,
                    [
                        (
                            e.source_id,
                            e.target_id,
                            e.kind,
                            1 if e.resolved else 0,
                            e.confidence,
                            e.confidence_score,
                            e.context,
                        )
                        for e in edges
                    ],
                )

            if file_hashes:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO file_hashes(
                        file_path, content_hash, mtime_ns, size_bytes, language
                    ) VALUES (?, ?, ?, ?, ?);
                    """,
                    [
                        (
                            h.file_path,
                            h.content_hash,
                            h.mtime_ns,
                            h.size_bytes,
                            h.language,
                        )
                        for h in file_hashes
                    ],
                )

            if communities:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO communities(
                        id, label, node_count, cohesion, hub_node_id, top_files
                    ) VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    [
                        (
                            c.id,
                            c.label,
                            c.node_count,
                            c.cohesion,
                            c.hub_node_id,
                            json.dumps(c.top_files),
                        )
                        for c in communities
                    ],
                )

            # Deferred index creation + FTS rebuild inside same transaction
            for stmt in INDEXES_SQL.strip().split(";"):
                s = stmt.strip()
                if s:
                    conn.execute(s)
            conn.execute("INSERT INTO nodes_fts(nodes_fts) VALUES('rebuild');")

            meta_rows = [
                ("schema_version", str(SCHEMA_VERSION)),
                ("generated_at", utc_now_iso()),
                ("root_path", root_path),
                ("node_count", str(len(nodes))),
                ("edge_count", str(len(edges))),
                ("community_count", str(len(communities or []))),
                ("file_count", str(len(file_hashes or []))),
                ("built_at_commit", built_at_commit or ""),
                ("languages", json.dumps(sorted(languages or []))),
            ]
            conn.executemany("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?);", meta_rows)
            conn.execute("COMMIT;")
            return {
                "nodes": len(nodes),
                "edges": len(edges),
                "communities": len(communities or []),
                "files": len(file_hashes or []),
            }
        except Exception:
            try:
                conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    def load_file_hashes(self) -> dict[str, FileHashRecord]:
        """Return persisted `file_hashes` keyed by relative POSIX file path."""
        if not self.db_path.is_file():
            return {}
        conn = self._connect(read_only=True)
        try:
            tables = {
                str(r[0])
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='file_hashes';"
                ).fetchall()
            }
            if "file_hashes" not in tables:
                return {}
            rows = conn.execute(
                "SELECT file_path, content_hash, mtime_ns, size_bytes, language FROM file_hashes;"
            ).fetchall()
            return {
                str(r["file_path"]): FileHashRecord(
                    file_path=str(r["file_path"]),
                    content_hash=str(r["content_hash"]),
                    mtime_ns=int(r["mtime_ns"]),
                    size_bytes=int(r["size_bytes"]),
                    language=str(r["language"]),
                )
                for r in rows
            }
        finally:
            conn.close()

    def load_meta(self) -> dict[str, str]:
        """Return `meta` key/value pairs."""
        if not self.db_path.is_file():
            return {}
        conn = self._connect(read_only=True)
        try:
            rows = conn.execute("SELECT key, value FROM meta;").fetchall()
            return {str(r["key"]): str(r["value"]) for r in rows}
        except sqlite3.Error:
            return {}
        finally:
            conn.close()

    def load_all_nodes_edges(
        self,
        *,
        exclude_files: set[str] | None = None,
        exclude_edge_kinds: set[str] | None = None,
    ) -> tuple[list[ExtractedNode], list[ExtractedEdge]]:
        """Load persisted nodes/edges, optionally excluding stale files for incremental relink."""
        if not self.db_path.is_file():
            return [], []
        excluded = exclude_files or set()
        drop_kinds = exclude_edge_kinds or set()
        conn = self._connect(read_only=True)
        try:
            node_rows = conn.execute(
                """
                SELECT id, kind, name, qualified_name, file_path, language,
                       start_line, end_line, parent_id, signature, external,
                       snippet, community_id
                FROM nodes;
                """
            ).fetchall()
            kept_nodes: list[ExtractedNode] = []
            dropped_ids: set[str] = set()
            for r in node_rows:
                fp = str(r["file_path"] or "")
                nid = str(r["id"])
                if fp and fp in excluded:
                    dropped_ids.add(nid)
                    continue
                kept_nodes.append(
                    ExtractedNode(
                        id=nid,
                        kind=str(r["kind"]),
                        name=str(r["name"]),
                        qualified_name=str(r["qualified_name"] or ""),
                        file_path=fp,
                        language=str(r["language"] or ""),
                        start_line=int(r["start_line"] or 1),
                        end_line=int(r["end_line"] or 1),
                        parent_id=str(r["parent_id"]) if r["parent_id"] else None,
                        signature=str(r["signature"] or ""),
                        snippet=str(r["snippet"] or ""),
                        external=bool(r["external"]),
                        community_id=(
                            int(r["community_id"]) if r["community_id"] is not None else None
                        ),
                    )
                )

            edge_rows = conn.execute(
                """
                SELECT source_id, target_id, kind, resolved, confidence, confidence_score, context
                FROM edges;
                """
            ).fetchall()
            kept_edges: list[ExtractedEdge] = []
            for r in edge_rows:
                kind = str(r["kind"])
                src = str(r["source_id"])
                tgt = str(r["target_id"])
                if kind in drop_kinds or src in dropped_ids or tgt in dropped_ids:
                    continue
                kept_edges.append(
                    ExtractedEdge(
                        source_id=src,
                        target_id=tgt,
                        kind=kind,
                        context=str(r["context"] or kind),
                        confidence=str(r["confidence"] or "EXTRACTED"),
                        confidence_score=float(r["confidence_score"] or 1.0),
                        resolved=bool(r["resolved"]),
                    )
                )
            return kept_nodes, kept_edges
        finally:
            conn.close()

    def stats(self) -> dict[str, Any]:
        """Return compact summary statistics for the graph DB."""
        if not self.db_path.is_file():
            return {"nodes": 0, "edges": 0, "communities": 0, "files": 0, "db_exists": False}
        conn = self._connect(read_only=True)
        try:
            n = int(conn.execute("SELECT COUNT(*) FROM nodes;").fetchone()[0])
            e = int(conn.execute("SELECT COUNT(*) FROM edges;").fetchone()[0])
            c = int(conn.execute("SELECT COUNT(*) FROM communities;").fetchone()[0])
            meta = {
                str(r["key"]): str(r["value"])
                for r in conn.execute("SELECT key, value FROM meta;").fetchall()
            }
            files = int(meta.get("file_count", "0") or 0)
            if files == 0:
                files = int(
                    conn.execute("SELECT COUNT(*) FROM nodes WHERE kind = 'file';").fetchone()[0]
                )
            langs: list[str] = []
            if meta.get("languages"):
                try:
                    langs = list(json.loads(meta["languages"]))
                except (json.JSONDecodeError, TypeError):
                    langs = []
            return {
                "nodes": n,
                "edges": e,
                "communities": c,
                "files": files,
                "schema_version": int(meta.get("schema_version", "2") or 2),
                "built_at_commit": meta.get("built_at_commit", ""),
                "generated_at": meta.get("generated_at", ""),
                "languages": langs,
                "db_exists": True,
                "db_path": str(self.db_path),
            }
        finally:
            conn.close()

    def schema_summary(self) -> dict[str, Any]:
        """Return counts of node kinds, edge kinds, and confidence breakdown."""
        if not self.db_path.is_file():
            return {"node_kinds": {}, "edge_kinds": {}, "db_exists": False}
        conn = self._connect(read_only=True)
        try:
            nk = {
                str(r["kind"]): int(r["cnt"])
                for r in conn.execute(
                    "SELECT kind, COUNT(*) AS cnt FROM nodes GROUP BY kind ORDER BY cnt DESC;"
                ).fetchall()
            }
            ek = {
                str(r["kind"]): {
                    "count": int(r["cnt"]),
                    "avg_confidence": round(float(r["avg_conf"] or 0.0), 3),
                }
                for r in conn.execute(
                    """
                    SELECT kind, COUNT(*) AS cnt, AVG(confidence_score) AS avg_conf
                    FROM edges GROUP BY kind ORDER BY cnt DESC;
                    """
                ).fetchall()
            }
            return {"db_exists": True, "node_kinds": nk, "edge_kinds": ek}
        finally:
            conn.close()

    def list_communities(self, *, top_n: int = 25) -> list[dict[str, Any]]:
        """Return Louvain communities ordered by size."""
        if not self.db_path.is_file():
            return []
        conn = self._connect(read_only=True)
        try:
            rows = conn.execute(
                """
                SELECT id, label, node_count, cohesion, hub_node_id, top_files
                FROM communities
                ORDER BY node_count DESC, id ASC
                LIMIT ?;
                """,
                (top_n,),
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                try:
                    tfiles = list(json.loads(r["top_files"] or "[]"))
                except (json.JSONDecodeError, TypeError):
                    tfiles = []
                out.append(
                    {
                        "id": int(r["id"]),
                        "label": str(r["label"]),
                        "node_count": int(r["node_count"]),
                        "cohesion": float(r["cohesion"]),
                        "hub_node_id": r["hub_node_id"],
                        "top_files": tfiles,
                    }
                )
            return out
        finally:
            conn.close()

    def search_fts(
        self,
        query: str,
        *,
        limit: int = 10,
        node_kinds: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Run BM25 FTS5 search over symbol names, qualified names, signatures, and paths."""
        if not self.db_path.is_file():
            return []
        fts_q = sanitize_fts_query(query)
        if not fts_q:
            return []
        conn = self._connect(read_only=True)
        try:
            if node_kinds:
                placeholders = ",".join("?" for _ in node_kinds)
                rows = conn.execute(
                    f"""
                    SELECT n.id, n.kind, n.name, n.qualified_name, n.file_path,
                           n.start_line, n.end_line, n.signature, n.community_id,
                           bm25(nodes_fts) AS score
                    FROM nodes_fts
                    JOIN nodes n ON n.seq_id = nodes_fts.rowid
                    WHERE nodes_fts MATCH ? AND n.kind IN ({placeholders})
                    ORDER BY score ASC
                    LIMIT ?;
                    """,
                    (fts_q, *node_kinds, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT n.id, n.kind, n.name, n.qualified_name, n.file_path,
                           n.start_line, n.end_line, n.signature, n.community_id,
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
        """Return highest-degree nodes (hubs)."""
        if not self.db_path.is_file():
            return []
        conn = self._connect(read_only=True)
        try:
            rows = conn.execute(
                """
                SELECT n.id, n.kind, n.name, n.file_path, n.community_id,
                       COUNT(e.id) AS degree
                FROM nodes n
                LEFT JOIN edges e ON e.source_id = n.id OR e.target_id = n.id
                WHERE n.kind NOT IN ('project', 'folder', 'package')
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
        """Find a symbol node by exact name, qualified name, or ID."""
        if not self.db_path.is_file():
            return None
        conn = self._connect(read_only=True)
        try:
            if rel_path:
                row = conn.execute(
                    """
                    SELECT * FROM nodes
                    WHERE (name = ? OR qualified_name = ? OR id = ?) AND file_path = ?
                    LIMIT 1;
                    """,
                    (symbol, symbol, symbol, rel_path),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT * FROM nodes
                    WHERE id = ? OR qualified_name = ? OR name = ?
                    ORDER BY CASE WHEN id = ? THEN 0 WHEN qualified_name = ? THEN 1 ELSE 2 END
                    LIMIT 1;
                    """,
                    (symbol, symbol, symbol, symbol, symbol),
                ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def get_nodes_by_ids(self, node_ids: list[str]) -> dict[str, dict[str, Any]]:
        """Batch-fetch node rows by ID."""
        if not node_ids or not self.db_path.is_file():
            return {}
        conn = self._connect(read_only=True)
        try:
            out: dict[str, dict[str, Any]] = {}
            for i in range(0, len(node_ids), 400):
                chunk = node_ids[i : i + 400]
                ph = ",".join("?" for _ in chunk)
                rows = conn.execute(
                    f"""
                    SELECT id, kind, name, qualified_name, file_path, language,
                           start_line, end_line, parent_id, signature, community_id
                    FROM nodes WHERE id IN ({ph});
                    """,
                    tuple(chunk),
                ).fetchall()
                for r in rows:
                    out[str(r["id"])] = dict(r)
            return out
        finally:
            conn.close()

    def get_nodes_in_files(self, rel_paths: list[str]) -> list[dict[str, Any]]:
        """Return all nodes belonging to the specified relative file paths."""
        if not rel_paths or not self.db_path.is_file():
            return []
        conn = self._connect(read_only=True)
        try:
            out: list[dict[str, Any]] = []
            for i in range(0, len(rel_paths), 400):
                chunk = rel_paths[i : i + 400]
                ph = ",".join("?" for _ in chunk)
                rows = conn.execute(
                    f"""
                    SELECT id, kind, name, qualified_name, file_path,
                           start_line, end_line, signature, community_id
                    FROM nodes WHERE file_path IN ({ph})
                    ORDER BY file_path ASC, start_line ASC;
                    """,
                    tuple(chunk),
                ).fetchall()
                out.extend(dict(r) for r in rows)
            return out
        finally:
            conn.close()

    def get_neighbors(
        self,
        node_ids: list[str],
        *,
        edge_kinds: list[str] | None = None,
        min_confidence: float = 0.0,
        direction: str = "both",
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Fetch incident edges for a frontier set of node IDs."""
        if not node_ids or not self.db_path.is_file():
            return []
        conn = self._connect(read_only=True)
        try:
            ph_nodes = ",".join("?" for _ in node_ids)
            kind_clause = ""
            kind_params: tuple[str, ...] = ()
            if edge_kinds:
                ph_kinds = ",".join("?" for _ in edge_kinds)
                kind_clause = f" AND kind IN ({ph_kinds})"
                kind_params = tuple(edge_kinds)

            if direction == "out":
                where = f"source_id IN ({ph_nodes})"
                base_params: tuple[Any, ...] = tuple(node_ids)
            elif direction == "in":
                where = f"target_id IN ({ph_nodes})"
                base_params = tuple(node_ids)
            else:
                where = f"(source_id IN ({ph_nodes}) OR target_id IN ({ph_nodes}))"
                base_params = (*node_ids, *node_ids)

            rows = conn.execute(
                f"""
                SELECT source_id, target_id, kind, confidence, confidence_score, context
                FROM edges
                WHERE {where} AND confidence_score >= ? {kind_clause}
                ORDER BY confidence_score DESC
                LIMIT ?;
                """,
                (*base_params, min_confidence, *kind_params, limit),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
