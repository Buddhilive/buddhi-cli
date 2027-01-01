"""Typer CLI command: `buddhi view` (visual explorer, implemented in Phase 3)."""

from __future__ import annotations

from pathlib import Path

import typer


def view_command(
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),  # noqa: B008
    no_open: bool = typer.Option(False, "--no-open", help="Do not open graph.html in browser."),
) -> None:
    """Generate `.buddhi/graph.html` and `.buddhi/GRAPH_REPORT.md`."""
    _ = (repo, no_open)
    typer.echo("`buddhi view` will be implemented in Phase 3.", err=True)
    raise typer.Exit(code=2)
