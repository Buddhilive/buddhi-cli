from __future__ import annotations

from importlib import resources
from pathlib import Path

import typer
from rich.console import Console

from buddhi.util.fsutil import (
    BuddhiFsError,
    apply_managed_update,
    compute_managed_update_plan,
)

console = Console()
err_console = Console(stderr=True)

_AGENTS_TEMPLATE_PACKAGE = "buddhi.templates.agents"


def update(
    path: Path = typer.Argument(Path("."), help="Root directory to update."),  # noqa: B008
    yes: bool = typer.Option(
        False,
        "--yes",
        "-y",
        help="Overwrite Buddhi-managed harness files without prompting.",
    ),
) -> None:
    """Update Buddhi-managed skills, rules, agents, hooks, and templates in `.agents/`.

    Preserves `.agents/memory/`, `AGENTS.md`, `mcp_config.json`, and any
    user-authored custom files.
    """
    root = path.resolve()
    if not root.exists():
        err_console.print(f"[red]error:[/red] path does not exist: {root}")
        raise typer.Exit(code=1)
    if not root.is_dir():
        err_console.print(f"[red]error:[/red] not a directory: {root}")
        raise typer.Exit(code=1)

    agents_dir = root / ".agents"
    if not agents_dir.is_dir():
        err_console.print(
            f"[red]error:[/red] .agents/ not found in {root}. Run 'buddhi init' first."
        )
        raise typer.Exit(code=1)

    try:
        template_root = resources.files(_AGENTS_TEMPLATE_PACKAGE)
        with resources.as_file(template_root) as template_dir:
            plan = compute_managed_update_plan(template_dir, agents_dir)

            if not plan.to_overwrite and not plan.to_create:
                console.print("Nothing to update.")
                return

            console.print(
                "[yellow]warning:[/yellow] This will overwrite Buddhi-managed "
                "skills, rules, agents, hooks, and templates under .agents/."
            )
            console.print(
                "Preserved: .agents/memory/, AGENTS.md, .agents/mcp_config.json, "
                "and any custom user files."
            )

            if plan.to_overwrite:
                console.print(
                    f"\n[bold]Will overwrite ({len(plan.to_overwrite)}):[/bold]"
                )
                for p in plan.to_overwrite:
                    console.print(f"  ~ {p.relative_to(agents_dir)}")

            if plan.to_create:
                console.print(f"\n[bold]Will create ({len(plan.to_create)}):[/bold]")
                for p in plan.to_create:
                    console.print(f"  + {p.relative_to(agents_dir)}")

            if not yes:
                confirmed = typer.confirm(
                    "\nProceed with updating these Buddhi-managed files?",
                    default=False,
                )
                if not confirmed:
                    console.print("Update cancelled. No files were modified.")
                    return

            overwritten, created = apply_managed_update(plan)
            console.print(
                f"[green]done[/green] updated {overwritten} file(s), "
                f"created {created} file(s) in {agents_dir}"
            )
    except (BuddhiFsError, ModuleNotFoundError, FileNotFoundError) as exc:
        err_console.print(f"[red]error:[/red] failed updating .agents/: {exc}")
        raise typer.Exit(code=1) from exc
