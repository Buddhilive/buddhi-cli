"""Integration tests for hybrid LiteRT-LM ISO retrieval and fail-open behavior."""

from __future__ import annotations

from buddhi.capabilities.embeddings import LiteRTLMEmbeddingProvider
from buddhi.capabilities.retrieval import CapabilityRetriever
from buddhi.capabilities.store import CapabilityStore


def test_hybrid_litert_embeddings_and_fail_open(
    seeded_store: CapabilityStore, mock_litert_server
) -> None:
    provider = LiteRTLMEmbeddingProvider(base_url=mock_litert_server.url, model="mock-emb-4d")

    # Index target capability with semantic cluster vector ("deploy rollout")
    target = seeded_store.resolve_by_type_name("agent", "deployment-specialist")
    assert target is not None
    vec, err = provider.embed_document(target.title, f"{target.summary} rollout cicd")
    assert vec is not None and err is None
    seeded_store.put_embedding(target.id, provider.model, target.content_hash, vec)

    # Paraphrase query ("shipping") shares zero lexical tokens with target name
    retriever = CapabilityRetriever(seeded_store, embedding_provider=provider)
    res = retriever.discover("shipping")
    assert res["diagnostics"]["mode"] == "hybrid"
    ids = [r["id"] for r in res["results"]]
    assert target.id in ids

    # Fail-open when server returns HTTP 500
    mock_litert_server.mode = "http_500"
    res_fail = retriever.discover("code review comments")
    assert res_fail["diagnostics"]["mode"] == "fts5"
    assert "fallback_note" in res_fail["diagnostics"]
    assert res_fail["results"]
