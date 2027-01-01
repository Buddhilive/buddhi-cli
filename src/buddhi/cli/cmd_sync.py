"""Typer CLI command: `buddhi sync` (incremental SQLite code graph build)."""

from __future__ import annotations

import json
from pathlib import Path

import typer

from buddhi.cli.ui import print_generate_summary
from buddhi.codegraph.builder import build_code_graph
from buddhi.core.paths import resolve_repo_root


def sync_command(
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),  # noqa: B008
    full: bool = typer.Option(False, "--full", help="Force full re-index instead of incremental."),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Suppress stdout output."),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON summary."),
) -> None:
    """Incrementally sync the per-repo SQLite code graph."""
    repo_root = repo.expanduser().resolve() if repo is not None else resolve_repo_root()
    summary = build_code_graph(repo_root, incremental=not full)
    if quiet:
        return
    if as_json:
        typer.echo(json.dumps(summary, indent=2))
        return
    print_generate_summary(summary)
