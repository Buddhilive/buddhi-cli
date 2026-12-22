"""Unit tests for the /goal verification state machine and guards."""

from __future__ import annotations

from pathlib import Path

from buddhi.core.goal_engine import GoalEngine, GoalVerdictInput
from buddhi.storage.db import DatabaseManager
from buddhi.storage.repositories import Repositories


def test_goal_stall_rejection_and_staleness_guards(isolated_env: dict[str, Path]) -> None:
    db = DatabaseManager(isolated_env["buddhi_home"] / "buddhi.db")
    db.initialize()
    try:
        repos = Repositories(db)
        engine = GoalEngine(repos)
        thread = repos.create_thread(title="goal-test")
        goal = engine.create_goal(thread.id, "Fix bug", verify_cmds=["pytest"])

        # Two-step proposed check confirmation
        goal = engine.propose_check(goal.id, "ruff check", "lint")
        assert len(goal.proposed_checks) == 1
        goal = engine.confirm_proposed_check(goal.id, 0)
        assert "ruff check" in goal.verify_cmds

        # Stale verdict discarded after objective edit
        edited = engine.edit_objective(goal.id, "Fix bug v2")
        assert edited.objective_version == 2
        after_stale = engine.apply_verdict(
            goal.id,
            GoalVerdictInput(
                objective_version=1, stage="command", confirmed=True, justification="old"
            ),
        )
        assert after_stale.state == "running"

        # 3 consecutive unchanged progress_marker claims escalate with stall_cap
        engine.apply_verdict(
            goal.id,
            GoalVerdictInput(
                objective_version=2,
                stage="command",
                confirmed=False,
                progress_marker="m1",
                justification="fail 1",
            ),
        )
        engine.apply_verdict(
            goal.id,
            GoalVerdictInput(
                objective_version=2,
                stage="command",
                confirmed=False,
                progress_marker="m1",
                justification="fail 2",
            ),
        )
        engine.apply_verdict(
            goal.id,
            GoalVerdictInput(
                objective_version=2,
                stage="command",
                confirmed=False,
                progress_marker="m1",
                justification="fail 3",
            ),
        )
        escalated = engine.apply_verdict(
            goal.id,
            GoalVerdictInput(
                objective_version=2,
                stage="command",
                confirmed=False,
                progress_marker="m1",
                justification="fail 4",
            ),
        )
        assert escalated.state == "escalated"
        assert escalated.escalation_reason == "stall_cap"
    finally:
        db.close()
