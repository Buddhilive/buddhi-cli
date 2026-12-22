"""Integration tests for Paper2Code workflows and scheduled automations (T055)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from buddhi.core.event_bus import EventBus
from buddhi.core.scheduler_service import SchedulerService, compute_next_run_iso
from buddhi.core.workflow_service import PAPER2CODE_STAGES, WorkflowService
from buddhi.storage.db import DatabaseManager
from buddhi.storage.repositories import Repositories


@pytest.mark.asyncio
async def test_paper2code_workflow_emits_stages_and_persists(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "buddhi.db")
    db.initialize()
    try:
        repos = Repositories(db)
        bus = EventBus(repos)
        events: list[str] = []

        async def capture(method: str, params: dict[str, object]) -> None:
            events.append(method)

        bus.register_broadcaster(capture)
        svc = WorkflowService(repos, bus)
        proj = repos.upsert_project(str(tmp_path))
        run = await svc.start_paper2code(
            title="Test Paper",
            input_spec={"paper": "demo.md"},
            project_id=proj.id,
            dry_run=True,
        )
        assert run.status == "completed"
        assert run.current_stage == PAPER2CODE_STAGES[-1]
        assert run.output_summary["stages_completed"] == list(PAPER2CODE_STAGES)
        assert len(events) >= len(PAPER2CODE_STAGES) + 2
        listed = repos.list_workflow_runs()
        assert len(listed) == 1
    finally:
        db.close()


@pytest.mark.asyncio
async def test_scheduler_triggers_due_automation_and_records_history(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "buddhi.db")
    db.initialize()
    try:
        repos = Repositories(db)
        bus = EventBus(repos)
        proj = repos.upsert_project(str(tmp_path))
        now = datetime.now(UTC)
        past = (now - timedelta(minutes=5)).isoformat()
        auto = repos.create_automation(
            project_id=proj.id,
            name="Nightly check",
            schedule_kind="interval",
            schedule_expr="60",
            target_kind="prompt",
            target_payload={"prompt": "status"},
            next_run_at=past,
        )
        triggered: list[str] = []

        async def on_trigger(rec: object) -> dict[str, str]:
            triggered.append(auto.id)
            return {"status": "passed", "summary": "ok"}

        scheduler = SchedulerService(repos, bus, on_trigger=on_trigger)
        run_ids = await scheduler.tick(now=now)
        assert len(run_ids) == 1
        assert triggered == [auto.id]
        history = repos.list_automation_runs(automation_id=auto.id)
        assert len(history) == 1
        assert history[0]["status"] == "passed"
        cron_next = compute_next_run_iso("cron", "*/5 * * * *", now=now)
        assert cron_next is not None
    finally:
        db.close()
