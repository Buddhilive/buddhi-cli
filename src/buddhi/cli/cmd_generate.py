"""Typer CLI command: `buddhi generate`."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console

from buddhi.cli.ui import print_generate_summary, render_banner
from buddhi.codegraph.builder import build_code_graph
from buddhi.core.paths import resolve_repo_root

console = Console()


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
    render_banner(console)
    print_generate_summary(summary, console=console)
