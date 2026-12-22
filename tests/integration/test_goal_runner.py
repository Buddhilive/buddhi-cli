"""Integration tests for autonomous /goal tiered verification pipeline (T054)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from buddhi.core.goal_engine import GoalEngine, GoalRuntimeContext
from buddhi.storage.db import DatabaseManager
from buddhi.storage.repositories import Repositories


def _make_engine(tmp_path: Path) -> tuple[DatabaseManager, Repositories, GoalEngine, str]:
    db = DatabaseManager(tmp_path / "buddhi.db")
    db.initialize()
    repos = Repositories(db)
    proj = repos.upsert_project(str(tmp_path))
    thread = repos.create_thread(project_id=proj.id, title="goal-test")
    return db, repos, GoalEngine(repos), thread.id


@pytest.mark.asyncio
async def test_goal_verification_passes_on_exit_zero(tmp_path: Path) -> None:
    db, repos, engine, tid = _make_engine(tmp_path)
    try:
        cmd = f'"{sys.executable}" -c "print(123)"'
        goal = engine.create_goal(tid, "Verify print succeeds", verify_cmds=[cmd])
        updated = await engine.run_verification_pipeline(goal.id, workspace=tmp_path)
        assert updated.state == "passed"
        assert updated.rejection_count == 0
    finally:
        db.close()


@pytest.mark.asyncio
async def test_goal_verification_retries_on_nonzero_exit(tmp_path: Path) -> None:
    db, repos, engine, tid = _make_engine(tmp_path)
    try:
        cmd = f'"{sys.executable}" -c "import sys; sys.exit(1)"'
        goal = engine.create_goal(tid, "Should retry on fail", verify_cmds=[cmd])
        updated = await engine.run_verification_pipeline(goal.id, workspace=tmp_path)
        assert updated.state == "retry"
        assert updated.rejection_count == 1
    finally:
        db.close()


@pytest.mark.asyncio
async def test_goal_verification_escalates_on_unavailable_verifier(tmp_path: Path) -> None:
    db, repos, engine, tid = _make_engine(tmp_path)
    try:
        goal = engine.create_goal(
            tid,
            "Unavailable binary",
            verify_cmds=["nonexistent_buddhi_verifier_xyz_999"],
        )
        updated = await engine.run_verification_pipeline(goal.id, workspace=tmp_path)
        assert updated.state in {"retry", "escalated"}
    finally:
        db.close()


def test_goal_runtime_context_propose_and_confirm(tmp_path: Path) -> None:
    db, repos, engine, tid = _make_engine(tmp_path)
    try:
        ctx = GoalRuntimeContext(engine=engine, thread_id=tid)
        assert ctx.get_goal() is None
        created = ctx.update_goal("Initial objective")
        assert created.objective == "Initial objective"
        ctx.propose_goal_checks("pytest -q", "run unit suite")
        active = ctx.get_goal()
        assert active is not None
        assert len(active.proposed_checks) == 1
        assert active.verify_cmds == []
        confirmed = engine.confirm_proposed_check(active.id, 0)
        assert confirmed.verify_cmds == ["pytest -q"]
        assert confirmed.proposed_checks == []
    finally:
        db.close()
