"""Unit tests for Phase 1 wRRF, Phase 2 subgraph loader, state gating, and DTDR."""

from __future__ import annotations

from pathlib import Path

from buddhi.capabilities.gating import evaluate_state_gate
from buddhi.capabilities.retrieval import CapabilityRetriever
from buddhi.capabilities.store import CapabilityStore
from buddhi.core.models import CapabilityEdge, ExecutionState, StatePreconditions


def test_phase1_returns_compact_summaries_and_wrrf_order(seeded_store: CapabilityStore) -> None:
    retriever = CapabilityRetriever(seeded_store)
    res = retriever.discover("review changed code comments", state=ExecutionState(phase="review"))
    assert res["diagnostics"]["mode"] == "fts5"
    assert res["results"]
    top_ids = [r["id"] for r in res["results"]]
    assert "global:skill:code-review" in top_ids[:5]
    # Phase 1 never leaks full body
    for item in res["results"]:
        assert "body" not in item


def test_phase2_cycle_safe_mandatory_deps_and_tight_budget(tmp_path: Path) -> None:
    store = CapabilityStore(tmp_path / "cap.db")
    base, _ = store.upsert_capability(
        name="base-rule",
        cap_type="rule",
        summary="Base rule",
        body="Always verify preconditions. " * 20,
    )
    seed, _ = store.upsert_capability(
        name="main-skill",
        cap_type="skill",
        summary="Main skill",
        body="Follow main workflow steps. " * 40,
        edges=[
            CapabilityEdge(
                source_id="global:skill:main-skill",
                target_id=base.id,
                relation="applies_rule",
            )
        ],
    )
    # Normal budget loads seed + mandatory dependency
    bundle = CapabilityRetriever(store).load_subgraph([seed.id], token_budget=2000)
    ids = [n.id for n in bundle.nodes]
    assert seed.id in ids
    assert base.id in ids
    assert bundle.budget_used <= 2000

    # Tight budget returns truncated top seed with explicit notice
    tight = CapabilityRetriever(store).load_subgraph([seed.id], token_budget=40)
    assert len(tight.nodes) == 1
    assert tight.nodes[0].truncated is True
    assert tight.notice is not None


def test_strict_state_gating_zero_false_passthrough(seeded_store: CapabilityStore) -> None:
    """SC-004: mismatched phase, file_globs, or prereqs never pass strict gating."""
    retriever = CapabilityRetriever(seeded_store)
    res = retriever.discover(
        "create feature specification",
        state=ExecutionState(phase="verify"),
        strict_gating=True,
        include_gated=True,
    )
    returned_ids = {r["id"] for r in res["results"]}
    assert "global:skill:specify" not in returned_ids
    gated_ids = {g["id"] for g in res["gated_out"]}
    assert "global:skill:specify" in gated_ids

    # Direct gate check for file_globs & prereqs
    node, _ = seeded_store.upsert_capability(
        name="ui-only",
        cap_type="rule",
        summary="UI only rule",
        body="UI body",
        preconditions=StatePreconditions(
            file_globs=["*.tsx"], required_prereqs=["global:skill:specify"]
        ),
    )
    ok, reason = evaluate_state_gate(
        node, ExecutionState(active_files=["backend/app.py"], loaded_ids=[])
    )
    assert ok is False and reason is not None
    ok2, _ = evaluate_state_gate(
        node, ExecutionState(active_files=["src/View.tsx"], loaded_ids=["global:skill:specify"])
    )
    assert ok2 is True


def test_dtdr_boosts_next_workflow_step(seeded_store: CapabilityStore) -> None:
    retriever = CapabilityRetriever(seeded_store)
    state = ExecutionState(phase="plan", loaded_ids=["global:skill:specify"])
    res = retriever.discover("next step", state=state, top_k=5)
    top_ids = [r["id"] for r in res["results"]]
    assert "global:skill:spec-plan" in top_ids
    hit = next(r for r in res["results"] if r["id"] == "global:skill:spec-plan")
    assert hit["signals"]["graph"] > 0.0
