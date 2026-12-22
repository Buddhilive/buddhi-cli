"""JSON-RPC 2.0 handlers for autonomous /goal lifecycle and verification."""

from __future__ import annotations

from typing import Any

from buddhi.app_server.protocol import INVALID_PARAMS, RpcError
from buddhi.core.container import AppContainer
from buddhi.core.goal_engine import GoalEngine, GoalVerdictInput


def register_goal_handlers(container: AppContainer) -> None:
    d = container.dispatcher
    engine = GoalEngine(container.repos)

    async def goal_get(params: dict[str, Any]) -> dict[str, Any]:
        goal_id = params.get("goal_id")
        thread_id = params.get("thread_id")
        if goal_id:
            goal = container.repos.get_goal(str(goal_id))
        elif thread_id:
            goal = container.repos.get_active_goal(str(thread_id))
        else:
            raise RpcError(INVALID_PARAMS, "Provide goal_id or thread_id")
        return {"goal": goal.model_dump() if goal else None}

    async def goal_set(params: dict[str, Any]) -> dict[str, Any]:
        thread_id = str(params["thread_id"])
        objective = str(params["objective"])
        verify_cmds = [str(c) for c in params.get("verify_cmds", [])]
        max_attempts = params.get("max_attempts")
        goal = engine.create_goal(
            thread_id,
            objective,
            verify_cmds=verify_cmds,
            max_attempts=int(max_attempts) if max_attempts is not None else None,
        )
        await container.event_bus.emit(
            "goal.updated",
            {"goal_id": goal.id, "thread_id": thread_id, "state": goal.state},
            thread_id=thread_id,
        )
        return {"goal": goal.model_dump()}

    async def goal_edit(params: dict[str, Any]) -> dict[str, Any]:
        goal = engine.edit_objective(str(params["goal_id"]), str(params["objective"]))
        await container.event_bus.emit(
            "goal.updated",
            {"goal_id": goal.id, "state": goal.state, "version": goal.objective_version},
            thread_id=goal.thread_id,
        )
        return {"goal": goal.model_dump()}

    async def goal_pause(params: dict[str, Any]) -> dict[str, Any]:
        goal = engine.pause(str(params["goal_id"]))
        await container.event_bus.emit(
            "goal.updated",
            {"goal_id": goal.id, "state": goal.state},
            thread_id=goal.thread_id,
        )
        return {"goal": goal.model_dump()}

    async def goal_reopen(params: dict[str, Any]) -> dict[str, Any]:
        goal = engine.reopen(str(params["goal_id"]))
        await container.event_bus.emit(
            "goal.updated",
            {"goal_id": goal.id, "state": goal.state},
            thread_id=goal.thread_id,
        )
        return {"goal": goal.model_dump()}

    async def goal_clear(params: dict[str, Any]) -> dict[str, Any]:
        goal = engine.clear(str(params["goal_id"]))
        await container.event_bus.emit(
            "goal.updated",
            {"goal_id": goal.id, "state": goal.state},
            thread_id=goal.thread_id,
        )
        return {"goal": goal.model_dump()}

    async def goal_propose_check(params: dict[str, Any]) -> dict[str, Any]:
        goal = engine.propose_check(
            str(params["goal_id"]),
            str(params["command"]),
            str(params.get("reason", "")),
        )
        await container.event_bus.emit(
            "goal.updated",
            {"goal_id": goal.id, "proposed_checks": goal.proposed_checks},
            thread_id=goal.thread_id,
        )
        return {"goal": goal.model_dump()}

    async def goal_confirm_check(params: dict[str, Any]) -> dict[str, Any]:
        goal = engine.confirm_proposed_check(str(params["goal_id"]), int(params["index"]))
        await container.event_bus.emit(
            "goal.updated",
            {"goal_id": goal.id, "verify_cmds": goal.verify_cmds},
            thread_id=goal.thread_id,
        )
        return {"goal": goal.model_dump()}

    async def goal_verify(params: dict[str, Any]) -> dict[str, Any]:
        goal_id = str(params["goal_id"])
        goal = container.repos.get_goal(goal_id)
        if goal is None:
            raise RpcError(INVALID_PARAMS, f"Goal not found: {goal_id}")
        if "confirmed" in params:
            verdict = GoalVerdictInput(
                objective_version=int(params.get("objective_version", goal.objective_version)),
                stage=str(params.get("stage", "rule")),
                confirmed=bool(params["confirmed"]),
                justification=str(params.get("justification", "")),
                impossible=bool(params.get("impossible", False)),
                progress_marker=params.get("progress_marker"),
                verifier_unavailable=bool(params.get("verifier_unavailable", False)),
            )
            updated = engine.apply_verdict(goal_id, verdict, turn_id=params.get("turn_id"))
        else:
            updated = await engine.run_verification_pipeline(
                goal_id,
                workspace=container.workspace,
                turn_id=params.get("turn_id"),
            )
        await container.event_bus.emit(
            "goal.updated",
            {"goal_id": updated.id, "state": updated.state},
            thread_id=updated.thread_id,
        )
        return {"goal": updated.model_dump()}

    for name, fn in [
        ("thread/goal/get", goal_get),
        ("thread/goal/set", goal_set),
        ("thread/goal/edit", goal_edit),
        ("thread/goal/pause", goal_pause),
        ("thread/goal/reopen", goal_reopen),
        ("thread/goal/clear", goal_clear),
        ("thread/goal/propose-check", goal_propose_check),
        ("thread/goal/confirm-check", goal_confirm_check),
        ("thread/goal/verify", goal_verify),
    ]:
        d.register(name, fn)
