"""Autonomous /goal verification state machine and guards (FR-021, Audit §2)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from buddhi.core.tools.terminal import run_terminal_command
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

    def settle(self, goal_id: str, *, active_subagents: int = 0) -> GoalRecord:
        """Prepare a goal for verification; hold completion claims while subagents run (cap 3)."""
        goal = self.repos.get_goal(goal_id)
        if goal is None:
            raise KeyError(f"Goal not found: {goal_id}")
        if active_subagents > 0:
            held = goal.held_claim_count + 1
            if held >= MAX_HELD_CLAIMS:
                updated = self.repos.update_goal(
                    goal_id,
                    state="escalated",
                    held_claim_count=held,
                    escalation_reason="held_claim_cap",
                )
            else:
                updated = self.repos.update_goal(
                    goal_id,
                    state="running",
                    held_claim_count=held,
                )
            assert updated is not None
            return updated
        updated = self.repos.update_goal(goal_id, state="verify", held_claim_count=0)
        assert updated is not None
        return updated

    async def run_verification_pipeline(
        self,
        goal_id: str,
        *,
        workspace: Path,
        turn_id: str | None = None,
        timeout_s: float = 60.0,
        progress_marker: str | None = None,
        reviewer: Callable[[GoalRecord, dict[str, Any]], Awaitable[GoalVerdictInput]] | None = None,
    ) -> GoalRecord:
        """Tiered verification: rule checks -> verify_cmds -> optional reviewer -> fail-closed."""
        goal = self.repos.get_goal(goal_id)
        if goal is None:
            raise KeyError(f"Goal not found: {goal_id}")
        if not goal.verify_cmds and reviewer is None:
            return self.apply_verdict(
                goal_id,
                GoalVerdictInput(
                    objective_version=goal.objective_version,
                    stage="rule",
                    confirmed=True,
                    progress_marker=progress_marker,
                    justification="No verification commands configured; rule check passed.",
                ),
                turn_id=turn_id,
            )

        self.repos.update_goal(goal_id, state="verify")
        for cmd in goal.verify_cmds:
            try:
                res = await run_terminal_command(cmd, workspace, timeout_s=timeout_s)
            except FileNotFoundError as exc:
                return self.apply_verdict(
                    goal_id,
                    GoalVerdictInput(
                        objective_version=goal.objective_version,
                        stage="command",
                        confirmed=False,
                        verifier_unavailable=True,
                        justification=f"Verifier unavailable for `{cmd}`: {exc}",
                    ),
                    turn_id=turn_id,
                )
            except Exception as exc:
                return self.apply_verdict(
                    goal_id,
                    GoalVerdictInput(
                        objective_version=goal.objective_version,
                        stage="command",
                        confirmed=False,
                        verifier_unavailable=True,
                        justification=f"Verifier error for `{cmd}`: {exc}",
                    ),
                    turn_id=turn_id,
                )
            exit_code = int(res.get("exit_code", 1))
            if exit_code != 0:
                stderr = str(res.get("stderr", "") or res.get("stdout", ""))[:500]
                marker = progress_marker or f"{cmd}:exit={exit_code}:{stderr[:80]}"
                return self.apply_verdict(
                    goal_id,
                    GoalVerdictInput(
                        objective_version=goal.objective_version,
                        stage="command",
                        confirmed=False,
                        progress_marker=marker,
                        justification=f"Command `{cmd}` exited with {exit_code}.",
                        evidence={"command": cmd, "exit_code": exit_code, "output": stderr},
                    ),
                    turn_id=turn_id,
                )

        if reviewer is not None:
            fresh_goal = self.repos.get_goal(goal_id) or goal
            try:
                review_verdict = await reviewer(fresh_goal, {"commands": goal.verify_cmds})
            except Exception as exc:
                return self.apply_verdict(
                    goal_id,
                    GoalVerdictInput(
                        objective_version=fresh_goal.objective_version,
                        stage="reviewer",
                        confirmed=False,
                        verifier_unavailable=True,
                        justification=f"Reviewer failed closed: {exc}",
                    ),
                    turn_id=turn_id,
                )
            return self.apply_verdict(goal_id, review_verdict, turn_id=turn_id)

        return self.apply_verdict(
            goal_id,
            GoalVerdictInput(
                objective_version=goal.objective_version,
                stage="command",
                confirmed=True,
                progress_marker=progress_marker,
                justification="All verification commands exited 0.",
                evidence={"commands": goal.verify_cmds},
            ),
            turn_id=turn_id,
        )


@dataclass
class GoalRuntimeContext:
    """Turn-scoped helper exposing get_goal, update_goal, and propose_goal_checks."""

    engine: GoalEngine
    thread_id: str

    def get_goal(self) -> GoalRecord | None:
        return self.engine.repos.get_active_goal(self.thread_id)

    def update_goal(self, objective: str) -> GoalRecord:
        active = self.get_goal()
        if active is None:
            return self.engine.create_goal(self.thread_id, objective)
        return self.engine.edit_objective(active.id, objective)

    def propose_goal_checks(self, command: str, reason: str) -> GoalRecord:
        active = self.get_goal()
        if active is None:
            raise KeyError(f"No active goal for thread: {self.thread_id}")
        return self.engine.propose_check(active.id, command, reason)
