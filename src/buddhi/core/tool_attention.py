"""Two-phase lazy tool attention: compact vector routing + versioned LRU schema loader."""

from __future__ import annotations

import json
import threading
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from buddhi.core.embeddings import EmbeddingProvider, serialize_f32
from buddhi.core.errors import EmbeddingDimensionMismatchError

if TYPE_CHECKING:
    from buddhi.core.db import CoreDatabase

ALLOWED_ATTENTION_KINDS = frozenset(
    {
        "file",
        "code_symbol",
        "tool",
        "skill",
        "agent",
        "workflow",
        "rule",
        "memory_note",
    }
)
_MAX_IN_BATCH = 500
_MAX_TOP_K = 100


@dataclass(frozen=True)
class ToolSearchResult:
    """Phase 1 compact search hit (strictly omits ``payload_json``)."""

    id: str
    kind: str
    name: str
    summary: str
    reliability_score: float
    distance: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "name": self.name,
            "summary": self.summary,
            "reliability_score": self.reliability_score,
            "distance": self.distance,
        }


class ToolVectorStore:
    """Phase 1 ``sqlite-vec`` KNN store returning compact node summaries only."""

    def __init__(self, db: CoreDatabase, provider: EmbeddingProvider) -> None:
        if provider.dimension != db.embedding_dim:
            raise EmbeddingDimensionMismatchError(
                f"EmbeddingProvider dimension {provider.dimension} does not match "
                f"CoreDatabase embedding_dim {db.embedding_dim}."
            )
        self.db = db
        self.provider = provider

    def upsert_node_embedding(self, node_id: str, text: str) -> None:
        """Embed ``text`` and atomically replace the vector for ``node_id``."""
        blob = serialize_f32(self.provider.embed(text))
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM node_embeddings WHERE node_id = ?", (node_id,))
            conn.execute(
                "INSERT INTO node_embeddings (node_id, embedding) VALUES (?, ?)",
                (node_id, blob),
            )

    def search(
        self,
        query: str,
        *,
        kind: str | None = None,
        top_k: int = 5,
    ) -> list[ToolSearchResult]:
        """Run Phase 1 KNN search returning compact summaries (never ``payload_json``)."""
        if (
            not isinstance(top_k, int)
            or isinstance(top_k, bool)
            or top_k < 1
            or top_k > _MAX_TOP_K
        ):
            raise ValueError(
                f"top_k must be an integer between 1 and {_MAX_TOP_K}, got {top_k!r}"
            )
        if kind is not None and kind not in ALLOWED_ATTENTION_KINDS:
            allowed = ", ".join(sorted(ALLOWED_ATTENTION_KINDS))
            raise ValueError(f"Invalid kind {kind!r}; expected one of: {allowed}")

        if not query.strip():
            if kind is not None:
                rows = self.db.conn.execute(
                    """
                    SELECT id, kind, name, summary, reliability_score, 0.0 AS distance
                    FROM graph_nodes
                    WHERE kind = ?
                    ORDER BY updated_at DESC, name ASC
                    LIMIT ?
                    """,
                    (kind, top_k),
                ).fetchall()
            else:
                rows = self.db.conn.execute(
                    """
                    SELECT id, kind, name, summary, reliability_score, 0.0 AS distance
                    FROM graph_nodes
                    WHERE kind != 'memory_note'
                    ORDER BY updated_at DESC, name ASC
                    LIMIT ?
                    """,
                    (top_k,),
                ).fetchall()
            return [
                ToolSearchResult(
                    id=str(r["id"]),
                    kind=str(r["kind"]),
                    name=str(r["name"]),
                    summary=str(r["summary"]),
                    reliability_score=float(r["reliability_score"]),
                    distance=0.0,
                )
                for r in rows
            ]

        total_rows = int(
            self.db.conn.execute("SELECT COUNT(*) FROM node_embeddings").fetchone()[0]
        )
        if total_rows == 0:
            return []

        query_blob = serialize_f32(self.provider.embed(query))
        k_fetch = min(total_rows, max(top_k * 4, top_k))

        if kind is not None:
            rows = self.db.conn.execute(
                """
                SELECT gn.id, gn.kind, gn.name, gn.summary, gn.reliability_score, ne.distance
                FROM node_embeddings AS ne
                JOIN graph_nodes AS gn ON gn.id = ne.node_id
                WHERE ne.embedding MATCH ? AND k = ? AND gn.kind = ?
                ORDER BY ne.distance ASC
                LIMIT ?
                """,
                (query_blob, k_fetch, kind, top_k),
            ).fetchall()
        else:
            rows = self.db.conn.execute(
                """
                SELECT gn.id, gn.kind, gn.name, gn.summary, gn.reliability_score, ne.distance
                FROM node_embeddings AS ne
                JOIN graph_nodes AS gn ON gn.id = ne.node_id
                WHERE ne.embedding MATCH ? AND k = ? AND gn.kind != 'memory_note'
                ORDER BY ne.distance ASC
                LIMIT ?
                """,
                (query_blob, k_fetch, top_k),
            ).fetchall()

        return [
            ToolSearchResult(
                id=str(r["id"]),
                kind=str(r["kind"]),
                name=str(r["name"]),
                summary=str(r["summary"]),
                reliability_score=float(r["reliability_score"]),
                distance=float(r["distance"]),
            )
            for r in rows
        ]


class LazySchemaLoader:
    """Phase 2 on-demand ``payload_json`` loader with a bounded ``(node_id, version)`` LRU cache."""

    def __init__(self, db: CoreDatabase, *, maxsize: int = 128) -> None:
        if maxsize < 1:
            raise ValueError("maxsize must be >= 1")
        self.db = db
        self.maxsize = maxsize
        self._cache: OrderedDict[tuple[str, int], dict[str, Any]] = OrderedDict()
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0

    def cache_stats(self) -> dict[str, int]:
        """Return cache hit, miss, and current entry counts."""
        with self._lock:
            return {
                "hits": self._hits,
                "misses": self._misses,
                "size": len(self._cache),
            }

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0

    def _fetch_versions(self, node_ids: Sequence[str]) -> dict[str, int]:
        versions: dict[str, int] = {}
        for start in range(0, len(node_ids), _MAX_IN_BATCH):
            batch = list(node_ids[start : start + _MAX_IN_BATCH])
            placeholders = ",".join("?" * len(batch))
            rows = self.db.conn.execute(
                f"SELECT id, version FROM graph_nodes WHERE id IN ({placeholders})",
                batch,
            ).fetchall()
            for row in rows:
                versions[str(row["id"])] = int(row["version"])
        return versions

    def _fetch_payloads(self, node_ids: Sequence[str]) -> dict[str, dict[str, Any]]:
        payloads: dict[str, dict[str, Any]] = {}
        for start in range(0, len(node_ids), _MAX_IN_BATCH):
            batch = list(node_ids[start : start + _MAX_IN_BATCH])
            placeholders = ",".join("?" * len(batch))
            rows = self.db.conn.execute(
                f"SELECT id, payload_json FROM graph_nodes WHERE id IN ({placeholders})",
                batch,
            ).fetchall()
            for row in rows:
                raw = row["payload_json"]
                parsed = json.loads(raw) if raw else {}
                payloads[str(row["id"])] = (
                    parsed if isinstance(parsed, dict) else {"value": parsed}
                )
        return payloads

    def load_schemas(self, node_ids: Sequence[str]) -> dict[str, dict[str, Any]]:
        """Load full ``payload_json`` dicts for requested IDs only, caching by ``(node_id, version)``."""
        if not node_ids:
            return {}

        # Deduplicate while preserving caller order.
        unique_ids = list(dict.fromkeys(node_ids))
        versions = self._fetch_versions(unique_ids)
        if not versions:
            return {}

        results: dict[str, dict[str, Any]] = {}
        missing_ids: list[str] = []

        with self._lock:
            for nid in unique_ids:
                ver = versions.get(nid)
                if ver is None:
                    continue
                key = (nid, ver)
                if key in self._cache:
                    self._cache.move_to_end(key)
                    results[nid] = self._cache[key]
                    self._hits += 1
                else:
                    # Purge stale cached versions for this node_id.
                    stale_keys = [k for k in self._cache if k[0] == nid and k[1] != ver]
                    for sk in stale_keys:
                        del self._cache[sk]
                    missing_ids.append(nid)
                    self._misses += 1

        if missing_ids:
            fetched = self._fetch_payloads(missing_ids)
            with self._lock:
                for nid in missing_ids:
                    if nid not in fetched:
                        continue
                    ver = versions[nid]
                    key = (nid, ver)
                    self._cache[key] = fetched[nid]
                    self._cache.move_to_end(key)
                    results[nid] = fetched[nid]
                    while len(self._cache) > self.maxsize:
                        self._cache.popitem(last=False)

        return results
