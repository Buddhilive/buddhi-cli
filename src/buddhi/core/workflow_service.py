"""Paper2Code multi-stage workflow orchestration service (FR-022)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from buddhi.core.event_bus import EventBus
from buddhi.storage.repositories import Repositories, WorkflowRunRecord

if TYPE_CHECKING:
    from buddhi.core.agent_runner import AgentRunner

PAPER2CODE_STAGES = (
    "ingest_spec",
    "plan_architecture",
    "extract_components",
    "generate_code",
    "verify",
)

_STAGE_PROMPTS: dict[str, str] = {
    "ingest_spec": (
        "Analyze the specification/paper input and summarize key requirements and constraints."
    ),
    "plan_architecture": (
        "Produce a concrete module and interface architecture plan from the ingested spec."
    ),
    "extract_components": (
        "Extract discrete implementable components, data models, and dependencies."
    ),
    "generate_code": "Generate clean, modular implementation code for the extracted components.",
    "verify": (
        "Verify the generated implementation against requirements and summarize check results."
    ),
}


class WorkflowService:
    """Orchestrates Paper2Code multi-stage pipelines and streams stage notifications."""

    def __init__(
        self,
        repos: Repositories,
        event_bus: EventBus,
        *,
        agent_runner: AgentRunner | None = None,
        workspace: Path | None = None,
    ) -> None:
        self.repos = repos
        self.event_bus = event_bus
        self.agent_runner = agent_runner
        self.workspace = workspace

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
        for idx, stage in enumerate(PAPER2CODE_STAGES):
            self.repos.upsert_workflow_stage(run.id, stage, idx, status="pending")

        self.repos.update_workflow_run(run.id, status="running", current_stage=PAPER2CODE_STAGES[0])
        await self.event_bus.emit(
            "workflow.updated",
            {"workflow_id": run.id, "status": "running", "stage": PAPER2CODE_STAGES[0]},
            thread_id=thread_id,
            project_id=project_id,
        )

        exec_thread_id = thread_id
        if not dry_run and self.agent_runner is not None and exec_thread_id is None:
            proj_id = project_id
            if proj_id is None:
                ws = self.workspace or Path.cwd()
                proj_id = self.repos.upsert_project(str(ws.resolve())).id
            exec_thread_id = self.repos.create_thread(
                project_id=proj_id, title=f"Paper2Code: {title[:60]}", source="automation"
            ).id

        completed_stages: list[str] = []
        stage_outputs: dict[str, Any] = {}
        for idx, stage in enumerate(PAPER2CODE_STAGES):
            self.repos.update_workflow_run(run.id, current_stage=stage)
            self.repos.upsert_workflow_stage(run.id, stage, idx, status="running")
            await self.event_bus.emit(
                "task.stream",
                {
                    "task_id": run.id,
                    "phase": "verify" if stage == "verify" else "reason",
                    "token_usage": 0,
                    "log_line": f"Stage: {stage}",
                },
                thread_id=exec_thread_id,
            )

            if dry_run or self.agent_runner is None:
                stage_result: dict[str, Any] = {
                    "mode": "dry_run" if dry_run else "no_runner",
                    "stage": stage,
                }
                self.repos.upsert_workflow_stage(
                    run.id, stage, idx, status="completed", output=stage_result
                )
                stage_outputs[stage] = stage_result
                completed_stages.append(stage)
                continue

            assert exec_thread_id is not None
            ws = self.workspace or Path.cwd()
            prior_context = json.dumps(stage_outputs, default=str)[:3000]
            prompt = (
                f"Paper2Code workflow '{title}' — stage '{stage}'.\n"
                f"Instruction: {_STAGE_PROMPTS[stage]}\n"
                f"Input spec: {json.dumps(input_spec, default=str)[:2000]}\n"
                f"Prior stage outputs: {prior_context}"
            )
            outcome = await self.agent_runner.run_turn(
                thread_id=exec_thread_id,
                prompt=prompt,
                workspace=ws,
            )
            if outcome.get("status") != "passed":
                err = str(outcome.get("error") or f"Stage '{stage}' failed")
                self.repos.upsert_workflow_stage(
                    run.id, stage, idx, status="failed", output=outcome, error_text=err
                )
                failed = self.repos.update_workflow_run(
                    run.id,
                    status="failed",
                    current_stage=stage,
                    output_summary={
                        "stages_completed": completed_stages,
                        "stage_outputs": stage_outputs,
                        "dry_run": dry_run,
                    },
                    error_text=err,
                )
                await self.event_bus.emit(
                    "workflow.updated",
                    {"workflow_id": run.id, "status": "failed", "stage": stage, "error": err},
                    thread_id=exec_thread_id,
                    project_id=project_id,
                )
                assert failed is not None
                return failed

            stage_outputs[stage] = {
                "turn_id": outcome.get("turn_id"),
                "final_text": outcome.get("final_text", ""),
            }
            self.repos.upsert_workflow_stage(
                run.id, stage, idx, status="completed", output=stage_outputs[stage]
            )
            completed_stages.append(stage)

        final = self.repos.update_workflow_run(
            run.id,
            status="completed",
            current_stage=PAPER2CODE_STAGES[-1],
            output_summary={
                "stages_completed": completed_stages,
                "stage_outputs": stage_outputs,
                "dry_run": dry_run,
            },
        )
        await self.event_bus.emit(
            "workflow.updated",
            {"workflow_id": run.id, "status": "completed", "stages": completed_stages},
            thread_id=exec_thread_id,
            project_id=project_id,
        )
        assert final is not None
        return final
