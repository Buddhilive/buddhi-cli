"""CLI subcommands for Paper2Code workflows, automations, schedules, and /goal loop."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Annotated

import typer

from buddhi.config import load_config
from buddhi.core.container import AppContainer
from buddhi.core.goal_engine import GoalEngine
from buddhi.core.scheduler_service import compute_next_run_iso


def register_automation_cli(
    app: typer.Typer,
    workflow_app: typer.Typer,
    automation_app: typer.Typer,
    schedule_app: typer.Typer,
) -> None:
    @app.command("loop")
    def loop_cmd(
        objective: str = typer.Argument(..., help="Goal objective for autonomous verification"),
        verify: Annotated[
            list[str] | None,
            typer.Option("--verify", help="Verification shell command (repeatable)"),
        ] = None,
        max_attempts: int = typer.Option(10, "--max-attempts", help="Max verification retries"),
    ) -> None:
        """Create and run an autonomous agent + verification /goal loop."""
        cfg = load_config()
        container = AppContainer(cfg, workspace=Path.cwd(), non_tty=True)
        container.start_sync()

        async def _run_loop() -> tuple[dict[str, object], bool]:
            proj = container.repos.upsert_project(str(container.workspace))
            thread = container.repos.create_thread(project_id=proj.id, title=objective[:60])
            engine = GoalEngine(container.repos)
            goal = engine.create_goal(
                thread.id,
                objective,
                verify_cmds=list(verify or []),
                max_attempts=max_attempts,
            )
            current = goal
            for attempt in range(1, max(1, max_attempts) + 1):
                turn_outcome = await container.runner.run_turn(
                    thread_id=thread.id,
                    prompt=(
                        objective
                        if attempt == 1
                        else f"Continue working on goal (attempt {attempt}): {objective}"
                    ),
                    workspace=container.workspace,
                    goal_id=goal.id,
                )
                current = engine.settle(goal.id)
                current = await engine.run_verification_pipeline(
                    goal.id,
                    workspace=container.workspace,
                    turn_id=str(turn_outcome.get("turn_id") or "") or None,
                    progress_marker=str(turn_outcome.get("final_text") or "")[:120],
                )
                if current.state in {"passed", "escalated", "paused", "cleared"}:
                    break
            return current.model_dump(), current.state == "passed"

        try:
            payload, passed = asyncio.run(_run_loop())
            typer.echo(json.dumps(payload, indent=2))
            if not passed:
                raise typer.Exit(code=1)
        finally:
            asyncio.run(container.drain_and_shutdown())

    @workflow_app.command("run")
    def workflow_run_cmd(
        title: str = typer.Argument(..., help="Workflow run title"),
        spec_path: str = typer.Option("", "--spec", help="Path to paper/spec file"),
        dry_run: bool = typer.Option(False, "--dry-run", help="Simulate pipeline stages"),
    ) -> None:
        """Run a Paper2Code multi-stage workflow."""
        cfg = load_config()
        container = AppContainer(cfg, workspace=Path.cwd(), non_tty=True)
        container.start_sync()
        try:
            proj = container.repos.upsert_project(str(container.workspace))
            run = asyncio.run(
                container.workflows.start_paper2code(
                    title=title,
                    input_spec={"spec_path": spec_path},
                    project_id=proj.id,
                    dry_run=dry_run,
                )
            )
            typer.echo(json.dumps(run.model_dump(), indent=2))
        finally:
            container.db.close()

    @workflow_app.command("list")
    def workflow_list_cmd() -> None:
        """List Paper2Code workflow runs."""
        cfg = load_config()
        container = AppContainer(cfg, workspace=Path.cwd(), non_tty=True)
        container.start_sync()
        try:
            runs = container.repos.list_workflow_runs()
            typer.echo(json.dumps([r.model_dump() for r in runs], indent=2))
        finally:
            container.db.close()

    @automation_app.command("create")
    def automation_create_cmd(
        name: str = typer.Argument(..., help="Automation display name"),
        expr: str = typer.Option(..., "--expr", help="Cron expression or interval seconds"),
        kind: str = typer.Option("cron", "--kind", help="Schedule kind: cron | interval | once"),
        prompt: str = typer.Option("", "--prompt", help="Task prompt payload"),
    ) -> None:
        """Create a scheduled local automation."""
        cfg = load_config()
        container = AppContainer(cfg, workspace=Path.cwd(), non_tty=True)
        container.start_sync()
        try:
            proj = container.repos.upsert_project(str(container.workspace))
            next_run = compute_next_run_iso(kind, expr)
            auto = container.repos.create_automation(
                project_id=proj.id,
                name=name,
                schedule_kind=kind,
                schedule_expr=expr,
                target_kind="prompt",
                target_payload={"prompt": prompt},
                next_run_at=next_run,
            )
            typer.echo(json.dumps(auto.model_dump(), indent=2))
        finally:
            container.db.close()

    @automation_app.command("list")
    def automation_list_cmd() -> None:
        """List scheduled automations."""
        cfg = load_config()
        container = AppContainer(cfg, workspace=Path.cwd(), non_tty=True)
        container.start_sync()
        try:
            items = container.repos.list_automations()
            typer.echo(json.dumps([a.model_dump() for a in items], indent=2))
        finally:
            container.db.close()

    @automation_app.command("runs")
    def automation_runs_cmd(
        automation_id: str = typer.Option(None, "--id", help="Filter by automation ID"),
    ) -> None:
        """List recent automation execution records."""
        cfg = load_config()
        container = AppContainer(cfg, workspace=Path.cwd(), non_tty=True)
        container.start_sync()
        try:
            runs = container.repos.list_automation_runs(automation_id=automation_id)
            typer.echo(json.dumps(runs, indent=2))
        finally:
            container.db.close()

    @schedule_app.command("list")
    def schedule_list_cmd() -> None:
        """List active recurring schedules."""
        automation_list_cmd()
