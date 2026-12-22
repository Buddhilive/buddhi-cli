"""SQLite WAL repository for the Unified Capability Graph and explicit FTS5 sync."""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from buddhi.capabilities.models import (
    VALID_CAPABILITY_KINDS,
    VALID_EDGE_RELATIONS,
    CapabilityEdge,
    CapabilityKind,
    CapabilityNode,
    EdgeOrigin,
    EdgeRelation,
    GatePolicy,
    InvocationTrace,
    SessionState,
)
from buddhi.storage.db import DatabaseManager, utc_now_iso

_FTS_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{2,64}")
_MAX_FTS_TERMS = 24
_IN_CHUNK_SIZE = 500

# Deterministic precedence (higher score wins when resolving canonical_key conflicts)
_PRECEDENCE_ORDER: dict[tuple[str, str], int] = {
    ("workspace", "filesystem"): 60,
    ("workspace", "database"): 50,
    ("workspace", "mcp_introspection"): 40,
    ("global", "database"): 30,
    ("global", "filesystem"): 20,
    ("builtin", "builtin"): 10,
    ("builtin", "filesystem"): 10,
}


def sanitize_fts_query(raw_query: str) -> str:
    """Convert raw user intent into a safe FTS5 OR-query of double-quoted terms."""
    tokens = _FTS_TOKEN_RE.findall(raw_query.lower())
    seen: set[str] = set()
    clean: list[str] = []
    for tok in tokens:
        if tok in seen:
            continue
        seen.add(tok)
        escaped = tok.replace('"', '""')
        clean.append(f'"{escaped}"')
        if len(clean) >= _MAX_FTS_TERMS:
            break
    return " OR ".join(clean)


def precedence_rank(scope: str, source: str) -> int:
    return _PRECEDENCE_ORDER.get((scope, source), 0)


@dataclass
class FtsCandidate:
    node_id: str
    kind: str
    bm25_score: float


@dataclass
class EmbeddingRecord:
    node_id: str
    provider: str
    dims: int
    encoding: str
    vector_blob: bytes
    norm: float
    version_hash: str


@dataclass
class UpsertItem:
    node: CapabilityNode
    searchable_terms: str
    explicit_edges: list[CapabilityEdge] | None = None
    embedding: EmbeddingRecord | None = None


def _row_to_node(row: sqlite3.Row) -> CapabilityNode:
    return CapabilityNode(
        id=str(row["id"]),
        kind=row["kind"],
        name=str(row["name"]),
        canonical_key=str(row["canonical_key"]),
        scope=row["scope"],
        workspace_root=str(row["workspace_root"]),
        source=row["source"],
        source_uri=row["source_uri"],
        summary_tier1=str(row["summary_tier1"]),
        payload_tier2=str(row["payload_tier2"]),
        input_schema=json.loads(row["schema_json"]) if row["schema_json"] else {},
        gate_policy=GatePolicy.model_validate_json(row["gate_policy_json"] or "{}"),
        metadata=json.loads(row["metadata_json"]) if row["metadata_json"] else {},
        token_cost_tier1=int(row["token_cost_tier1"]),
        token_cost_tier2=int(row["token_cost_tier2"]),
        version=int(row["version"]),
        version_hash=str(row["version_hash"]),
        enabled=bool(row["enabled"]),
        status=row["status"],
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _row_to_edge(row: sqlite3.Row) -> CapabilityEdge:
    return CapabilityEdge(
        source_id=str(row["source_id"]),
        target_id=str(row["target_id"]),
        relation=row["relation"],
        weight=float(row["weight"]),
        origin=row["origin"],
        metadata=json.loads(row["metadata_json"]) if row["metadata_json"] else {},
        updated_at=str(row["updated_at"]),
    )


def _row_to_session(row: sqlite3.Row) -> SessionState:
    return SessionState(
        session_id=str(row["session_id"]),
        workspace=str(row["workspace"]),
        phase=str(row["phase"]),
        active_files=json.loads(row["active_files_json"] or "[]"),
        completed_capabilities=json.loads(row["completed_capabilities_json"] or "[]"),
        hydrated_ids=json.loads(row["hydrated_ids_json"] or "[]"),
        promoted_ids=json.loads(row["promoted_ids_json"] or "[]"),
        token_budget=int(row["token_budget"]),
        last_capability_id=row["last_capability_id"],
        updated_at=str(row["updated_at"]),
    )


class CapabilityRepository:
    """Typed SQLite repository for capability nodes, edges, FTS5, embeddings, and traces."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _upsert_node_in_tx(
        self,
        conn: sqlite3.Connection,
        item: UpsertItem,
        now: str,
    ) -> tuple[CapabilityNode, bool]:
        node = item.node
        existing = conn.execute(
            "SELECT id, version, version_hash, enabled, status, created_at "
            "FROM capability_nodes WHERE id = ?",
            (node.id,),
        ).fetchone()

        schema_str = json.dumps(node.input_schema, sort_keys=True)
        gate_str = node.gate_policy.model_dump_json()
        meta_str = json.dumps(node.metadata, sort_keys=True)

        changed = True
        version = node.version
        created_at = node.created_at or now

        if existing is not None:
            created_at = str(existing["created_at"])
            same_hash = str(existing["version_hash"]) == node.version_hash
            same_enabled = bool(existing["enabled"]) == node.enabled
            same_status = str(existing["status"]) == node.status
            if same_hash and same_enabled and same_status:
                changed = False
                version = int(existing["version"])
            else:
                version = int(existing["version"]) + 1

        if changed:
            conn.execute(
                """
                INSERT INTO capability_nodes (
                    id, kind, name, canonical_key, scope, workspace_root, source, source_uri,
                    summary_tier1, payload_tier2, schema_json, gate_policy_json, metadata_json,
                    token_cost_tier1, token_cost_tier2, version, version_hash, enabled, status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    kind = excluded.kind,
                    name = excluded.name,
                    canonical_key = excluded.canonical_key,
                    scope = excluded.scope,
                    workspace_root = excluded.workspace_root,
                    source = excluded.source,
                    source_uri = excluded.source_uri,
                    summary_tier1 = excluded.summary_tier1,
                    payload_tier2 = excluded.payload_tier2,
                    schema_json = excluded.schema_json,
                    gate_policy_json = excluded.gate_policy_json,
                    metadata_json = excluded.metadata_json,
                    token_cost_tier1 = excluded.token_cost_tier1,
                    token_cost_tier2 = excluded.token_cost_tier2,
                    version = excluded.version,
                    version_hash = excluded.version_hash,
                    enabled = excluded.enabled,
                    status = excluded.status,
                    updated_at = excluded.updated_at
                """,
                (
                    node.id,
                    node.kind,
                    node.name,
                    node.canonical_key,
                    node.scope,
                    node.workspace_root,
                    node.source,
                    node.source_uri,
                    node.summary_tier1,
                    node.payload_tier2,
                    schema_str,
                    gate_str,
                    meta_str,
                    node.token_cost_tier1,
                    node.token_cost_tier2,
                    version,
                    node.version_hash,
                    int(node.enabled),
                    node.status,
                    created_at,
                    now,
                ),
            )
            conn.execute("DELETE FROM capability_fts WHERE node_id = ?", (node.id,))
            if node.enabled and node.status == "active":
                conn.execute(
                    "INSERT INTO capability_fts "
                    "(node_id, kind, name, summary_tier1, searchable_terms) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (node.id, node.kind, node.name, node.summary_tier1, item.searchable_terms),
                )

        if item.embedding is not None:
            emb = item.embedding
            conn.execute(
                """
                INSERT INTO capability_embeddings (
                    node_id, provider, dims, encoding, vector_blob, norm, version_hash, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(node_id, provider) DO UPDATE SET
                    dims = excluded.dims,
                    encoding = excluded.encoding,
                    vector_blob = excluded.vector_blob,
                    norm = excluded.norm,
                    version_hash = excluded.version_hash,
                    updated_at = excluded.updated_at
                """,
                (
                    emb.node_id,
                    emb.provider,
                    emb.dims,
                    emb.encoding,
                    emb.vector_blob,
                    emb.norm,
                    emb.version_hash,
                    now,
                ),
            )

        if item.explicit_edges is not None:
            conn.execute(
                "DELETE FROM capability_edges WHERE source_id = ? AND origin = 'explicit'",
                (node.id,),
            )
            for edge in item.explicit_edges:
                if edge.relation not in VALID_EDGE_RELATIONS:
                    continue
                target_exists = conn.execute(
                    "SELECT 1 FROM capability_nodes WHERE id = ?",
                    (edge.target_id,),
                ).fetchone()
                if not target_exists:
                    continue
                conn.execute(
                    """
                    INSERT INTO capability_edges (
                        source_id, target_id, relation, weight, origin, metadata_json, updated_at
                    ) VALUES (?, ?, ?, ?, 'explicit', ?, ?)
                    ON CONFLICT(source_id, target_id, relation, origin) DO UPDATE SET
                        weight = excluded.weight,
                        metadata_json = excluded.metadata_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        edge.source_id,
                        edge.target_id,
                        edge.relation,
                        edge.weight,
                        json.dumps(edge.metadata, sort_keys=True),
                        now,
                    ),
                )

        updated = node.model_copy(
            update={"version": version, "created_at": created_at, "updated_at": now}
        )
        return updated, changed

    def upsert_node(self, item: UpsertItem) -> tuple[CapabilityNode, bool]:
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            return self._upsert_node_in_tx(conn, item, now)

    def upsert_nodes_batch(
        self,
        items: list[UpsertItem],
        *,
        edges: list[CapabilityEdge] | None = None,
    ) -> tuple[int, int, int]:
        """Atomically upsert a batch of nodes and explicit edges.

        Returns (upserted_count, unchanged_count, edges_upserted).
        """
        now = utc_now_iso()
        upserted = 0
        unchanged = 0
        edges_count = 0
        with self.db.write_tx() as conn:
            for item in items:
                _node, changed = self._upsert_node_in_tx(
                    conn,
                    UpsertItem(
                        node=item.node,
                        searchable_terms=item.searchable_terms,
                        explicit_edges=None,
                        embedding=item.embedding,
                    ),
                    now,
                )
                if changed:
                    upserted += 1
                else:
                    unchanged += 1

            # Sync explicit edges after all nodes exist in the batch
            if edges is not None:
                source_ids = {item.node.id for item in items}
                for sid in source_ids:
                    conn.execute(
                        "DELETE FROM capability_edges WHERE source_id = ? AND origin = 'explicit'",
                        (sid,),
                    )
                for edge in edges:
                    if edge.relation not in VALID_EDGE_RELATIONS:
                        continue
                    src_ok = conn.execute(
                        "SELECT 1 FROM capability_nodes WHERE id = ?", (edge.source_id,)
                    ).fetchone()
                    tgt_ok = conn.execute(
                        "SELECT 1 FROM capability_nodes WHERE id = ?", (edge.target_id,)
                    ).fetchone()
                    if not (src_ok and tgt_ok):
                        continue
                    conn.execute(
                        """
                        INSERT INTO capability_edges (
                            source_id, target_id, relation, weight,
                            origin, metadata_json, updated_at
                        ) VALUES (?, ?, ?, ?, 'explicit', ?, ?)
                        ON CONFLICT(source_id, target_id, relation, origin) DO UPDATE SET
                            weight = excluded.weight,
                            metadata_json = excluded.metadata_json,
                            updated_at = excluded.updated_at
                        """,
                        (
                            edge.source_id,
                            edge.target_id,
                            edge.relation,
                            edge.weight,
                            json.dumps(edge.metadata, sort_keys=True),
                            now,
                        ),
                    )
                    edges_count += 1
        return upserted, unchanged, edges_count

    def delete_node(self, node_id: str) -> bool:
        with self.db.write_tx() as conn:
            conn.execute("DELETE FROM capability_fts WHERE node_id = ?", (node_id,))
            cur = conn.execute("DELETE FROM capability_nodes WHERE id = ?", (node_id,))
            return cur.rowcount > 0

    def delete_missing_source_uris(
        self,
        source: str,
        workspace_root: str,
        active_uris: set[str],
        *,
        uri_prefix: str | None = None,
    ) -> int:
        with self.db.write_tx() as conn:
            if uri_prefix:
                escaped = uri_prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                rows = conn.execute(
                    "SELECT id, source_uri FROM capability_nodes "
                    "WHERE source = ? AND workspace_root = ? AND source_uri LIKE ? ESCAPE '\\'",
                    (source, workspace_root, f"{escaped}%"),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, source_uri FROM capability_nodes "
                    "WHERE source = ? AND workspace_root = ? AND source_uri IS NOT NULL",
                    (source, workspace_root),
                ).fetchall()
            removed = 0
            for row in rows:
                uri = str(row["source_uri"])
                if uri not in active_uris:
                    nid = str(row["id"])
                    conn.execute("DELETE FROM capability_fts WHERE node_id = ?", (nid,))
                    conn.execute("DELETE FROM capability_nodes WHERE id = ?", (nid,))
                    removed += 1
            return removed

    def set_node_enabled(self, node_id: str, enabled: bool) -> CapabilityNode | None:
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            row = conn.execute(
                "SELECT * FROM capability_nodes WHERE id = ?", (node_id,)
            ).fetchone()
            if row is None:
                return None
            new_status = "active" if enabled else "disabled"
            conn.execute(
                "UPDATE capability_nodes SET enabled = ?, status = ?, version = version + 1, "
                "updated_at = ? WHERE id = ?",
                (int(enabled), new_status, now, node_id),
            )
            conn.execute("DELETE FROM capability_fts WHERE node_id = ?", (node_id,))
            if enabled:
                policy = json.loads(row["gate_policy_json"] or "{}")
                globs = " ".join(policy.get("path_globs") or [])
                payload_head = str(row["payload_tier2"] or "")[:600]
                searchable = (
                    f"{row['name']} {row['canonical_key']} {row['summary_tier1']} "
                    f"{globs} {payload_head}"
                )
                conn.execute(
                    "INSERT INTO capability_fts "
                    "(node_id, kind, name, summary_tier1, searchable_terms) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (node_id, row["kind"], row["name"], row["summary_tier1"], searchable),
                )
            updated = conn.execute(
                "SELECT * FROM capability_nodes WHERE id = ?", (node_id,)
            ).fetchone()
            return _row_to_node(updated) if updated else None

    def set_node_status(
        self, node_id: str, status: str, diagnostic: str | None = None
    ) -> None:
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            row = conn.execute(
                "SELECT metadata_json, gate_policy_json, payload_tier2, "
                "name, kind, summary_tier1, canonical_key, enabled "
                "FROM capability_nodes WHERE id = ?",
                (node_id,),
            ).fetchone()
            if row is None:
                return
            meta = json.loads(row["metadata_json"] or "{}")
            if diagnostic is not None:
                meta["diagnostic"] = diagnostic
            conn.execute(
                "UPDATE capability_nodes SET status = ?, metadata_json = ?, updated_at = ? "
                "WHERE id = ?",
                (status, json.dumps(meta, sort_keys=True), now, node_id),
            )
            conn.execute("DELETE FROM capability_fts WHERE node_id = ?", (node_id,))
            if status == "active" and bool(row["enabled"]):
                policy = json.loads(row["gate_policy_json"] or "{}")
                globs = " ".join(policy.get("path_globs") or [])
                payload_head = str(row["payload_tier2"] or "")[:600]
                searchable = (
                    f"{row['name']} {row['canonical_key']} {row['summary_tier1']} "
                    f"{globs} {payload_head}"
                )
                conn.execute(
                    "INSERT INTO capability_fts "
                    "(node_id, kind, name, summary_tier1, searchable_terms) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (node_id, row["kind"], row["name"], row["summary_tier1"], searchable),
                )

    def get_node(self, node_id: str) -> CapabilityNode | None:
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM capability_nodes WHERE id = ?", (node_id,)
            ).fetchone()
            return _row_to_node(row) if row else None

    def hydrate_nodes(self, node_ids: list[str]) -> list[CapabilityNode]:
        if not node_ids:
            return []
        found: dict[str, CapabilityNode] = {}
        with self.db.read_conn() as conn:
            for start in range(0, len(node_ids), _IN_CHUNK_SIZE):
                chunk = node_ids[start : start + _IN_CHUNK_SIZE]
                placeholders = ",".join("?" for _ in chunk)
                rows = conn.execute(
                    f"SELECT * FROM capability_nodes WHERE id IN ({placeholders})",
                    chunk,
                ).fetchall()
                for row in rows:
                    node = _row_to_node(row)
                    found[node.id] = node
        return [found[nid] for nid in node_ids if nid in found]

    def list_active_nodes(
        self,
        workspace_root: str = "",
        *,
        kinds: list[CapabilityKind] | None = None,
        include_unavailable: bool = False,
    ) -> list[CapabilityNode]:
        clauses = ["(workspace_root = ? OR scope IN ('builtin', 'global'))"]
        params: list[Any] = [workspace_root]
        if not include_unavailable:
            clauses.append("enabled = 1 AND status = 'active'")
        if kinds:
            safe_kinds = [k for k in kinds if k in VALID_CAPABILITY_KINDS]
            if not safe_kinds:
                return []
            placeholders = ",".join("?" for _ in safe_kinds)
            clauses.append(f"kind IN ({placeholders})")
            params.extend(safe_kinds)
        sql = f"SELECT * FROM capability_nodes WHERE {' AND '.join(clauses)} ORDER BY canonical_key"
        with self.db.read_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [_row_to_node(r) for r in rows]

    def resolve_precedence(
        self,
        workspace_root: str = "",
        *,
        canonical_key: str | None = None,
    ) -> tuple[list[CapabilityNode], list[str]]:
        """Return winning nodes per canonical_key plus conflict descriptions."""
        nodes = self.list_active_nodes(workspace_root, include_unavailable=False)
        if canonical_key is not None:
            nodes = [n for n in nodes if n.canonical_key == canonical_key]
        grouped: dict[str, list[CapabilityNode]] = {}
        for node in nodes:
            grouped.setdefault(node.canonical_key, []).append(node)
        winners: list[CapabilityNode] = []
        conflicts: list[str] = []
        for key, candidates in sorted(grouped.items()):
            candidates.sort(key=lambda n: precedence_rank(n.scope, n.source), reverse=True)
            winners.append(candidates[0])
            if len(candidates) > 1:
                others = ", ".join(f"{c.scope}/{c.source}" for c in candidates[1:])
                winner = candidates[0]
                conflicts.append(
                    f"Precedence '{key}': {winner.scope}/{winner.source} overrides {others}"
                )
        return winners, conflicts

    def search_fts(
        self,
        sanitized_query: str,
        *,
        workspace_root: str = "",
        kinds: list[CapabilityKind] | None = None,
        limit: int = 50,
    ) -> list[FtsCandidate]:
        if not sanitized_query:
            return []
        safe_limit = max(1, min(int(limit), 100))
        clauses = [
            "capability_fts MATCH ?",
            "n.enabled = 1",
            "n.status = 'active'",
            "(n.workspace_root = ? OR n.scope IN ('builtin', 'global'))",
        ]
        params: list[Any] = [sanitized_query, workspace_root]
        if kinds:
            safe_kinds = [k for k in kinds if k in VALID_CAPABILITY_KINDS]
            if not safe_kinds:
                return []
            placeholders = ",".join("?" for _ in safe_kinds)
            clauses.append(f"n.kind IN ({placeholders})")
            params.extend(safe_kinds)
        params.append(safe_limit)
        sql = (
            "SELECT f.node_id, f.kind, bm25(capability_fts, 0.0, 0.0, 3.0, 2.0, 1.0) AS score "
            "FROM capability_fts f "
            "JOIN capability_nodes n ON n.id = f.node_id "
            f"WHERE {' AND '.join(clauses)} "
            "ORDER BY score ASC LIMIT ?"
        )
        try:
            with self.db.read_conn() as conn:
                rows = conn.execute(sql, params).fetchall()
        except sqlite3.OperationalError:
            return []
        return [
            FtsCandidate(
                node_id=str(r["node_id"]),
                kind=str(r["kind"]),
                bm25_score=-float(r["score"]),
            )
            for r in rows
        ]

    def list_embeddings(
        self, provider: str, node_ids: list[str] | None = None
    ) -> list[EmbeddingRecord]:
        with self.db.read_conn() as conn:
            if node_ids is None:
                rows = conn.execute(
                    "SELECT node_id, provider, dims, encoding, vector_blob, norm, version_hash "
                    "FROM capability_embeddings WHERE provider = ?",
                    (provider,),
                ).fetchall()
                return [
                    EmbeddingRecord(
                        node_id=str(r["node_id"]),
                        provider=str(r["provider"]),
                        dims=int(r["dims"]),
                        encoding=str(r["encoding"]),
                        vector_blob=bytes(r["vector_blob"]),
                        norm=float(r["norm"]),
                        version_hash=str(r["version_hash"]),
                    )
                    for r in rows
                ]
            out: list[EmbeddingRecord] = []
            for start in range(0, len(node_ids), _IN_CHUNK_SIZE):
                chunk = node_ids[start : start + _IN_CHUNK_SIZE]
                placeholders = ",".join("?" for _ in chunk)
                rows = conn.execute(
                    "SELECT node_id, provider, dims, encoding, vector_blob, norm, version_hash "
                    "FROM capability_embeddings WHERE provider = ? "
                    f"AND node_id IN ({placeholders})",
                    [provider, *chunk],
                ).fetchall()
                out.extend(
                    EmbeddingRecord(
                        node_id=str(r["node_id"]),
                        provider=str(r["provider"]),
                        dims=int(r["dims"]),
                        encoding=str(r["encoding"]),
                        vector_blob=bytes(r["vector_blob"]),
                        norm=float(r["norm"]),
                        version_hash=str(r["version_hash"]),
                    )
                    for r in rows
                )
            return out

    def get_neighbors(
        self,
        node_ids: list[str],
        *,
        direction: str = "both",
        relations: list[EdgeRelation] | None = None,
        min_weight: float = 0.0,
    ) -> list[CapabilityEdge]:
        if not node_ids:
            return []
        safe_rels = (
            [r for r in relations if r in VALID_EDGE_RELATIONS] if relations is not None else None
        )
        if relations is not None and not safe_rels:
            return []
        edges: dict[tuple[str, str, str, str], CapabilityEdge] = {}
        with self.db.read_conn() as conn:
            for start in range(0, len(node_ids), _IN_CHUNK_SIZE):
                chunk = node_ids[start : start + _IN_CHUNK_SIZE]
                placeholders = ",".join("?" for _ in chunk)
                rel_clause = ""
                rel_params: list[Any] = []
                if safe_rels:
                    rel_placeholders = ",".join("?" for _ in safe_rels)
                    rel_clause = f" AND relation IN ({rel_placeholders})"
                    rel_params = list(safe_rels)

                if direction in ("out", "both"):
                    rows = conn.execute(
                        f"SELECT * FROM capability_edges WHERE source_id IN ({placeholders}) "
                        f"AND weight >= ?{rel_clause} ORDER BY weight DESC",
                        [*chunk, min_weight, *rel_params],
                    ).fetchall()
                    for row in rows:
                        e = _row_to_edge(row)
                        edges[(e.source_id, e.target_id, e.relation, e.origin)] = e

                if direction in ("in", "both"):
                    rows = conn.execute(
                        f"SELECT * FROM capability_edges WHERE target_id IN ({placeholders}) "
                        f"AND weight >= ?{rel_clause} ORDER BY weight DESC",
                        [*chunk, min_weight, *rel_params],
                    ).fetchall()
                    for row in rows:
                        e = _row_to_edge(row)
                        edges[(e.source_id, e.target_id, e.relation, e.origin)] = e
        return list(edges.values())

    def get_session(self, session_id: str) -> SessionState | None:
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM capability_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return _row_to_session(row) if row else None

    def upsert_session(self, state: SessionState) -> SessionState:
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO capability_sessions (
                    session_id, workspace, phase, active_files_json,
                    completed_capabilities_json, hydrated_ids_json, promoted_ids_json,
                    token_budget, last_capability_id, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    workspace = excluded.workspace,
                    phase = excluded.phase,
                    active_files_json = excluded.active_files_json,
                    completed_capabilities_json = excluded.completed_capabilities_json,
                    hydrated_ids_json = excluded.hydrated_ids_json,
                    promoted_ids_json = excluded.promoted_ids_json,
                    token_budget = excluded.token_budget,
                    last_capability_id = excluded.last_capability_id,
                    updated_at = excluded.updated_at
                """,
                (
                    state.session_id,
                    state.workspace,
                    state.phase,
                    json.dumps(state.active_files),
                    json.dumps(state.completed_capabilities),
                    json.dumps(state.hydrated_ids),
                    json.dumps(state.promoted_ids),
                    state.token_budget,
                    state.last_capability_id,
                    now,
                ),
            )
        return state.model_copy(update={"updated_at": now})

    def record_trace_and_update_transition(self, trace: InvocationTrace) -> None:
        """Persist InvocationTrace and reinforce learned DTDR co_occurs_with edges."""
        now = trace.created_at or utc_now_iso()
        tid = trace.trace_id or uuid.uuid4().hex
        with self.db.write_tx() as conn:
            # Ensure session row exists for FK integrity
            conn.execute(
                "INSERT OR IGNORE INTO capability_sessions (session_id, updated_at) VALUES (?, ?)",
                (trace.session_id, now),
            )
            conn.execute(
                """
                INSERT INTO capability_invocation_traces (
                    trace_id, session_id, event_kind, prev_capability_id, capability_id,
                    phase, outcome, latency_ms, error_code, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid,
                    trace.session_id,
                    trace.event_kind,
                    trace.prev_capability_id,
                    trace.capability_id,
                    trace.phase,
                    trace.outcome,
                    trace.latency_ms,
                    trace.error_code,
                    now,
                ),
            )
            if trace.outcome == "success" and trace.event_kind == "invoke":
                conn.execute(
                    "UPDATE capability_sessions SET last_capability_id = ?, updated_at = ? "
                    "WHERE session_id = ?",
                    (trace.capability_id, now, trace.session_id),
                )
                if trace.prev_capability_id and trace.prev_capability_id != trace.capability_id:
                    src_ok = conn.execute(
                        "SELECT 1 FROM capability_nodes WHERE id = ?",
                        (trace.prev_capability_id,),
                    ).fetchone()
                    tgt_ok = conn.execute(
                        "SELECT 1 FROM capability_nodes WHERE id = ?",
                        (trace.capability_id,),
                    ).fetchone()
                    if src_ok and tgt_ok:
                        existing = conn.execute(
                            "SELECT weight FROM capability_edges "
                            "WHERE source_id = ? AND target_id = ? "
                            "AND relation = 'co_occurs_with' AND origin = 'learned'",
                            (trace.prev_capability_id, trace.capability_id),
                        ).fetchone()
                        new_weight = (
                            min(10.0, float(existing["weight"]) + 1.0)
                            if existing is not None
                            else 1.0
                        )
                        conn.execute(
                            """
                            INSERT INTO capability_edges (
                                source_id, target_id, relation, weight,
                                origin, metadata_json, updated_at
                            ) VALUES (?, ?, 'co_occurs_with', ?, 'learned', '{}', ?)
                            ON CONFLICT(source_id, target_id, relation, origin) DO UPDATE SET
                                weight = excluded.weight,
                                updated_at = excluded.updated_at
                            """,
                            (trace.prev_capability_id, trace.capability_id, new_weight, now),
                        )

    def prune_traces(self, max_rows: int = 50_000, max_days: int = 30) -> int:
        cutoff = (datetime.now(UTC) - timedelta(days=max_days)).isoformat()
        with self.db.write_tx() as conn:
            cur = conn.execute(
                "DELETE FROM capability_invocation_traces WHERE created_at < ?",
                (cutoff,),
            )
            deleted = cur.rowcount
            total = int(
                conn.execute("SELECT COUNT(*) FROM capability_invocation_traces").fetchone()[0]
            )
            if total > max_rows:
                overflow = total - max_rows
                cur2 = conn.execute(
                    "DELETE FROM capability_invocation_traces WHERE trace_id IN ("
                    "SELECT trace_id FROM capability_invocation_traces "
                    "ORDER BY created_at ASC LIMIT ?)",
                    (overflow,),
                )
                deleted += cur2.rowcount
            return deleted


def _noop_edge_type_check(_origin: EdgeOrigin, _relation: EdgeRelation) -> None:
    """Type-reference sentinel."""
