"""Unit tests for FTS5 + TF-IDF ISO scoring, wRRF fusion, and FTS5 injection hardening."""

from __future__ import annotations

from pathlib import Path

from buddhi.capabilities.embeddings import TfidfNgramProvider, cosine_sparse
from buddhi.capabilities.models import DbCapabilityInput, RetrievalQuery
from buddhi.capabilities.service import CapabilityGraphService
from buddhi.storage.capability_repository import sanitize_fts_query
from buddhi.storage.db import DatabaseManager


def _make_service(tmp_path: Path) -> tuple[DatabaseManager, CapabilityGraphService]:
    db = DatabaseManager(tmp_path / "buddhi.db")
    db.initialize()
    svc = CapabilityGraphService(db, tmp_path)
    return db, svc


def test_tfidf_ngram_cosine_prefers_related_text() -> None:
    provider = TfidfNgramProvider()
    provider.fit_corpus(
        [
            ("a", "database migration sqlite wal schema index"),
            ("b", "frontend angular button contrast accessibility wcag"),
            ("c", "sqlite query optimization index performance"),
        ]
    )
    q = provider.embed("sqlite database index")
    sim_a = cosine_sparse(q, provider.embed("database migration sqlite wal schema index"))
    sim_b = cosine_sparse(q, provider.embed("frontend angular button contrast accessibility wcag"))
    assert sim_a > sim_b
    assert sim_a > 0.2


def test_fts_query_sanitizer_neutralizes_operators() -> None:
    assert sanitize_fts_query("") == ""
    assert sanitize_fts_query("OR NOT NEAR() payload_tier2:* '; DROP TABLE x;--")
    sanitized = sanitize_fts_query("auth_token AND NOT foo:bar*")
    assert ":" not in sanitized
    assert "*" not in sanitized
    assert '"auth_token"' in sanitized


def test_hybrid_wrrf_retrieval_and_explain_report(tmp_path: Path) -> None:
    db, svc = _make_service(tmp_path)
    try:
        svc.upsert_db_capability(
            DbCapabilityInput(
                kind="skill",
                name="sqlite-tuning",
                summary_tier1="Optimize SQLite WAL queries and indexes",
                payload_tier2="Full SQLite WAL tuning guide.",
            )
        )
        svc.upsert_db_capability(
            DbCapabilityInput(
                kind="skill",
                name="css-layout",
                summary_tier1="Responsive grid layout for mobile screens",
                payload_tier2="CSS grid guide.",
            )
        )
        report = svc.explain_retrieval(RetrievalQuery(intent="sqlite wal index"))
        assert report.entries
        assert report.entries[0].name == "sqlite-tuning"
        assert report.entries[0].wrrf_score > 0
        assert report.entries[0].included is True

        # Adversarial FTS5 queries must never raise OperationalError
        for adv in [
            '""',
            "OR NOT NEAR()",
            "payload_tier2:*",
            "'; DROP TABLE capability_nodes;--",
            "x " * 5000,
        ]:
            sub = svc.retrieve(RetrievalQuery(intent=adv))
            assert sub.budget_limit == 1500
    finally:
        db.close()
