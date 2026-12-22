"""Unit tests for StateGatingEngine and server-authoritative anti-bypass controls."""

from __future__ import annotations

from pathlib import Path

import pytest

from buddhi.capabilities.gating import StateGatingEngine, apply_client_state_patch
from buddhi.capabilities.models import DbCapabilityInput, GatePolicy, RetrievalQuery, SessionState
from buddhi.capabilities.service import CapabilityGraphService
from buddhi.storage.db import DatabaseManager


def test_client_cannot_forge_server_authoritative_state(tmp_path: Path) -> None:
    session = SessionState(session_id="s1", workspace=str(tmp_path), phase="plan")
    updated, warnings = apply_client_state_patch(
        session,
        {
            "phase": "verify",
            "completed_capabilities": ["run_tests"],
            "approved": True,
            "active_files": ["src/app.py", "../outside.py"],
        },
        workspace=tmp_path,
    )
    assert updated.phase == "verify"
    assert updated.completed_capabilities == []
    assert updated.active_files == ["src/app.py"]
    assert any("completed_capabilities" in w for w in warnings)
    assert any("approved" in w for w in warnings)

    with pytest.raises(ValueError, match="Invalid phase"):
        apply_client_state_patch(updated, {"phase": "god_mode"}, workspace=tmp_path)


@pytest.mark.asyncio
async def test_fail_closed_gate_blocks_premature_invoke(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "buddhi.db")
    db.initialize()
    svc = CapabilityGraphService(db, tmp_path)
    try:
        gated = svc.upsert_db_capability(
            DbCapabilityInput(
                kind="skill",
                name="deploy-release",
                summary_tier1="Deploy build after verify and tests pass",
                payload_tier2="Deploy steps.",
                gate_policy=GatePolicy(
                    required_phases=["verify"],
                    required_completed=["run_tests"],
                ),
            )
        )
        svc.update_state("sess-g", {"phase": "plan"})
        sub = svc.retrieve(
            RetrievalQuery(intent="deploy build", session_id="sess-g", include_locked=True)
        )
        assert not any(n.id == gated.id for n in sub.nodes)
        assert any(n.id == gated.id for n in sub.locked_nodes)

        blocked = await svc.invoke(gated.id, {}, session_id="sess-g")
        assert blocked["ok"] is False
        assert blocked["error_code"] == "precondition_unmet"

        # Transition phase + record server-side completion
        svc.update_state("sess-g", {"phase": "verify"})
        sess = svc.get_or_create_session("sess-g")
        svc.repo.upsert_session(
            sess.model_copy(update={"completed_capabilities": ["run_tests"]})
        )
        allowed = await svc.invoke(gated.id, {}, session_id="sess-g")
        assert allowed["ok"] is True
    finally:
        db.close()


def test_gating_engine_blocks_hard_deny() -> None:
    engine = StateGatingEngine()
    from buddhi.capabilities.models import CapabilityNode

    node = CapabilityNode(
        id="tool:x",
        kind="tool",
        name="nuke",
        canonical_key="tool:nuke",
        gate_policy=GatePolicy(risk_level="hard_deny"),
    )
    decision = engine.evaluate(node, SessionState(session_id="s"), for_invocation=True)
    assert decision.allowed is False
    assert "risk_level:hard_deny" in decision.unmet_preconditions
