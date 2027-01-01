"""Typer CLI command: `buddhi tour` (guided execution tours, implemented in Phase 3)."""

from __future__ import annotations

from pathlib import Path

import typer


def tour_command(
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),  # noqa: B008
) -> None:
    """Generate `.buddhi/TOURS.md` and `.buddhi/tours.json`."""
    _ = repo
    typer.echo("`buddhi tour` will be implemented in Phase 3.", err=True)
    raise typer.Exit(code=2)
