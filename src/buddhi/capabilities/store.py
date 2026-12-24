"""Global SQLite3 capability graph store (STRICT, WAL, FTS5, DAG-checked)."""

from __future__ import annotations

import json
import random
import sqlite3
import struct
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from buddhi.core.config import MAX_EDGES_PER_CAPABILITY
from buddhi.core.hashing import sha256_bytes, sha256_text, utc_now_iso
from buddhi.core.models import (
    DAG_CHECK_RELATIONS,
    EDGE_RELATIONS,
    CapabilityEdge,
    CapabilityNode,
    CapabilityResource,
    ExecutionState,
    StatePreconditions,
)
from buddhi.core.paths import make_capability_id
from buddhi.core.security import (
    ValidationError,
    sanitize_fts_query,
    validate_capability_name,
    validate_capability_payload,
    validate_capability_type,
    validate_mime_type,
    validate_resource_path,
    validate_scope,
)
from buddhi.core.tokens import estimate_tokens

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS capabilities (
    seq_id             INTEGER PRIMARY KEY,
    id                 TEXT NOT NULL UNIQUE,
    name               TEXT NOT NULL,
    type               TEXT NOT NULL
                       CHECK (type IN ('skill', 'rule', 'workflow', 'agent', 'tool', 'template')),
    scope              TEXT NOT NULL DEFAULT 'global'
                       CHECK (scope = 'global' OR scope LIKE 'repo:%'),
    title              TEXT NOT NULL,
    summary            TEXT NOT NULL,
    tags_text          TEXT NOT NULL DEFAULT '',
    body               TEXT NOT NULL,
    metadata_json      TEXT NOT NULL DEFAULT '{}',
    preconditions_json TEXT NOT NULL DEFAULT '{}',
    content_hash       TEXT NOT NULL,
    estimated_tokens   INTEGER NOT NULL DEFAULT 0 CHECK (estimated_tokens >= 0),
    priority           INTEGER NOT NULL DEFAULT 50 CHECK (priority BETWEEN 0 AND 100),
    origin             TEXT NOT NULL DEFAULT 'builtin'
                       CHECK (origin IN ('builtin', 'migrated', 'user', 'agent-staged')),
    version            TEXT NOT NULL DEFAULT '1.0.0',
    enabled            INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    UNIQUE (scope, type, name)
) STRICT;

CREATE TABLE IF NOT EXISTS capability_edges (
    id             INTEGER PRIMARY KEY,
    source_id      TEXT NOT NULL REFERENCES capabilities(id) ON DELETE CASCADE,
    target_id      TEXT NOT NULL REFERENCES capabilities(id) ON DELETE CASCADE,
    relation       TEXT NOT NULL
                   CHECK (relation IN (
                       'requires_skill', 'requires_agent', 'optional_skill',
                       'applies_rule', 'belongs_to_workflow', 'invokes_tool',
                       'transitions_to', 'supersedes'
                   )),
    weight         REAL NOT NULL DEFAULT 1.0 CHECK (weight >= 0.0),
    condition_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE (source_id, target_id, relation),
    CHECK (source_id != target_id)
) STRICT;

CREATE TABLE IF NOT EXISTS capability_resources (
    id            INTEGER PRIMARY KEY,
    capability_id TEXT NOT NULL REFERENCES capabilities(id) ON DELETE CASCADE,
    rel_path      TEXT NOT NULL,
    mime_type     TEXT NOT NULL DEFAULT 'text/markdown',
    byte_size     INTEGER NOT NULL CHECK (byte_size >= 0),
    content_hash  TEXT NOT NULL,
    body          BLOB NOT NULL,
    updated_at    TEXT NOT NULL,
    UNIQUE (capability_id, rel_path)
) STRICT;

CREATE TABLE IF NOT EXISTS capability_embeddings (
    capability_id TEXT NOT NULL REFERENCES capabilities(id) ON DELETE CASCADE,
    model         TEXT NOT NULL,
    content_hash  TEXT NOT NULL,
    dims          INTEGER NOT NULL CHECK (dims > 0),
    norm          REAL NOT NULL CHECK (norm >= 0.0),
    vector        BLOB NOT NULL,
    created_at    TEXT NOT NULL,
    PRIMARY KEY (capability_id, model)
) STRICT;

CREATE TABLE IF NOT EXISTS execution_states (
    session_id           TEXT PRIMARY KEY,
    repo_id              TEXT,
    phase                TEXT,
    active_files_json    TEXT NOT NULL DEFAULT '[]',
    loaded_ids_json      TEXT NOT NULL DEFAULT '[]',
    recent_outcomes_json TEXT NOT NULL DEFAULT '[]',
    updated_at           TEXT NOT NULL
) STRICT;

CREATE VIRTUAL TABLE IF NOT EXISTS capabilities_fts USING fts5(
    name,
    title,
    summary,
    tags_text,
    body,
    content='capabilities',
    content_rowid='seq_id',
    tokenize='porter unicode61'
);

CREATE INDEX IF NOT EXISTS idx_cap_scope_type_enabled ON capabilities(scope, type, enabled);
CREATE INDEX IF NOT EXISTS idx_cap_name_scope         ON capabilities(name, scope);
CREATE INDEX IF NOT EXISTS idx_cap_origin             ON capabilities(origin);
CREATE INDEX IF NOT EXISTS idx_edges_source_rel       ON capability_edges(source_id, relation);
CREATE INDEX IF NOT EXISTS idx_edges_target_rel       ON capability_edges(target_id, relation);
CREATE INDEX IF NOT EXISTS idx_res_cap_id             ON capability_resources(capability_id);
CREATE INDEX IF NOT EXISTS idx_emb_hash_model         ON capability_embeddings(content_hash, model);
CREATE INDEX IF NOT EXISTS idx_exec_updated           ON execution_states(updated_at);
"""

_RETRY_DELAYS = (0.025, 0.075, 0.20, 0.50)


def _row_to_node(row: sqlite3.Row, *, include_body: bool = True) -> CapabilityNode:
    tags_raw = str(row["tags_text"] or "")
    tags = [t for t in tags_raw.split() if t]
    metadata = json.loads(row["metadata_json"]) if row["metadata_json"] else {}
    pre_raw = json.loads(row["preconditions_json"]) if row["preconditions_json"] else {}
    body = str(row["body"]) if include_body and "body" in row.keys() else ""
    return CapabilityNode(
        id=str(row["id"]),
        name=str(row["name"]),
        type=row["type"],
        scope=str(row["scope"]),
        title=str(row["title"]),
        summary=str(row["summary"]),
        body=body,
        tags=tags,
        metadata=metadata,
        preconditions=StatePreconditions.from_dict(pre_raw),
        content_hash=str(row["content_hash"]),
        estimated_tokens=int(row["estimated_tokens"]),
        priority=int(row["priority"]),
        origin=row["origin"],
        version=str(row["version"]),
        enabled=bool(row["enabled"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def pack_vector(values: list[float]) -> tuple[bytes, float]:
    """Pack float32 vector to bytes and return `(blob, l2_norm)`."""
    blob = struct.pack(f"<{len(values)}f", *values)
    norm = sum(v * v for v in values) ** 0.5
    return blob, norm


def unpack_vector(blob: bytes, dims: int) -> list[float]:
    """Unpack IEEE-754 float32 BLOB into a Python list."""
    return list(struct.unpack(f"<{dims}f", blob))


class CapabilityStore:
    """Thread/process-safe SQLite3 store for the unified capability graph."""

    def __init__(self, db_path: Path | str, *, read_only: bool = False) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.read_only = read_only
        if not read_only:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self.init_schema()

    def _connect(self) -> sqlite3.Connection:
        if self.read_only:
            uri = f"file:{self.db_path.as_posix()}?mode=ro"
            conn = sqlite3.connect(uri, uri=True, timeout=5.0, isolation_level=None)
        else:
            conn = sqlite3.connect(self.db_path, timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA trusted_schema = OFF;")
        if not self.read_only:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.execute("PRAGMA temp_store = MEMORY;")
            conn.execute("PRAGMA cache_size = -16000;")
            conn.execute("PRAGMA wal_autocheckpoint = 1000;")
        return conn

    @contextmanager
    def _write_tx(self) -> Iterator[sqlite3.Connection]:
        """Acquire BEGIN IMMEDIATE write lock with bounded Windows retry backoff."""
        last_exc: sqlite3.OperationalError | None = None
        for attempt in range(len(_RETRY_DELAYS) + 1):
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                yield conn
                conn.execute("COMMIT;")
                return
            except sqlite3.OperationalError as exc:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
                msg = str(exc).lower()
                if ("locked" in msg or "busy" in msg) and attempt < len(_RETRY_DELAYS):
                    last_exc = exc
                    time.sleep(_RETRY_DELAYS[attempt] + random.uniform(0, 0.015))
                    continue
                raise
            except Exception:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()
        assert last_exc is not None
        raise last_exc

    def init_schema(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(SCHEMA_SQL)
            conn.execute("PRAGMA user_version = 1;")
            conn.execute(
                "INSERT OR IGNORE INTO meta(key, value) VALUES (?, ?);",
                ("schema_version", "1"),
            )
        finally:
            conn.close()

    def _has_cycle_from(self, conn: sqlite3.Connection, source_id: str, target_id: str) -> bool:
        """Return True if adding `source_id -> target_id` creates a cycle in DAG relations."""
        if source_id == target_id:
            return True
        placeholders = ",".join("?" for _ in DAG_CHECK_RELATIONS)
        sql = f"""
            WITH RECURSIVE walk(id, path) AS (
                SELECT ?, ?
                UNION ALL
                SELECT e.target_id, w.path || e.target_id || ','
                FROM walk w
                JOIN capability_edges e ON e.source_id = w.id
                WHERE e.relation IN ({placeholders})
                  AND instr(w.path, ',' || e.target_id || ',') = 0
            )
            SELECT 1 FROM walk WHERE id = ? LIMIT 1;
        """
        params: list[Any] = [
            target_id,
            f",{target_id},",
            *sorted(DAG_CHECK_RELATIONS),
            source_id,
        ]
        return conn.execute(sql, params).fetchone() is not None

    def upsert_capability(
        self,
        *,
        name: str,
        cap_type: str,
        summary: str,
        body: str,
        scope: str = "global",
        title: str | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        preconditions: StatePreconditions | None = None,
        edges: list[CapabilityEdge] | None = None,
        resources: dict[str, tuple[str, bytes]] | None = None,
        priority: int = 50,
        origin: str = "user",
        version: str = "1.0.0",
        enabled: bool = True,
        allow_overwrite_builtin: bool = False,
        skip_if_customized: bool = False,
    ) -> tuple[CapabilityNode, bool]:
        """Insert or update a capability node, its edges, and embedded resources atomically.

        Returns `(node, was_written)`.
        """
        validate_capability_name(name)
        validate_capability_type(cap_type)
        validate_scope(scope)
        if edges and len(edges) > MAX_EDGES_PER_CAPABILITY:
            raise ValidationError(
                "too_many_edges",
                f"Edge count {len(edges)} exceeds limit {MAX_EDGES_PER_CAPABILITY}.",
            )
        raw_res_map: dict[str, bytes] = {}
        if resources:
            for rel_path, (mime_type, content) in resources.items():
                norm_path = validate_resource_path(rel_path)
                validate_mime_type(mime_type)
                raw_res_map[norm_path] = content

        validate_capability_payload(
            body=body,
            resources=raw_res_map if raw_res_map else None,
            check_secrets=(scope == "global" and origin == "agent-staged"),
        )

        node_id = make_capability_id(scope, cap_type, name)
        resolved_title = (title or name.replace("-", " ").replace("_", " ").title()).strip()
        tags_text = " ".join(dict.fromkeys(t.strip().lower() for t in (tags or []) if t.strip()))
        meta_json = json.dumps(metadata or {}, sort_keys=True)
        pre_json = json.dumps((preconditions or StatePreconditions()).to_dict(), sort_keys=True)
        content_hash = sha256_text(f"{cap_type}|{name}|{resolved_title}|{summary}|{tags_text}|{body}")
        est_tokens = estimate_tokens(f"{resolved_title}\n{summary}\n{body}")
        now = utc_now_iso()
        clamped_priority = max(0, min(100, int(priority)))

        with self._write_tx() as conn:
            existing = conn.execute(
                "SELECT origin, content_hash, created_at FROM capabilities WHERE id = ?;",
                (node_id,),
            ).fetchone()
            if existing is not None:
                existing_origin = str(existing["origin"])
                if skip_if_customized and existing_origin != "builtin":
                    row = conn.execute(
                        "SELECT * FROM capabilities WHERE id = ?;", (node_id,)
                    ).fetchone()
                    return _row_to_node(row), False
                if (
                    existing_origin == "builtin"
                    and origin == "agent-staged"
                    and not allow_overwrite_builtin
                ):
                    raise ValidationError(
                        "builtin_protected",
                        f"Agent-staged mutation cannot overwrite builtin node {node_id!r}.",
                    )
                old_row = conn.execute(
                    "SELECT seq_id, name, title, summary, tags_text, body FROM capabilities WHERE id = ?;",
                    (node_id,),
                ).fetchone()
                created_at = str(existing["created_at"])
                conn.execute(
                    """
                    UPDATE capabilities SET
                        title = ?, summary = ?, tags_text = ?, body = ?,
                        metadata_json = ?, preconditions_json = ?,
                        content_hash = ?, estimated_tokens = ?, priority = ?,
                        origin = ?, version = ?, enabled = ?, updated_at = ?
                    WHERE id = ?;
                    """,
                    (
                        resolved_title,
                        summary,
                        tags_text,
                        body,
                        meta_json,
                        pre_json,
                        content_hash,
                        est_tokens,
                        clamped_priority,
                        origin,
                        version,
                        1 if enabled else 0,
                        now,
                        node_id,
                    ),
                )
                if old_row is not None:
                    conn.execute(
                        "INSERT INTO capabilities_fts(capabilities_fts, rowid, name, title, summary, tags_text, body) "
                        "VALUES ('delete', ?, ?, ?, ?, ?, ?);",
                        (
                            old_row["seq_id"],
                            old_row["name"],
                            old_row["title"],
                            old_row["summary"],
                            old_row["tags_text"],
                            old_row["body"],
                        ),
                    )
                    conn.execute(
                        "INSERT INTO capabilities_fts(rowid, name, title, summary, tags_text, body) "
                        "VALUES (?, ?, ?, ?, ?, ?);",
                        (
                            old_row["seq_id"],
                            name,
                            resolved_title,
                            summary,
                            tags_text,
                            body,
                        ),
                    )
            else:
                created_at = now
                cur = conn.execute(
                    """
                    INSERT INTO capabilities(
                        id, name, type, scope, title, summary, tags_text, body,
                        metadata_json, preconditions_json, content_hash,
                        estimated_tokens, priority, origin, version, enabled,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        node_id,
                        name,
                        cap_type,
                        scope,
                        resolved_title,
                        summary,
                        tags_text,
                        body,
                        meta_json,
                        pre_json,
                        content_hash,
                        est_tokens,
                        clamped_priority,
                        origin,
                        version,
                        1 if enabled else 0,
                        created_at,
                        now,
                    ),
                )
                conn.execute(
                    "INSERT INTO capabilities_fts(rowid, name, title, summary, tags_text, body) "
                    "VALUES (?, ?, ?, ?, ?, ?);",
                    (cur.lastrowid, name, resolved_title, summary, tags_text, body),
                )

            if edges is not None:
                conn.execute("DELETE FROM capability_edges WHERE source_id = ?;", (node_id,))
                for edge in edges:
                    if edge.relation not in EDGE_RELATIONS:
                        raise ValidationError("invalid_relation", f"Unknown relation {edge.relation!r}.")
                    target_exists = conn.execute(
                        "SELECT 1 FROM capabilities WHERE id = ?;", (edge.target_id,)
                    ).fetchone()
                    if target_exists is None:
                        continue
                    if edge.relation in DAG_CHECK_RELATIONS and self._has_cycle_from(
                        conn, node_id, edge.target_id
                    ):
                        raise ValidationError(
                            "cycle_detected",
                            f"Mandatory edge {node_id} -[{edge.relation}]-> {edge.target_id} "
                            "creates a cycle.",
                        )
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO capability_edges(
                            source_id, target_id, relation, weight, condition_json
                        ) VALUES (?, ?, ?, ?, ?);
                        """,
                        (
                            node_id,
                            edge.target_id,
                            edge.relation,
                            max(0.0, float(edge.weight)),
                            json.dumps(edge.condition or {}, sort_keys=True),
                        ),
                    )

            if resources is not None:
                conn.execute(
                    "DELETE FROM capability_resources WHERE capability_id = ?;", (node_id,)
                )
                for rel_path, (mime_type, content) in resources.items():
                    norm_path = validate_resource_path(rel_path)
                    conn.execute(
                        """
                        INSERT INTO capability_resources(
                            capability_id, rel_path, mime_type, byte_size,
                            content_hash, body, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            node_id,
                            norm_path,
                            mime_type,
                            len(content),
                            sha256_bytes(content),
                            content,
                            now,
                        ),
                    )

            row = conn.execute("SELECT * FROM capabilities WHERE id = ?;", (node_id,)).fetchone()
            return _row_to_node(row), True

    def add_edge_if_target_exists(self, edge: CapabilityEdge) -> bool:
        """Insert a single edge after cycle verification; returns False if endpoint missing."""
        if edge.relation not in EDGE_RELATIONS:
            raise ValidationError("invalid_relation", f"Unknown relation {edge.relation!r}.")
        if edge.source_id == edge.target_id:
            raise ValidationError("cycle_detected", f"Self-loop on {edge.source_id!r}.")
        with self._write_tx() as conn:
            found = conn.execute(
                "SELECT COUNT(*) AS cnt FROM capabilities WHERE id IN (?, ?);",
                (edge.source_id, edge.target_id),
            ).fetchone()
            if found is None or int(found["cnt"]) < 2:
                return False
            if edge.relation in DAG_CHECK_RELATIONS and self._has_cycle_from(
                conn, edge.source_id, edge.target_id
            ):
                raise ValidationError(
                    "cycle_detected",
                    f"Edge {edge.source_id} -[{edge.relation}]-> {edge.target_id} creates a cycle.",
                )
            conn.execute(
                """
                INSERT OR REPLACE INTO capability_edges(
                    source_id, target_id, relation, weight, condition_json
                ) VALUES (?, ?, ?, ?, ?);
                """,
                (
                    edge.source_id,
                    edge.target_id,
                    edge.relation,
                    max(0.0, float(edge.weight)),
                    json.dumps(edge.condition or {}, sort_keys=True),
                ),
            )
            return True

    def delete_capability(self, cap_id: str, *, force: bool = False) -> bool:
        """Delete a capability. Blocks if referenced by mandatory incoming edges unless force."""
        with self._write_tx() as conn:
            if not force:
                placeholders = ",".join("?" for _ in DAG_CHECK_RELATIONS)
                dep = conn.execute(
                    f"SELECT source_id, relation FROM capability_edges "
                    f"WHERE target_id = ? AND relation IN ({placeholders}) LIMIT 1;",
                    [cap_id, *sorted(DAG_CHECK_RELATIONS)],
                ).fetchone()
                if dep is not None:
                    raise ValidationError(
                        "has_dependents",
                        f"Cannot delete {cap_id!r}: required by {dep['source_id']} "
                        f"via {dep['relation']}. Use force=True.",
                    )
            old_row = conn.execute(
                "SELECT seq_id, name, title, summary, tags_text, body FROM capabilities WHERE id = ?;",
                (cap_id,),
            ).fetchone()
            cur = conn.execute("DELETE FROM capabilities WHERE id = ?;", (cap_id,))
            if cur.rowcount > 0 and old_row is not None:
                conn.execute(
                    "INSERT INTO capabilities_fts(capabilities_fts, rowid, name, title, summary, tags_text, body) "
                    "VALUES ('delete', ?, ?, ?, ?, ?, ?);",
                    (
                        old_row["seq_id"],
                        old_row["name"],
                        old_row["title"],
                        old_row["summary"],
                        old_row["tags_text"],
                        old_row["body"],
                    ),
                )
            return cur.rowcount > 0

    def get_by_id(self, cap_id: str) -> CapabilityNode | None:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM capabilities WHERE id = ?;", (cap_id,)).fetchone()
            return _row_to_node(row) if row else None
        finally:
            conn.close()

    def resolve_by_type_name(
        self, cap_type: str, name: str, *, repo_scope: str | None = None
    ) -> CapabilityNode | None:
        """Resolve `(type, name)` preferring `repo_scope` over `global`."""
        conn = self._connect()
        try:
            if repo_scope and repo_scope != "global":
                row = conn.execute(
                    """
                    SELECT * FROM capabilities
                    WHERE type = ? AND name = ? AND enabled = 1
                      AND scope IN (?, 'global')
                    ORDER BY CASE WHEN scope = ? THEN 0 ELSE 1 END
                    LIMIT 1;
                    """,
                    (cap_type, name, repo_scope, repo_scope),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT * FROM capabilities
                    WHERE type = ? AND name = ? AND scope = 'global' AND enabled = 1
                    LIMIT 1;
                    """,
                    (cap_type, name),
                ).fetchone()
            return _row_to_node(row) if row else None
        finally:
            conn.close()

    def list_effective(
        self,
        *,
        repo_scope: str | None = None,
        types: list[str] | None = None,
        include_body: bool = False,
    ) -> list[CapabilityNode]:
        """List enabled capabilities visible to `repo_scope`, with repo overriding global."""
        cols = (
            "seq_id, id, name, type, scope, title, summary, tags_text, "
            + ("body, " if include_body else "")
            + "metadata_json, preconditions_json, content_hash, estimated_tokens, "
            "priority, origin, version, enabled, created_at, updated_at"
        )
        scopes = ["global"]
        if repo_scope and repo_scope != "global":
            scopes.append(repo_scope)
        scope_ph = ",".join("?" for _ in scopes)
        order_case = f"CASE WHEN scope = '{repo_scope}' THEN 0 ELSE 1 END" if (
            repo_scope and repo_scope != "global"
        ) else "0"
        sql = f"""
            WITH scoped AS (
                SELECT {cols},
                       ROW_NUMBER() OVER (
                           PARTITION BY type, name
                           ORDER BY {order_case}
                       ) AS rn
                FROM capabilities
                WHERE enabled = 1 AND scope IN ({scope_ph})
            )
            SELECT * FROM scoped WHERE rn = 1
        """
        params: list[Any] = list(scopes)
        if types:
            t_ph = ",".join("?" for _ in types)
            sql += f" AND type IN ({t_ph})"
            params.extend(types)
        sql += " ORDER BY type, name;"

        conn = self._connect()
        try:
            rows = conn.execute(sql, params).fetchall()
            return [_row_to_node(r, include_body=include_body) for r in rows]
        finally:
            conn.close()

    def list_all(
        self,
        *,
        types: list[str] | None = None,
        include_body: bool = False,
    ) -> list[CapabilityNode]:
        """List all capabilities across scopes, including disabled and shadowed rows."""
        cols = (
            "seq_id, id, name, type, scope, title, summary, tags_text, "
            + ("body, " if include_body else "")
            + "metadata_json, preconditions_json, content_hash, estimated_tokens, "
            "priority, origin, version, enabled, created_at, updated_at"
        )
        sql = f"SELECT {cols} FROM capabilities"
        params: list[Any] = []
        if types:
            t_ph = ",".join("?" for _ in types)
            sql += f" WHERE type IN ({t_ph})"
            params.extend(types)
        sql += " ORDER BY scope, type, name;"

        conn = self._connect()
        try:
            rows = conn.execute(sql, params).fetchall()
            return [_row_to_node(r, include_body=include_body) for r in rows]
        finally:
            conn.close()

    def fts_search(
        self, query: str, *, candidate_ids: set[str] | None = None, limit: int = 100
    ) -> list[tuple[str, float]]:
        """Run sanitized FTS5 BM25 query. Returns `[(id, bm25_rank_score)]` best-first."""
        fts_query = sanitize_fts_query(query)
        if not fts_query:
            return []
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT c.id, bm25(capabilities_fts, 8.0, 5.0, 4.0, 3.0, 1.0) AS score
                FROM capabilities_fts
                JOIN capabilities c ON c.seq_id = capabilities_fts.rowid
                WHERE capabilities_fts MATCH ? AND c.enabled = 1
                ORDER BY score ASC
                LIMIT ?;
                """,
                (fts_query, limit),
            ).fetchall()
            out: list[tuple[str, float]] = []
            for r in rows:
                cid = str(r["id"])
                if candidate_ids is not None and cid not in candidate_ids:
                    continue
                out.append((cid, float(r["score"])))
            return out
        finally:
            conn.close()

    def get_outgoing_edges(self, source_ids: Iterable[str]) -> list[CapabilityEdge]:
        ids = list(dict.fromkeys(source_ids))
        if not ids:
            return []
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT source_id, target_id, relation, weight, condition_json
                FROM capability_edges
                WHERE source_id IN (SELECT value FROM json_each(?));
                """,
                (json.dumps(ids),),
            ).fetchall()
            return [
                CapabilityEdge(
                    source_id=str(r["source_id"]),
                    target_id=str(r["target_id"]),
                    relation=r["relation"],
                    weight=float(r["weight"]),
                    condition=json.loads(r["condition_json"]) if r["condition_json"] else {},
                )
                for r in rows
            ]
        finally:
            conn.close()

    def get_incoming_edges(self, target_ids: Iterable[str]) -> list[CapabilityEdge]:
        """Return edges pointing into any of `target_ids`."""
        ids = list(dict.fromkeys(target_ids))
        if not ids:
            return []
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT source_id, target_id, relation, weight, condition_json
                FROM capability_edges
                WHERE target_id IN (SELECT value FROM json_each(?));
                """,
                (json.dumps(ids),),
            ).fetchall()
            return [
                CapabilityEdge(
                    source_id=str(r["source_id"]),
                    target_id=str(r["target_id"]),
                    relation=r["relation"],
                    weight=float(r["weight"]),
                    condition=json.loads(r["condition_json"]) if r["condition_json"] else {},
                )
                for r in rows
            ]
        finally:
            conn.close()

    def get_resource_counts(self, cap_ids: Iterable[str]) -> dict[str, int]:
        ids = list(dict.fromkeys(cap_ids))
        if not ids:
            return {}
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT capability_id, COUNT(*) AS cnt
                FROM capability_resources
                WHERE capability_id IN (SELECT value FROM json_each(?))
                GROUP BY capability_id;
                """,
                (json.dumps(ids),),
            ).fetchall()
            return {str(r["capability_id"]): int(r["cnt"]) for r in rows}
        finally:
            conn.close()

    def list_resources(
        self, cap_id: str, *, include_body: bool = False
    ) -> list[CapabilityResource]:
        cols = "capability_id, rel_path, mime_type, byte_size, content_hash, updated_at"
        if include_body:
            cols += ", body"
        conn = self._connect()
        try:
            rows = conn.execute(
                f"SELECT {cols} FROM capability_resources "
                "WHERE capability_id = ? ORDER BY rel_path;",
                (cap_id,),
            ).fetchall()
            return [
                CapabilityResource(
                    capability_id=str(r["capability_id"]),
                    rel_path=str(r["rel_path"]),
                    mime_type=str(r["mime_type"]),
                    byte_size=int(r["byte_size"]),
                    content_hash=str(r["content_hash"]),
                    body=bytes(r["body"]) if include_body else b"",
                    updated_at=str(r["updated_at"]),
                )
                for r in rows
            ]
        finally:
            conn.close()

    def get_resource(self, cap_id: str, rel_path: str) -> CapabilityResource | None:
        norm = validate_resource_path(rel_path)
        conn = self._connect()
        try:
            r = conn.execute(
                """
                SELECT capability_id, rel_path, mime_type, byte_size,
                       content_hash, body, updated_at
                FROM capability_resources
                WHERE capability_id = ? AND rel_path = ?;
                """,
                (cap_id, norm),
            ).fetchone()
            if r is None:
                return None
            return CapabilityResource(
                capability_id=str(r["capability_id"]),
                rel_path=str(r["rel_path"]),
                mime_type=str(r["mime_type"]),
                byte_size=int(r["byte_size"]),
                content_hash=str(r["content_hash"]),
                body=bytes(r["body"]),
                updated_at=str(r["updated_at"]),
            )
        finally:
            conn.close()

    def put_embedding(
        self, cap_id: str, model: str, content_hash: str, vector: list[float]
    ) -> None:
        blob, norm = pack_vector(vector)
        with self._write_tx() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO capability_embeddings(
                    capability_id, model, content_hash, dims, norm, vector, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (cap_id, model, content_hash, len(vector), norm, blob, utc_now_iso()),
            )

    def get_cached_embeddings(
        self, cap_ids: Iterable[str], model: str
    ) -> dict[str, tuple[str, list[float], float]]:
        """Return `{cap_id: (content_hash, vector, norm)}` for matching model."""
        ids = list(dict.fromkeys(cap_ids))
        if not ids:
            return {}
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT capability_id, content_hash, dims, norm, vector
                FROM capability_embeddings
                WHERE model = ?
                  AND capability_id IN (SELECT value FROM json_each(?));
                """,
                (model, json.dumps(ids)),
            ).fetchall()
            return {
                str(r["capability_id"]): (
                    str(r["content_hash"]),
                    unpack_vector(bytes(r["vector"]), int(r["dims"])),
                    float(r["norm"]),
                )
                for r in rows
            }
        finally:
            conn.close()

    def load_execution_state(self, session_id: str = "default") -> ExecutionState:
        conn = self._connect()
        try:
            r = conn.execute(
                "SELECT * FROM execution_states WHERE session_id = ?;", (session_id,)
            ).fetchone()
            if r is None:
                return ExecutionState(session_id=session_id)
            return ExecutionState(
                session_id=str(r["session_id"]),
                repo_id=r["repo_id"],
                phase=r["phase"],
                active_files=json.loads(r["active_files_json"] or "[]"),
                loaded_ids=json.loads(r["loaded_ids_json"] or "[]"),
                recent_outcomes=json.loads(r["recent_outcomes_json"] or "[]"),
                updated_at=str(r["updated_at"]),
            )
        finally:
            conn.close()

    def save_execution_state(self, state: ExecutionState) -> None:
        now = utc_now_iso()
        state.updated_at = now
        with self._write_tx() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO execution_states(
                    session_id, repo_id, phase, active_files_json,
                    loaded_ids_json, recent_outcomes_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    state.session_id,
                    state.repo_id,
                    state.phase,
                    json.dumps(state.active_files),
                    json.dumps(state.loaded_ids),
                    json.dumps(state.recent_outcomes[-16:]),
                    now,
                ),
            )

    def rebuild_fts(self) -> None:
        with self._write_tx() as conn:
            conn.execute("INSERT INTO capabilities_fts(capabilities_fts) VALUES('rebuild');")

    def validate_integrity(self) -> dict[str, Any]:
        """Audit DB integrity, dangling edges, and counts."""
        conn = self._connect()
        try:
            check = conn.execute("PRAGMA quick_check;").fetchone()
            cap_count = int(conn.execute("SELECT COUNT(*) FROM capabilities;").fetchone()[0])
            edge_count = int(conn.execute("SELECT COUNT(*) FROM capability_edges;").fetchone()[0])
            res_count = int(
                conn.execute("SELECT COUNT(*) FROM capability_resources;").fetchone()[0]
            )
            emb_count = int(
                conn.execute("SELECT COUNT(*) FROM capability_embeddings;").fetchone()[0]
            )
            return {
                "ok": (check is not None and str(check[0]) == "ok"),
                "quick_check": str(check[0]) if check else "unknown",
                "capabilities": cap_count,
                "edges": edge_count,
                "resources": res_count,
                "embeddings": emb_count,
            }
        finally:
            conn.close()
