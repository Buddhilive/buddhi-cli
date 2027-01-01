"""Typer CLI command: `buddhi query` (budgeted code-graph context retrieval)."""

from __future__ import annotations

import json
from pathlib import Path

import typer

from buddhi.codegraph.search import search_code
from buddhi.core.paths import code_graph_db_path, resolve_repo_root


def query_command(
    query: str = typer.Argument(..., help="Natural-language or symbol query."),
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),  # noqa: B008
    max_tokens: int = typer.Option(4000, "--max-tokens", help="Maximum tokens in returned slice."),
    steps: int = typer.Option(6, "--steps", help="Diffusion steps (4-8 recommended)."),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON payload."),
) -> None:
    """Query the SQLite code graph and return a token-budgeted context slice."""
    _ = (steps, as_json)  # Wired to DiffusionScorer in Phase 2
    repo_root = repo.expanduser().resolve() if repo is not None else resolve_repo_root()
    db_path = code_graph_db_path(repo_root)
    result = search_code(
        db_path=db_path,
        query=query,
        token_budget=max_tokens,
        repo_root=repo_root,
    )
    typer.echo(json.dumps(result, indent=2))
