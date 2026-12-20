"""Tests for ``buddhi.core.embeddings`` and ``buddhi.core.tool_attention`` (US3 / SC-002)."""

from __future__ import annotations

import math
from collections.abc import Sequence

import pytest
from conftest import requires_sqlite_vec

from buddhi.core.db import CoreDatabase
from buddhi.core.embeddings import (
    EmbeddingGemma2Provider,
    EmbeddingProvider,
    HashTFIDFEmbeddingProvider,
)
from buddhi.core.errors import CoreError, EmbeddingDimensionMismatchError
from buddhi.core.tool_attention import LazySchemaLoader, ToolVectorStore


def test_fallback_embedder_is_deterministic_normalized_and_configurable() -> None:
    p768 = HashTFIDFEmbeddingProvider(dimension=768)
    v1 = p768.embed("search code graph symbols")
    v2 = p768.embed("search code graph symbols")
    v3 = p768.embed("database migration transaction rollback")

    assert len(v1) == 768
    assert v1 == v2
    assert v1 != v3
    norm = math.sqrt(sum(x * x for x in v1))
    assert math.isclose(norm, 1.0, rel_tol=1e-6)

    p384 = HashTFIDFEmbeddingProvider(dimension=384)
    assert len(p384.embed("hello world")) == 384
    assert p768.embed("") == [0.0] * 768


def test_embedding_gemma2_hook_requires_backend_or_accepts_embed_fn() -> None:
    unconfigured = EmbeddingGemma2Provider(dimension=768)
    with pytest.raises(CoreError, match="not configured"):
        unconfigured.embed("hello")

    def fake_fn(texts: Sequence[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * 767 for _ in texts]

    configured = EmbeddingGemma2Provider(dimension=768, embed_fn=fake_fn)
    assert isinstance(configured, EmbeddingProvider)
    assert len(configured.embed("hello")) == 768


@requires_sqlite_vec
def test_vector_store_rejects_dimension_mismatch(core_db_384: CoreDatabase) -> None:
    with pytest.raises(EmbeddingDimensionMismatchError, match="384"):
        ToolVectorStore(core_db_384, HashTFIDFEmbeddingProvider(dimension=768))


@requires_sqlite_vec
def test_vector_search_phase1_omits_payload_json_and_filters_by_kind(
    core_db: CoreDatabase, deterministic_embedder: EmbeddingProvider
) -> None:
    store = ToolVectorStore(core_db, deterministic_embedder)
    assert store.search("anything") == []

    with core_db.transaction() as conn:
        for i in range(32):
            if i < 12:
                kind = "tool"
                nid = f"tool:t{i}"
                summary = (
                    f"Search and query graph tool number {i}"
                    if i == 3
                    else f"Helper tool {i}"
                )
            elif i < 24:
                kind = "skill"
                nid = f"skill:s{i}"
                summary = f"Workflow skill {i}"
            else:
                kind = "memory_note"
                nid = f"mem:m{i}"
                summary = f"Memory note {i}"
            conn.execute(
                "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    nid,
                    kind,
                    nid,
                    summary,
                    '{"huge_schema": "' + ("x" * 200) + '"}',
                    "2026-12-20T00:00:00Z",
                ),
            )
            store.upsert_node_embedding(nid, summary)

    hits = store.search("query graph tool", kind="tool", top_k=5)
    assert 1 <= len(hits) <= 5
    for hit in hits:
        assert hit.kind == "tool"
        d = hit.to_dict()
        assert set(d.keys()) == {
            "id",
            "kind",
            "name",
            "summary",
            "reliability_score",
            "distance",
        }
        assert "payload_json" not in d

    # Default search (kind=None) must exclude memory_note entries
    default_hits = store.search("memory note", top_k=10)
    assert all(h.kind != "memory_note" for h in default_hits)


@requires_sqlite_vec
def test_lazy_schema_loader_caches_by_id_version_and_invalidates_on_bump(
    core_db: CoreDatabase,
) -> None:
    with core_db.transaction() as conn:
        for nid, payload in [
            ("n1", '{"schema": "v1"}'),
            ("n2", '{"schema": "two"}'),
            ("n3", '{"schema": "three"}'),
        ]:
            conn.execute(
                "INSERT INTO graph_nodes (id, kind, name, summary, payload_json, version, updated_at) "
                "VALUES (?, 'tool', ?, '', ?, 1, '2026-12-20T00:00:00Z')",
                (nid, nid, payload),
            )

    loader = LazySchemaLoader(core_db, maxsize=2)
    assert loader.load_schemas([]) == {}

    first = loader.load_schemas(["n1", "n2"])
    assert set(first.keys()) == {"n1", "n2"}
    assert first["n1"] == {"schema": "v1"}
    assert loader.cache_stats() == {"hits": 0, "misses": 2, "size": 2}

    second = loader.load_schemas(["n1", "n2"])
    assert second["n1"] == {"schema": "v1"}
    assert loader.cache_stats() == {"hits": 2, "misses": 2, "size": 2}

    # Bump n1 version -> invalidates only n1
    with core_db.transaction() as conn:
        conn.execute(
            "UPDATE graph_nodes SET payload_json = ?, version = 2 WHERE id = 'n1'",
            ('{"schema": "v2"}',),
        )

    third = loader.load_schemas(["n1", "n2"])
    assert third["n1"] == {"schema": "v2"}
    assert third["n2"] == {"schema": "two"}
    assert loader.cache_stats() == {"hits": 3, "misses": 3, "size": 2}

    # Exceeding maxsize=2 evicts LRU entry
    loader.load_schemas(["n3"])
    assert loader.cache_stats()["size"] == 2
