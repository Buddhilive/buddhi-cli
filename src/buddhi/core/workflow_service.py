"""Paper2Code multi-stage workflow orchestration service (FR-022)."""

from __future__ import annotations

from typing import Any

from buddhi.core.event_bus import EventBus
from buddhi.storage.repositories import Repositories, WorkflowRunRecord

PAPER2CODE_STAGES = (
    "ingest_spec",
    "plan_architecture",
    "extract_components",
    "generate_code",
    "verify",
)


class WorkflowService:
    """Orchestrates Paper2Code multi-stage pipelines and streams stage notifications."""

    def __init__(self, repos: Repositories, event_bus: EventBus) -> None:
        self.repos = repos
        self.event_bus = event_bus

    async def start_paper2code(
        self,
        *,
        title: str,
        input_spec: dict[str, Any],
        project_id: str | None = None,
        thread_id: str | None = None,
        dry_run: bool = False,
    ) -> WorkflowRunRecord:
        run = self.repos.create_workflow_run(
            workflow_type="paper2code",
            title=title,
            input_spec=input_spec,
            project_id=project_id,
            thread_id=thread_id,
        )
        self.repos.update_workflow_run(run.id, status="running", current_stage=PAPER2CODE_STAGES[0])
        await self.event_bus.emit(
            "workflow.updated",
            {"workflow_id": run.id, "status": "running", "stage": PAPER2CODE_STAGES[0]},
            thread_id=thread_id,
            project_id=project_id,
        )
        completed_stages: list[str] = []
        for stage in PAPER2CODE_STAGES:
            self.repos.update_workflow_run(run.id, current_stage=stage)
            await self.event_bus.emit(
                "task.stream",
                {
                    "task_id": run.id,
                    "phase": "reason",
                    "token_usage": 0,
                    "log_line": f"Stage: {stage}",
                },
                thread_id=thread_id,
            )
            completed_stages.append(stage)
            if dry_run:
                continue
        final = self.repos.update_workflow_run(
            run.id,
            status="completed",
            current_stage=PAPER2CODE_STAGES[-1],
            output_summary={"stages_completed": completed_stages, "dry_run": dry_run},
        )
        await self.event_bus.emit(
            "workflow.updated",
            {"workflow_id": run.id, "status": "completed", "stages": completed_stages},
            thread_id=thread_id,
            project_id=project_id,
        )
        assert final is not None
        return final
