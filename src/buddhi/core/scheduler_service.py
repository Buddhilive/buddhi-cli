"""Recurring cron/interval/once automation scheduler service (FR-022)."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from croniter import croniter

from buddhi.core.event_bus import EventBus
from buddhi.storage.repositories import AutomationRecord, Repositories

TriggerCallback = Callable[[AutomationRecord], Awaitable[dict[str, Any]]]


def compute_next_run_iso(
    schedule_kind: str,
    schedule_expr: str,
    *,
    now: datetime | None = None,
) -> str | None:
    """Compute next UTC ISO timestamp for cron, interval, or once schedules."""
    base = now or datetime.now(UTC)
    kind = schedule_kind.lower()
    if kind == "cron":
        itr = croniter(schedule_expr, base)
        return itr.get_next(datetime).astimezone(UTC).isoformat()
    if kind == "interval":
        seconds = max(1, int(float(schedule_expr)))
        return (base + timedelta(seconds=seconds)).astimezone(UTC).isoformat()
    if kind == "once":
        dt = datetime.fromisoformat(schedule_expr.replace("Z", "+00:00"))
        return dt.astimezone(UTC).isoformat()
    raise ValueError(f"Unsupported schedule_kind: {schedule_kind}")


def is_due(record: AutomationRecord, *, now: datetime | None = None) -> bool:
    if not record.enabled or not record.next_run_at:
        return False
    ref = now or datetime.now(UTC)
    due = datetime.fromisoformat(record.next_run_at.replace("Z", "+00:00"))
    if due.tzinfo is None:
        due = due.replace(tzinfo=UTC)
    return due <= ref


class SchedulerService:
    """Asyncio loop polling SQLite automations and executing due jobs locally."""

    def __init__(
        self,
        repos: Repositories,
        event_bus: EventBus,
        on_trigger: TriggerCallback | None = None,
        *,
        poll_interval_s: float = 15.0,
    ) -> None:
        self.repos = repos
        self.event_bus = event_bus
        self.on_trigger = on_trigger
        self.poll_interval_s = poll_interval_s
        self._task: asyncio.Task[None] | None = None
        self._running = False

    def start(self) -> None:
        if self._task is not None:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _loop(self) -> None:
        while self._running:
            with contextlib.suppress(Exception):
                await self.tick()
            await asyncio.sleep(self.poll_interval_s)

    async def tick(self, *, now: datetime | None = None) -> list[str]:
        """Run all due automations once and return created automation_run IDs."""
        ref = now or datetime.now(UTC)
        triggered_ids: list[str] = []
        for auto in self.repos.list_automations():
            if not is_due(auto, now=ref):
                continue
            run_id = await self.run_automation(auto, trigger_kind="schedule", now=ref)
            triggered_ids.append(run_id)
        return triggered_ids

    async def run_automation(
        self,
        auto: AutomationRecord,
        *,
        trigger_kind: str = "manual",
        now: datetime | None = None,
    ) -> str:
        ref = now or datetime.now(UTC)
        next_run: str | None = None
        if auto.schedule_kind.lower() in {"cron", "interval"}:
            next_run = compute_next_run_iso(auto.schedule_kind, auto.schedule_expr, now=ref)
        elif auto.schedule_kind.lower() == "once":
            self.repos.toggle_automation(auto.id, False)

        summary_text = f"Executed {auto.target_kind} for {auto.name}"
        status = "passed"
        error_text: str | None = None
        workflow_run_id: str | None = None
        thread_id: str | None = None

        if self.on_trigger is not None:
            try:
                res = await self.on_trigger(auto)
                status = str(res.get("status", "passed"))
                summary_text = str(res.get("summary", summary_text))
                workflow_run_id = res.get("workflow_run_id")
                thread_id = res.get("thread_id")
            except Exception as exc:
                status = "failed"
                error_text = str(exc)

        run_id = self.repos.record_automation_run(
            auto.id,
            trigger_kind=trigger_kind,
            status=status,
            thread_id=thread_id,
            workflow_run_id=workflow_run_id,
            summary_text=summary_text,
            error_text=error_text,
            next_run_at=next_run,
        )
        await self.event_bus.emit(
            "automation.updated",
            {
                "automation_id": auto.id,
                "run_id": run_id,
                "status": status,
                "trigger_kind": trigger_kind,
            },
            project_id=auto.project_id,
        )
        return run_id
