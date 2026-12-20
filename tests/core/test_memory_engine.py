"""Tests for ``buddhi.core.memory_engine`` (US5 / SC-004)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from conftest import requires_sqlite_vec

from buddhi.core.context_manager import ContextManager
from buddhi.core.db import CoreDatabase
from buddhi.core.embeddings import EmbeddingProvider
from buddhi.core.errors import MemoryNoteNotFoundError
from buddhi.core.memory_engine import MemoryEngine, MemoryNote
from buddhi.memory.models import MemoryFrontmatter, MemoryKind, MemoryNode
from buddhi.memory.store import MemoryStore


class _WordCounter:
    def count(self, text: str) -> int:
        return len(text.split())


@requires_sqlite_vec
def test_create_note_links_related_notes_and_creates_graph_edges(
    core_db: CoreDatabase, deterministic_embedder: EmbeddingProvider
) -> None:
    engine = MemoryEngine(core_db, deterministic_embedder)
    n1 = engine.create_note(
        content="Use SQLite WAL mode for concurrent reads.",
        source_type="decision",
        context_description="SQLite WAL concurrency configuration",
        keywords=["sqlite", "wal", "concurrency"],
    )
    n2 = engine.create_note(
        content="Use BEGIN IMMEDIATE for atomic SQLite writes.",
        source_type="decision",
        context_description="SQLite WAL atomic transaction locking",
        keywords=["sqlite", "wal", "transaction"],
    )
    n3 = engine.create_note(
        content="Set busy_timeout to 5000ms on SQLite connections.",
        source_type="decision",
        context_description="SQLite WAL busy timeout mitigation",
        keywords=["sqlite", "wal", "timeout"],
    )

    assert n1.id in n2.linked_note_ids
    assert len(n3.linked_note_ids) >= 1

    edge_count = core_db.conn.execute(
        "SELECT COUNT(*) FROM graph_edges WHERE relation = 'links_to' AND is_valid = 1"
    ).fetchone()[0]
    assert edge_count >= 2

    mirror_count = core_db.conn.execute(
        "SELECT COUNT(*) FROM graph_nodes WHERE kind = 'memory_note'"
    ).fetchone()[0]
    assert mirror_count == 3


@requires_sqlite_vec
def test_supersede_note_preserves_audit_and_excludes_from_default_recall(
    core_db: CoreDatabase, deterministic_embedder: EmbeddingProvider
) -> None:
    engine = MemoryEngine(core_db, deterministic_embedder)
    old = engine.create_note(
        content="Legacy token budget is 4000 tokens.",
        source_type="decision",
        context_description="Context token budget limit",
        keywords=["token", "budget"],
    )
    replacement = MemoryNote(
        id="mem:budget-8k",
        content="Active token budget is 8000 tokens.",
        source_type="decision",
        context_description="Context token budget limit",
        keywords=["token", "budget"],
    )
    engine.supersede_note(old.id, replacement)

    superseded_by = core_db.conn.execute(
        "SELECT superseded_by FROM memory_notes WHERE id = ?", (old.id,)
    ).fetchone()[0]
    assert superseded_by == "mem:budget-8k"

    hits = engine.recall("token budget", top_k=5, include_archival=False)
    ids = {h.id for h in hits}
    assert "mem:budget-8k" in ids
    assert old.id not in ids

    with pytest.raises(MemoryNoteNotFoundError):
        engine.supersede_note("mem:does-not-exist", replacement)


@requires_sqlite_vec
def test_recall_archival_includes_evicted_messages_only_when_requested(
    core_db: CoreDatabase, deterministic_embedder: EmbeddingProvider
) -> None:
    engine = MemoryEngine(core_db, deterministic_embedder)
    assert engine.recall("anything") == []

    cm = ContextManager(
        core_db, "sess-arch", max_token_budget=100, token_counter=_WordCounter()
    )
    cm.append_message(
        "user", "alpha zebra_archival_token " + " ".join(f"w{i}" for i in range(60))
    )
    cm.append_message("assistant", " ".join(f"z{i}" for i in range(40)))

    without_arch = engine.recall(
        "zebra_archival_token", top_k=5, include_archival=False
    )
    assert all(r.source != "archival_message" for r in without_arch)

    with_arch = engine.recall("zebra_archival_token", top_k=5, include_archival=True)
    assert any(
        r.source == "archival_message" and "zebra_archival_token" in r.content
        for r in with_arch
    )


@requires_sqlite_vec
def test_secret_patterns_are_redacted_and_like_wildcards_escaped(
    core_db: CoreDatabase, deterministic_embedder: EmbeddingProvider
) -> None:
    engine = MemoryEngine(core_db, deterministic_embedder)
    fake_secret = "sk-proj-" + ("a" * 36)
    note = engine.create_note(
        content=f"Never store {fake_secret} in memory.",
        source_type="decision",
        context_description="Secret hygiene",
    )
    assert fake_secret not in note.content
    assert "[REDACTED_SECRET]" in note.content

    # Wildcard-only query must not match unrelated rows
    engine.create_note(content="Normal architectural note.", source_type="decision")
    assert engine.recall("%\\", top_k=5) == []
    # Escaped underscore helper prevents SQL single-character wildcard matching
    from buddhi.core.memory_engine import _escape_like

    assert _escape_like("%_\\") == "\\%\\_\\\\"


@requires_sqlite_vec
def test_okf_one_way_import_is_idempotent_and_non_destructive(
    tmp_path: Path, core_db: CoreDatabase, deterministic_embedder: EmbeddingProvider
) -> None:
    store = MemoryStore(tmp_path)
    store.save_node(
        MemoryNode(
            frontmatter=MemoryFrontmatter(
                id="mem-decision-wal",
                kind=MemoryKind.DECISION,
                title="SQLite WAL Mode",
                summary="Use WAL for concurrent reads and atomic writes.",
                tags=["sqlite", "wal"],
            ),
            body="Enable PRAGMA journal_mode = WAL on core.db connections.",
        ),
        scope="project",
    )

    mem_dir = tmp_path / ".agents" / "memory"
    before_hashes = {
        p.relative_to(mem_dir).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(mem_dir.rglob("*.md"))
    }

    engine = MemoryEngine(core_db, deterministic_embedder)
    first = engine.import_okf_memory(tmp_path)
    assert first.imported == 1
    assert first.updated == 0
    assert first.skipped == 0

    second = engine.import_okf_memory(tmp_path)
    assert second.imported == 0
    assert second.updated == 0
    assert second.skipped == 1

    row = core_db.conn.execute(
        "SELECT source_type, content FROM memory_notes WHERE id = 'okf:mem-decision-wal'"
    ).fetchone()
    assert row is not None
    assert row["source_type"] == "decision"
    assert "SQLite WAL Mode" in row["content"]

    after_hashes = {
        p.relative_to(mem_dir).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(mem_dir.rglob("*.md"))
    }
    assert after_hashes == before_hashes
