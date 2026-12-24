"""Typer CLI command: `buddhi generate`."""

from __future__ import annotations

import json
from pathlib import Path

import typer

from buddhi.codegraph.builder import build_code_graph
from buddhi.core.paths import resolve_repo_root


def generate_command(
    path: Path | None = typer.Argument(None, help="Repository root (defaults to cwd)."),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON summary."),
) -> None:
    """Build or refresh the lean per-repo code graph (`tree-graph.db`)."""
    repo_root = resolve_repo_root(path)
    summary = build_code_graph(repo_root)
    if as_json:
        typer.echo(json.dumps(summary, indent=2))
        return
    typer.echo(
        f"Indexed {summary['files_parsed']} file(s) -> "
        f"{summary['nodes']} node(s), {summary['edges']} edge(s)\n"
        f"DB: {summary['db_path']}"
    )
