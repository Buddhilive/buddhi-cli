"""Typer CLI command: `buddhi view` (self-contained graph explorer & report)."""

from __future__ import annotations

import json
import webbrowser
from pathlib import Path

import typer

from buddhi.codegraph.builder import ensure_fresh_graph
from buddhi.codegraph.visualizer import generate_visual_report
from buddhi.core.paths import code_graph_db_path, resolve_repo_root


def view_command(
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),  # noqa: B008
    no_open: bool = typer.Option(False, "--no-open", help="Do not open graph.html in browser."),
    max_nodes: int = typer.Option(350, "--max-nodes", help="Max nodes rendered in graph.html."),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON summary."),
) -> None:
    """Generate `.buddhi/graph.html` and `.buddhi/GRAPH_REPORT.md`."""
    repo_root = repo.expanduser().resolve() if repo is not None else resolve_repo_root()
    db_path = code_graph_db_path(repo_root)
    if not db_path.is_file():
        ensure_fresh_graph(repo_root, db_path=db_path)

    res = generate_visual_report(repo_root, db_path, max_nodes=max_nodes)
    if not no_open:
        webbrowser.open(Path(res["html_path"]).as_uri())
    if as_json:
        typer.echo(json.dumps(res, indent=2))
        return
    typer.echo(
        f"Generated {res['html_path']} ({res['nodes_shown']} nodes, {res['edges_shown']} edges, "
        f"{res['god_nodes']} god nodes) and {res['report_path']}"
    )
