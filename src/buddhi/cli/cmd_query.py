"""Typer CLI command: `buddhi query` (DiffusionScorer + 3-tier BudgetedSlicePacker)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import typer

from buddhi.codegraph.builder import ensure_fresh_graph
from buddhi.codegraph.scoring import get_scorer
from buddhi.codegraph.scoring.neighborhood import get_scored_context
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.paths import code_graph_db_path, compute_repo_id, resolve_repo_root
from buddhi.metrics import record_event


def query_command(
    query: str = typer.Argument(..., help="Natural-language or symbol query."),
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),  # noqa: B008
    max_tokens: int = typer.Option(4000, "--max-tokens", help="Maximum tokens in returned slice."),
    steps: int = typer.Option(6, "--steps", help="Scoring steps (4-8 recommended)."),
    scorer: str = typer.Option(
        "auto",
        "--scorer",
        help="Subgraph scorer backend: auto, hybrid, diffusion, or trm.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON payload."),
) -> None:
    """Query the SQLite code graph and return a 3-tier token-budgeted context slice."""
    if scorer.strip().lower() not in {"auto", "hybrid", "diffusion", "trm", "trm_onnx"}:
        raise typer.BadParameter(
            "Expected one of: auto, hybrid, diffusion, trm", param_hint="--scorer"
        )
    t0 = time.perf_counter_ns()
    repo_root = repo.expanduser().resolve() if repo is not None else resolve_repo_root()
    db_path = code_graph_db_path(repo_root)
    if not db_path.is_file():
        ensure_fresh_graph(repo_root, db_path=db_path)

    store = CodeGraphStore(db_path)
    active_scorer = get_scorer(scorer)
    result = get_scored_context(
        store,
        query,
        repo_root=repo_root,
        max_tokens=max_tokens,
        steps=steps,
        scorer=active_scorer,
    )
    elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
    record_event(
        source="cli",
        tool_or_cmd="query",
        repo_id=compute_repo_id(repo_root),
        query_text=query,
        result_count=len(result.get("selected_nodes") or []),
        est_tokens=int(result.get("tokens_returned") or 0),
        tokens_returned=int(result.get("tokens_returned") or 0),
        baseline_raw_tokens=int(result.get("baseline_raw_tokens") or 0),
        tokens_saved=int(result.get("tokens_saved") or 0),
        scorer_backend=str(result.get("backend") or "diffusion"),
        duration_ms=elapsed_ms,
        metadata={"community_ids": result.get("community_ids") or [], "steps": steps},
    )

    if as_json:
        typer.echo(json.dumps(result, indent=2))
        return

    typer.echo(result["context"])
    typer.echo(
        f"\n[buddhi query: {result['tokens_returned']}/{max_tokens} tok | "
        f"saved {result['tokens_saved']} tok | backend={result['backend']} | "
        f"latency={result['latency_ms']:.1f}ms]"
    )
