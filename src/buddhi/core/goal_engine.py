"""Autonomous /goal verification state machine and guards (FR-021, Audit §2)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from buddhi.storage.repositories import GoalRecord, Repositories

MAX_STALLS = 3
MAX_REJECTIONS = 10
MAX_HELD_CLAIMS = 3
MIN_TURNS_BEFORE_SELF_BLOCK = 3


@dataclass
class GoalVerdictInput:
    objective_version: int
    stage: str  # rule | command | reviewer
    confirmed: bool
    justification: str
    impossible: bool = False
    progress_marker: str | None = None
    tokens: int = 0
    conflict: bool = False
    faithfulness: float | None = None
    evidence: dict[str, Any] | None = None
    verifier_unavailable: bool = False


class GoalEngine:
    """Enforces canonical /goal state transitions, staleness checks, and retry/stall caps."""

    def __init__(self, repos: Repositories) -> None:
        self.repos = repos

    def create_goal(
        self,
        thread_id: str,
        objective: str,
        verify_cmds: list[str] | None = None,
        max_attempts: int | None = None,
    ) -> GoalRecord:
        return self.repos.create_goal(
            thread_id, objective, verify_cmds=verify_cmds, max_attempts=max_attempts
        )

    def edit_objective(self, goal_id: str, new_objective: str) -> GoalRecord:
        goal = self.repos.get_goal(goal_id)
        if goal is None:
            raise KeyError(f"Goal not found: {goal_id}")
        updated = self.repos.update_goal(
            goal_id,
            objective=new_objective,
            objective_version=goal.objective_version + 1,
            state="running",
            stall_count=0,
        )
        assert updated is not None
        return updated

    def pause(self, goal_id: str) -> GoalRecord:
        updated = self.repos.update_goal(goal_id, state="paused")
        if updated is None:
            raise KeyError(f"Goal not found: {goal_id}")
        return updated

    def reopen(self, goal_id: str) -> GoalRecord:
        updated = self.repos.update_goal(goal_id, state="running", escalation_reason=None)
        if updated is None:
            raise KeyError(f"Goal not found: {goal_id}")
        return updated

    def clear(self, goal_id: str) -> GoalRecord:
        updated = self.repos.update_goal(goal_id, state="cleared")
        if updated is None:
            raise KeyError(f"Goal not found: {goal_id}")
        return updated

    def propose_check(self, goal_id: str, command: str, reason: str) -> GoalRecord:
        goal = self.repos.get_goal(goal_id)
        if goal is None:
            raise KeyError(f"Goal not found: {goal_id}")
        proposed = [
            *goal.proposed_checks,
            {"command": command, "reason": reason, "confirmed": False},
        ]
        updated = self.repos.update_goal(goal_id, proposed_checks=proposed)
        assert updated is not None
        return updated

    def confirm_proposed_check(self, goal_id: str, index: int) -> GoalRecord:
        """Two-step confirmation before adopting agent-proposed verification commands."""
        goal = self.repos.get_goal(goal_id)
        if goal is None:
            raise KeyError(f"Goal not found: {goal_id}")
        if index < 0 or index >= len(goal.proposed_checks):
            raise IndexError(f"Proposed check index out of range: {index}")
        item = goal.proposed_checks[index]
        cmds = [*goal.verify_cmds, str(item["command"])]
        remaining = [c for i, c in enumerate(goal.proposed_checks) if i != index]
        updated = self.repos.update_goal(goal_id, verify_cmds=cmds, proposed_checks=remaining)
        assert updated is not None
        return updated

    def apply_verdict(
        self, goal_id: str, verdict: GoalVerdictInput, *, turn_id: str | None = None
    ) -> GoalRecord:
        goal = self.repos.get_goal(goal_id)
        if goal is None:
            raise KeyError(f"Goal not found: {goal_id}")

        # Discard stale verdicts targeting an older objective version
        if verdict.objective_version != goal.objective_version:
            self.repos.record_goal_verdict(
                goal_id=goal_id,
                turn_id=turn_id,
                objective_version=verdict.objective_version,
                stage=verdict.stage,
                confirmed=False,
                stale=True,
                justification="Discarded stale verdict targeting older objective version.",
            )
            return goal

        # Unavailable verifier escalates without incrementing rejection count
        if verdict.verifier_unavailable:
            self.repos.record_goal_verdict(
                goal_id=goal_id,
                turn_id=turn_id,
                objective_version=verdict.objective_version,
                stage=verdict.stage,
                confirmed=False,
                justification=verdict.justification,
            )
            updated = self.repos.update_goal(
                goal_id, state="escalated", escalation_reason="verifier_unavailable"
            )
            assert updated is not None
            return updated

        self.repos.record_goal_verdict(
            goal_id=goal_id,
            turn_id=turn_id,
            objective_version=verdict.objective_version,
            stage=verdict.stage,
            confirmed=verdict.confirmed,
            impossible=verdict.impossible,
            conflict=verdict.conflict,
            faithfulness=verdict.faithfulness,
            tokens=verdict.tokens,
            progress_marker=verdict.progress_marker,
            justification=verdict.justification,
            evidence=verdict.evidence,
        )

        if verdict.confirmed:
            updated = self.repos.update_goal(
                goal_id,
                state="passed",
                progress_marker=verdict.progress_marker,
                escalation_reason=None,
            )
            assert updated is not None
            return updated

        if verdict.impossible:
            updated = self.repos.update_goal(
                goal_id, state="escalated", escalation_reason="impossible"
            )
            assert updated is not None
            return updated

        rejections = goal.rejection_count + 1
        stalls = (
            goal.stall_count + 1
            if (
                verdict.progress_marker is not None
                and verdict.progress_marker == goal.progress_marker
            )
            else 0
        )
        max_rej = goal.max_attempts if goal.max_attempts is not None else MAX_REJECTIONS
        if stalls >= MAX_STALLS:
            updated = self.repos.update_goal(
                goal_id,
                state="escalated",
                stall_count=stalls,
                rejection_count=rejections,
                progress_marker=verdict.progress_marker,
                escalation_reason="stall_cap",
            )
        elif rejections >= max_rej:
            updated = self.repos.update_goal(
                goal_id,
                state="escalated",
                stall_count=stalls,
                rejection_count=rejections,
                progress_marker=verdict.progress_marker,
                escalation_reason="rejection_cap",
            )
        else:
            updated = self.repos.update_goal(
                goal_id,
                state="retry",
                stall_count=stalls,
                rejection_count=rejections,
                progress_marker=verdict.progress_marker,
            )
        assert updated is not None
        return updated

    def can_self_block(self, goal: GoalRecord, *, user_denied_approval: bool = False) -> bool:
        if user_denied_approval:
            return True
        return goal.completed_turns >= MIN_TURNS_BEFORE_SELF_BLOCK
