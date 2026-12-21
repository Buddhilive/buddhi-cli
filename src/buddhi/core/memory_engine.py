"""A-MEM / Mem0 linked memory engine and read-only one-way OKF v0.2 import bridge."""

from __future__ import annotations

import datetime
import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from buddhi.core.embeddings import EmbeddingProvider, cosine_similarity, serialize_f32
from buddhi.core.errors import EmbeddingDimensionMismatchError, MemoryNoteNotFoundError
from buddhi.memory.security import SECRET_PATTERNS
from buddhi.memory.store import MemoryStore

if TYPE_CHECKING:
    from buddhi.core.db import CoreDatabase

_REDACTION_MARKER = "[REDACTED_SECRET]"


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _redact_secrets(text: str) -> str:
    result = text
    for pattern in SECRET_PATTERNS:
        result = pattern.sub(_REDACTION_MARKER, result)
    return result


@dataclass
class MemoryNote:
    """Linked A-MEM / Mem0 note persisted in ``memory_notes``."""

    id: str
    content: str
    context_description: str = ""
    keywords: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    linked_note_ids: list[str] = field(default_factory=list)
    source_type: str = "note"
    created_at: str = ""
    updated_at: str = ""
    superseded_by: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "content": self.content,
            "context_description": self.context_description,
            "keywords": list(self.keywords),
            "tags": list(self.tags),
            "linked_note_ids": list(self.linked_note_ids),
            "source_type": self.source_type,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "superseded_by": self.superseded_by,
        }


@dataclass(frozen=True)
class RecallResult:
    """A ranked hit returned by ``MemoryEngine.recall()``."""

    id: str
    source: str  # "memory_note" | "archival_message"
    content: str
    context_description: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": self.source,
            "content": self.content,
            "context_description": self.context_description,
            "score": self.score,
            "metadata": dict(self.metadata),
        }


@dataclass
class ImportReport:
    """Counters returned by one-way OKF import into ``core.db``."""

    imported: int = 0
    updated: int = 0
    skipped: int = 0
    total_seen: int = 0


class MemoryEngine:
    """Manages linked A-MEM notes, soft superseding, archival recall, and OKF import."""

    def __init__(self, db: CoreDatabase, provider: EmbeddingProvider) -> None:
        if provider.dimension != db.embedding_dim:
            raise EmbeddingDimensionMismatchError(
                f"EmbeddingProvider dimension {provider.dimension} does not match "
                f"CoreDatabase embedding_dim {db.embedding_dim}."
            )
        self.db = db
        self.provider = provider

    def _embed_note_text(
        self, content: str, context_description: str, keywords: Sequence[str]
    ) -> str:
        parts = [context_description.strip(), " ".join(keywords).strip()]
        combined = " ".join(p for p in parts if p)
        return combined if combined else content

    def _find_related_note_ids(
        self,
        embedding_blob: bytes,
        *,
        exclude_id: str,
        top_k: int,
    ) -> list[str]:
        if top_k <= 0:
            return []
        total = int(
            self.db.conn.execute("SELECT COUNT(*) FROM node_embeddings").fetchone()[0]
        )
        if total == 0:
            return []
        k_fetch = min(total, max(top_k * 4, 8))
        rows = self.db.conn.execute(
            """
            SELECT mn.id, ne.distance
            FROM node_embeddings AS ne
            JOIN memory_notes AS mn ON mn.id = ne.node_id
            WHERE ne.embedding MATCH ? AND k = ?
              AND mn.superseded_by IS NULL
              AND mn.id != ?
            ORDER BY ne.distance ASC
            LIMIT ?
            """,
            (embedding_blob, k_fetch, exclude_id, top_k),
        ).fetchall()
        return [str(r["id"]) for r in rows]

    def _upsert_note_records(
        self,
        *,
        note_id: str,
        content: str,
        source_type: str,
        context_description: str,
        keywords: Sequence[str],
        tags: Sequence[str],
        top_k_links: int = 3,
        content_digest: str | None = None,
    ) -> MemoryNote:
        safe_content = _redact_secrets(content)
        safe_context = _redact_secrets(context_description)
        kw_list = [str(k) for k in keywords]
        tag_list = [str(t) for t in tags]
        now = _utc_now_iso()

        embed_text = self._embed_note_text(safe_content, safe_context, kw_list)
        embed_blob = serialize_f32(self.provider.embed(embed_text))

        payload_obj: dict[str, Any] = {
            "source_type": source_type,
            "keywords": kw_list,
            "tags": tag_list,
        }
        if content_digest is not None:
            payload_obj["content_digest"] = content_digest
        payload_json = json.dumps(payload_obj, ensure_ascii=False)
        name = (safe_context[:80] if safe_context else note_id).strip() or note_id

        with self.db.transaction() as conn:
            related_ids = self._find_related_note_ids(
                embed_blob, exclude_id=note_id, top_k=top_k_links
            )

            conn.execute(
                """
                INSERT INTO graph_nodes (
                    id, kind, name, summary, payload_json, owner_node_id,
                    reliability_score, version, updated_at
                )
                VALUES (?, 'memory_note', ?, ?, ?, NULL, 1.0, 1, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    summary = excluded.summary,
                    payload_json = excluded.payload_json,
                    version = graph_nodes.version + 1,
                    updated_at = excluded.updated_at
                """,
                (note_id, name, safe_context[:500], payload_json, now),
            )

            conn.execute(
                """
                INSERT INTO memory_notes (
                    id, content, context_description, keywords_json, tags_json,
                    linked_note_ids_json, source_type, created_at, updated_at, superseded_by
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                ON CONFLICT(id) DO UPDATE SET
                    content = excluded.content,
                    context_description = excluded.context_description,
                    keywords_json = excluded.keywords_json,
                    tags_json = excluded.tags_json,
                    linked_note_ids_json = excluded.linked_note_ids_json,
                    source_type = excluded.source_type,
                    updated_at = excluded.updated_at
                """,
                (
                    note_id,
                    safe_content,
                    safe_context,
                    json.dumps(kw_list, ensure_ascii=False),
                    json.dumps(tag_list, ensure_ascii=False),
                    json.dumps(related_ids, ensure_ascii=False),
                    source_type,
                    now,
                    now,
                ),
            )

            for target_id in related_ids:
                conn.execute(
                    """
                    INSERT INTO graph_edges (source_id, target_id, relation, weight, is_valid)
                    VALUES (?, ?, 'links_to', 1.0, 1)
                    ON CONFLICT(source_id, target_id, relation) DO UPDATE SET
                        is_valid = 1
                    """,
                    (note_id, target_id),
                )

            conn.execute("DELETE FROM node_embeddings WHERE node_id = ?", (note_id,))
            conn.execute(
                "INSERT INTO node_embeddings (node_id, embedding) VALUES (?, ?)",
                (note_id, embed_blob),
            )

        return MemoryNote(
            id=note_id,
            content=safe_content,
            context_description=safe_context,
            keywords=kw_list,
            tags=tag_list,
            linked_note_ids=related_ids,
            source_type=source_type,
            created_at=now,
            updated_at=now,
            superseded_by=None,
        )

    def create_note(
        self,
        content: str,
        source_type: str = "note",
        context_description: str = "",
        keywords: Sequence[str] = (),
        tags: Sequence[str] = (),
        *,
        note_id: str | None = None,
        top_k_links: int = 3,
    ) -> MemoryNote:
        """Create a linked A-MEM note atomically with ``links_to`` graph edges."""
        nid = note_id or f"mem:{uuid.uuid4().hex}"
        return self._upsert_note_records(
            note_id=nid,
            content=content,
            source_type=source_type,
            context_description=context_description,
            keywords=keywords,
            tags=tags,
            top_k_links=top_k_links,
        )

    def supersede_note(self, old_id: str, new_note: MemoryNote) -> MemoryNote:
        """Soft-invalidate ``old_id`` by pointing ``superseded_by`` at the new note."""
        now = _utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT id FROM memory_notes WHERE id = ?", (old_id,)
            ).fetchone()
            if existing is None:
                raise MemoryNoteNotFoundError(f"Memory note not found: {old_id}")

            persisted = conn.execute(
                "SELECT id FROM memory_notes WHERE id = ?", (new_note.id,)
            ).fetchone()
            if persisted is None:
                created = self._upsert_note_records(
                    note_id=new_note.id,
                    content=new_note.content,
                    source_type=new_note.source_type,
                    context_description=new_note.context_description,
                    keywords=new_note.keywords,
                    tags=new_note.tags,
                )
            else:
                created = new_note

            conn.execute(
                "UPDATE memory_notes SET superseded_by = ?, updated_at = ? WHERE id = ?",
                (created.id, now, old_id),
            )
            return created

    def recall(
        self,
        query: str,
        *,
        top_k: int = 5,
        include_archival: bool = False,
        include_superseded: bool = False,
    ) -> list[RecallResult]:
        """Search ``memory_notes`` semantically + lexically (plus optional archival/superseded)."""
        if top_k < 1:
            return []

        superseded_clause = "" if include_superseded else "AND mn.superseded_by IS NULL"
        bare_superseded_clause = (
            "" if include_superseded else "WHERE superseded_by IS NULL"
        )
        lex_superseded_clause = (
            "" if include_superseded else "superseded_by IS NULL AND"
        )

        if not query.strip():
            browse_rows = self.db.conn.execute(
                f"""
                SELECT id, content, context_description, source_type,
                       keywords_json, tags_json, linked_note_ids_json,
                       superseded_by, created_at, updated_at
                FROM memory_notes
                {bare_superseded_clause}
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (top_k,),
            ).fetchall()
            results = [
                RecallResult(
                    id=str(row["id"]),
                    source="memory_note",
                    content=str(row["content"]),
                    context_description=str(row["context_description"]),
                    score=1.0,
                    metadata={
                        "source_type": str(row["source_type"]),
                        "keywords": json.loads(row["keywords_json"]),
                        "tags": json.loads(row["tags_json"]),
                        "linked_note_ids": json.loads(row["linked_note_ids_json"]),
                        "superseded_by": row["superseded_by"],
                        "created_at": str(row["created_at"]),
                        "updated_at": str(row["updated_at"]),
                    },
                )
                for row in browse_rows
            ]
            if include_archival and len(results) < top_k:
                evicted_rows = self.db.conn.execute(
                    """
                    SELECT id, session_id, role, content, created_at
                    FROM recall_messages
                    WHERE is_evicted = 1
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (top_k - len(results),),
                ).fetchall()
                for row in evicted_rows:
                    rid = f"recall:{row['id']}"
                    results.append(
                        RecallResult(
                            id=rid,
                            source="archival_message",
                            content=str(row["content"]),
                            context_description=f"Evicted {row['role']} message (session {row['session_id']})",
                            score=0.5,
                            metadata={
                                "session_id": str(row["session_id"]),
                                "role": str(row["role"]),
                                "created_at": str(row["created_at"]),
                            },
                        )
                    )
            return results[:top_k]

        note_count = int(
            self.db.conn.execute(
                f"SELECT COUNT(*) FROM memory_notes {bare_superseded_clause}"
            ).fetchone()[0]
        )
        results_by_key: dict[tuple[str, str], RecallResult] = {}
        query_vec = self.provider.embed(query)
        query_blob = serialize_f32(query_vec)

        if note_count > 0:
            has_nonzero_vec = any(v != 0.0 for v in query_vec)
            k_fetch = min(
                int(
                    self.db.conn.execute(
                        "SELECT COUNT(*) FROM node_embeddings"
                    ).fetchone()[0]
                ),
                max(top_k * 4, top_k),
            )
            if has_nonzero_vec and k_fetch > 0:
                sem_rows = self.db.conn.execute(
                    f"""
                    SELECT mn.id, mn.content, mn.context_description, mn.source_type,
                           mn.keywords_json, mn.tags_json, mn.linked_note_ids_json,
                           mn.superseded_by, mn.created_at, mn.updated_at,
                           ne.distance
                    FROM node_embeddings AS ne
                    JOIN memory_notes AS mn ON mn.id = ne.node_id
                    WHERE ne.embedding MATCH ? AND k = ? {superseded_clause}
                    ORDER BY ne.distance ASC
                    LIMIT ?
                    """,
                    (query_blob, k_fetch, top_k * 2),
                ).fetchall()
                for row in sem_rows:
                    dist = float(row["distance"])
                    score = 1.0 / (1.0 + max(0.0, dist))
                    key = ("memory_note", str(row["id"]))
                    results_by_key[key] = RecallResult(
                        id=str(row["id"]),
                        source="memory_note",
                        content=str(row["content"]),
                        context_description=str(row["context_description"]),
                        score=score,
                        metadata={
                            "source_type": str(row["source_type"]),
                            "keywords": json.loads(row["keywords_json"]),
                            "tags": json.loads(row["tags_json"]),
                            "linked_note_ids": json.loads(row["linked_note_ids_json"]),
                            "superseded_by": row["superseded_by"],
                            "created_at": str(row["created_at"]),
                            "updated_at": str(row["updated_at"]),
                        },
                    )

            pattern = f"%{_escape_like(query)}%"
            lex_rows = self.db.conn.execute(
                f"""
                SELECT id, content, context_description, source_type,
                       keywords_json, tags_json, linked_note_ids_json,
                       superseded_by, created_at, updated_at
                FROM memory_notes
                WHERE {lex_superseded_clause} (
                      content LIKE ? ESCAPE '\\'
                      OR context_description LIKE ? ESCAPE '\\'
                      OR keywords_json LIKE ? ESCAPE '\\'
                      OR tags_json LIKE ? ESCAPE '\\'
                  )
                LIMIT ?
                """,
                (pattern, pattern, pattern, pattern, top_k * 2),
            ).fetchall()
            for row in lex_rows:
                key = ("memory_note", str(row["id"]))
                if key in results_by_key:
                    prev = results_by_key[key]
                    results_by_key[key] = RecallResult(
                        id=prev.id,
                        source=prev.source,
                        content=prev.content,
                        context_description=prev.context_description,
                        score=prev.score + 0.5,
                        metadata=prev.metadata,
                    )
                else:
                    results_by_key[key] = RecallResult(
                        id=str(row["id"]),
                        source="memory_note",
                        content=str(row["content"]),
                        context_description=str(row["context_description"]),
                        score=0.5,
                        metadata={
                            "source_type": str(row["source_type"]),
                            "keywords": json.loads(row["keywords_json"]),
                            "tags": json.loads(row["tags_json"]),
                            "linked_note_ids": json.loads(row["linked_note_ids_json"]),
                            "superseded_by": row["superseded_by"],
                            "created_at": str(row["created_at"]),
                            "updated_at": str(row["updated_at"]),
                        },
                    )

        if include_archival:
            evicted_rows = self.db.conn.execute(
                """
                SELECT id, session_id, role, content, created_at
                FROM recall_messages
                WHERE is_evicted = 1
                ORDER BY id DESC
                LIMIT 200
                """
            ).fetchall()
            q_lower = query.lower()
            for row in evicted_rows:
                msg_content = str(row["content"])
                lex_boost = 0.5 if q_lower and q_lower in msg_content.lower() else 0.0
                sim = cosine_similarity(query_vec, self.provider.embed(msg_content))
                score = max(0.0, sim) + lex_boost
                if score <= 0.0:
                    continue
                rid = f"recall:{row['id']}"
                results_by_key[("archival_message", rid)] = RecallResult(
                    id=rid,
                    source="archival_message",
                    content=msg_content,
                    context_description=f"Evicted {row['role']} message (session {row['session_id']})",
                    score=score,
                    metadata={
                        "session_id": str(row["session_id"]),
                        "role": str(row["role"]),
                        "created_at": str(row["created_at"]),
                    },
                )

        ranked = sorted(results_by_key.values(), key=lambda r: r.score, reverse=True)
        return ranked[:top_k]

    def import_okf_memory(
        self,
        workspace_root: Path,
        *,
        scopes: list[str] | None = None,
    ) -> ImportReport:
        """One-way read-only import of OKF v0.2 project memory into ``memory_notes``."""
        target_scopes = scopes or ["project"]
        store = MemoryStore(workspace_root)
        nodes = store.list_nodes(scopes=target_scopes)
        report = ImportReport(total_seen=len(nodes))

        for node in nodes:
            note_id = f"okf:{node.id}"
            raw_material = json.dumps(
                {
                    "title": node.title,
                    "summary": node.summary,
                    "body": node.body,
                    "tags": node.frontmatter.tags,
                    "status": node.frontmatter.status.value,
                },
                sort_keys=True,
                ensure_ascii=False,
            )
            digest = hashlib.sha256(raw_material.encode("utf-8")).hexdigest()

            existing = self.db.conn.execute(
                "SELECT payload_json FROM graph_nodes WHERE id = ?", (note_id,)
            ).fetchone()
            if existing is not None:
                try:
                    existing_payload = json.loads(existing["payload_json"])
                except json.JSONDecodeError:
                    existing_payload = {}
                if existing_payload.get("content_digest") == digest:
                    report.skipped += 1
                    continue
                report.updated += 1
            else:
                report.imported += 1

            content = f"# {node.title}\n\n{node.body.strip()}".strip()
            self._upsert_note_records(
                note_id=note_id,
                content=content,
                source_type="decision",
                context_description=node.summary or node.title,
                keywords=list(node.frontmatter.tags),
                tags=[node.kind.value, *node.frontmatter.tags],
                content_digest=digest,
            )

        return report
