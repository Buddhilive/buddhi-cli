"""Unit tests for Phase 1 wRRF, Phase 2 subgraph loader, state gating, and DTDR."""

from __future__ import annotations

from pathlib import Path

from buddhi.capabilities.gating import evaluate_state_gate
from buddhi.capabilities.retrieval import CapabilityRetriever
from buddhi.capabilities.store import CapabilityStore
from buddhi.core.config import normalize_phase
from buddhi.core.models import CapabilityEdge, ExecutionState, StatePreconditions


def test_phase1_returns_compact_summaries_and_wrrf_order(seeded_store: CapabilityStore) -> None:
    retriever = CapabilityRetriever(seeded_store)
    res = retriever.discover("review changed code comments", state=ExecutionState(phase="review"))
    assert res["diagnostics"]["mode"] == "fts5"
    assert res["results"]
    top_ids = [r["id"] for r in res["results"]]
    assert "global:skill:code-review" in top_ids[:5]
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
    bundle = CapabilityRetriever(store).load_subgraph([seed.id], token_budget=2000)
    ids = [n.id for n in bundle.nodes]
    assert seed.id in ids
    assert base.id in ids
    assert bundle.budget_used <= 2000

    tight = CapabilityRetriever(store).load_subgraph([seed.id], token_budget=40)
    assert len(tight.nodes) == 1
    assert tight.nodes[0].truncated is True
    assert tight.notice is not None


def test_plan_and_grill_phase_support_and_gating(seeded_store: CapabilityStore) -> None:
    """SC-004: mismatched phase, file_globs, or prereqs never pass strict gating."""
    retriever = CapabilityRetriever(seeded_store)

    # grill phase excludes verify/build-only skills
    res = retriever.discover(
        "verify changes debug bug error",
        state=ExecutionState(phase="grill-me"),
        strict_gating=True,
        include_gated=True,
    )
    returned_ids = {r["id"] for r in res["results"]}
    assert "global:skill:verify" not in returned_ids
    assert "global:skill:debug" not in returned_ids
    gated_ids = {g["id"] for g in res["gated_out"]}
    assert "global:skill:verify" in gated_ids

    # plan-support loads all mandatory dependencies
    bundle = retriever.load_subgraph(["global:workflow:plan-support"], token_budget=4000)
    loaded = {n.id for n in bundle.nodes}
    assert "global:skill:okf-context" in loaded
    assert "global:skill:system-design" in loaded
    assert "global:skill:plan-checklist" in loaded

    # grill-me-support loads all mandatory dependencies
    g_bundle = retriever.load_subgraph(["global:workflow:grill-me-support"], token_budget=4000)
    g_loaded = {n.id for n in g_bundle.nodes}
    assert "global:skill:explore-unknowns" in g_loaded
    assert "global:skill:grill-interview-prompts" in g_loaded

    # Direct gate check for file_globs & prereqs
    node, _ = seeded_store.upsert_capability(
        name="ui-only",
        cap_type="rule",
        summary="UI only rule",
        body="UI body",
        preconditions=StatePreconditions(
            file_globs=["*.tsx"], required_prereqs=["global:workflow:plan-support"]
        ),
    )
    ok, reason = evaluate_state_gate(
        node, ExecutionState(active_files=["backend/app.py"], loaded_ids=[])
    )
    assert ok is False and reason is not None
    ok2, _ = evaluate_state_gate(
        node,
        ExecutionState(active_files=["src/View.tsx"], loaded_ids=["global:workflow:plan-support"]),
    )
    assert ok2 is True


def test_phase_alias_normalization() -> None:
    assert normalize_phase("/grill-me") == "grill"
    assert normalize_phase("specify") == "plan"
    assert normalize_phase("implement") == "build"
    assert normalize_phase("review") == "review"
    assert normalize_phase("  ") is None


def test_dtdr_boosts_next_workflow_step(seeded_store: CapabilityStore) -> None:
    retriever = CapabilityRetriever(seeded_store)
    state = ExecutionState(phase="plan", loaded_ids=["global:workflow:grill-me-support"])
    res = retriever.discover("plan next step", state=state, top_k=5)
    top_ids = [r["id"] for r in res["results"]]
    assert "global:workflow:plan-support" in top_ids
    hit = next(r for r in res["results"] if r["id"] == "global:workflow:plan-support")
    assert hit["signals"]["graph"] > 0.0
