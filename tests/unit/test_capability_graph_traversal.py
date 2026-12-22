"""Unit tests for bipartite owns parent traversal, cycles, DTDR expansion, and budget packing."""

from __future__ import annotations

from pathlib import Path

from buddhi.capabilities.models import (
    DbCapabilityInput,
    GatePolicy,
    InvocationTrace,
    RetrievalQuery,
)
from buddhi.capabilities.service import CapabilityGraphService
from buddhi.storage.db import DatabaseManager


def test_owns_parent_traversal_and_cycle_safe_expansion(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "buddhi.db")
    db.initialize()
    svc = CapabilityGraphService(db, tmp_path)
    try:
        server = svc.upsert_db_capability(
            DbCapabilityInput(
                kind="mcp_server",
                name="fs_srv",
                summary_tier1="Local filesystem server",
            )
        )
        tool = svc.upsert_db_capability(
            DbCapabilityInput(
                kind="tool",
                name="mcp__fs_srv__read_notes",
                summary_tier1="Read markdown notes quickly",
            )
        )
        skill_a = svc.upsert_db_capability(
            DbCapabilityInput(
                kind="skill",
                name="alpha-skill",
                summary_tier1="Alpha workflow for notes",
            )
        )
        skill_b = svc.upsert_db_capability(
            DbCapabilityInput(
                kind="skill",
                name="beta-skill",
                summary_tier1="Unrelated lexical helper",
                edges=[(skill_a.id, "depends_on")],
            )
        )
        # Re-upsert alpha -> beta to create a cycle + add server -> tool owns edge
        svc.upsert_db_capability(
            DbCapabilityInput(
                kind="skill",
                name="alpha-skill",
                summary_tier1="Alpha workflow for notes",
                edges=[(skill_b.id, "depends_on")],
            )
        )
        svc.upsert_db_capability(
            DbCapabilityInput(
                kind="mcp_server",
                name="fs_srv",
                summary_tier1="Local filesystem server",
                edges=[(tool.id, "owns")],
            )
        )

        sub = svc.retrieve(RetrievalQuery(intent="read markdown notes", max_depth=2))
        by_name = {s.name: s for s in sub.nodes}
        assert "mcp__fs_srv__read_notes" in by_name
        assert by_name["mcp__fs_srv__read_notes"].parent_id == server.id
        assert "alpha-skill" in by_name
        assert "beta-skill" in by_name
    finally:
        db.close()


def test_mandatory_rules_first_and_budget_truncation(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "buddhi.db")
    db.initialize()
    svc = CapabilityGraphService(db, tmp_path)
    try:
        svc.upsert_db_capability(
            DbCapabilityInput(
                kind="rule",
                name="invariant.md",
                summary_tier1="Always enforce zero cloud egress",
                gate_policy=GatePolicy(mandatory=True),
            )
        )
        for i in range(25):
            svc.upsert_db_capability(
                DbCapabilityInput(
                    kind="skill",
                    name=f"topic-{i:02d}",
                    summary_tier1=f"Topic {i:02d} handles query matching search words " * 2,
                )
            )
        sub = svc.retrieve(
            RetrievalQuery(intent="query matching search words", top_k=25, token_budget=90)
        )
        assert any(r.name == "invariant.md" for r in sub.mandatory_rules)
        assert sub.budget_used <= 90
        assert sub.omitted_count > 0
    finally:
        db.close()


def test_dtdr_learned_transition_boosts_followup_capability(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "buddhi.db")
    db.initialize()
    svc = CapabilityGraphService(db, tmp_path)
    try:
        a = svc.upsert_db_capability(
            DbCapabilityInput(
                kind="skill",
                name="step-a",
                summary_tier1="Run initial static analysis scan",
            )
        )
        b = svc.upsert_db_capability(
            DbCapabilityInput(
                kind="skill",
                name="step-b",
                summary_tier1="Publish artifact bundle",
            )
        )
        svc.get_or_create_session("sess-1")
        for idx in range(3):
            svc.repo.record_trace_and_update_transition(
                InvocationTrace(
                    trace_id=f"tr-{idx}",
                    session_id="sess-1",
                    event_kind="invoke",
                    prev_capability_id=a.id,
                    capability_id=b.id,
                    phase="plan",
                    outcome="success",
                )
            )
        # Set last_capability_id to A directly as server-side execution trace
        sess = svc.get_or_create_session("sess-1")
        svc.repo.upsert_session(sess.model_copy(update={"last_capability_id": a.id}))

        sub = svc.retrieve(
            RetrievalQuery(intent="static analysis scan", session_id="sess-1", top_k=5)
        )
        names = [n.name for n in sub.nodes]
        assert "step-b" in names
    finally:
        db.close()
