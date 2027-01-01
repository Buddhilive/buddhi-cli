"""Typer CLI command: `buddhi tour` (guided execution tours)."""

from __future__ import annotations

import json
from pathlib import Path

import typer

from buddhi.codegraph.builder import ensure_fresh_graph
from buddhi.codegraph.tour import generate_tours
from buddhi.core.paths import code_graph_db_path, resolve_repo_root


def tour_command(
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),  # noqa: B008
    max_tours: int = typer.Option(12, "--max-tours", help="Maximum number of tours to generate."),
    max_steps: int = typer.Option(8, "--max-steps", help="Maximum steps per tour."),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON summary."),
) -> None:
    """Generate `.buddhi/TOURS.md` and `.buddhi/tours.json`."""
    repo_root = repo.expanduser().resolve() if repo is not None else resolve_repo_root()
    db_path = code_graph_db_path(repo_root)
    if not db_path.is_file():
        ensure_fresh_graph(repo_root, db_path=db_path)

    res = generate_tours(repo_root, db_path, max_tours=max_tours, max_steps=max_steps)
    if as_json:
        typer.echo(json.dumps(res, indent=2))
        return
    typer.echo(
        f"Generated {res['tour_count']} tour(s): {res['tours_md']} and {res['tours_json']}"
    )
