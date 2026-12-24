"""Typer CLI sub-app: `buddhi sdd`."""

from __future__ import annotations

import json
from pathlib import Path

import typer

from buddhi.sdd.service import check_prerequisites, create_feature, setup_plan, setup_tasks

sdd_app = typer.Typer(help="Spec-Driven Development (SDD) helpers.")


@sdd_app.command("create")
def sdd_create(
    title: str = typer.Argument(..., help="Feature title."),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON output."),
    root: Path | None = typer.Option(None, "--root", help="Repository root."),
) -> None:
    res = create_feature(title, root=root)
    typer.echo(json.dumps(res) if as_json else f"Created {res['SPEC_FILE']}")


@sdd_app.command("setup-plan")
def sdd_setup_plan(
    as_json: bool = typer.Option(False, "--json", help="Emit JSON output."),
    root: Path | None = typer.Option(None, "--root", help="Repository root."),
) -> None:
    res = setup_plan(root=root)
    typer.echo(json.dumps(res) if as_json else f"Plan: {res['IMPL_PLAN']}")


@sdd_app.command("setup-tasks")
def sdd_setup_tasks(
    as_json: bool = typer.Option(False, "--json", help="Emit JSON output."),
    root: Path | None = typer.Option(None, "--root", help="Repository root."),
) -> None:
    res = setup_tasks(root=root)
    typer.echo(json.dumps(res) if as_json else f"Tasks dir: {res['FEATURE_DIR']}")


@sdd_app.command("check")
def sdd_check(
    require_tasks: bool = typer.Option(False, "--require-tasks"),
    include_tasks: bool = typer.Option(False, "--include-tasks"),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON output."),
    root: Path | None = typer.Option(None, "--root", help="Repository root."),
) -> None:
    res = check_prerequisites(
        require_tasks=require_tasks, include_tasks=include_tasks, root=root
    )
    typer.echo(json.dumps(res) if as_json else f"Feature dir: {res['FEATURE_DIR']}")
