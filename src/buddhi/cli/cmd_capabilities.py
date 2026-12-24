"""Typer CLI sub-app: `buddhi capabilities`."""

from __future__ import annotations

import json
from pathlib import Path

import typer

from buddhi.capabilities.catalog import seed_global_catalog
from buddhi.capabilities.embeddings import LiteRTLMEmbeddingProvider
from buddhi.capabilities.migrate import _first_summary_line, _parse_frontmatter
from buddhi.capabilities.retrieval import CapabilityRetriever
from buddhi.capabilities.store import CapabilityStore
from buddhi.core.config import load_config
from buddhi.core.models import ExecutionState
from buddhi.core.paths import repo_scope_for, resolve_repo_root
from buddhi.core.security import ValidationError

cap_app = typer.Typer(help="Inspect and manage the global capability graph.")


def _open_store(global_db: Path | None = None) -> CapabilityStore:
    cfg = load_config(global_db=global_db)
    store = CapabilityStore(cfg.capabilities_db)
    return store


@cap_app.command("list")
def cap_list(
    cap_type: str | None = typer.Option(None, "--type", help="Filter by capability type."),
    global_db: Path | None = typer.Option(None, "--global-db"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    store = _open_store(global_db)
    scope = repo_scope_for(resolve_repo_root())
    nodes = store.list_effective(repo_scope=scope, types=[cap_type] if cap_type else None)
    if as_json:
        typer.echo(
            json.dumps(
                [
                    {
                        "id": n.id,
                        "type": n.type,
                        "name": n.name,
                        "scope": n.scope,
                        "summary": n.summary,
                        "est_tokens": n.estimated_tokens,
                    }
                    for n in nodes
                ],
                indent=2,
            )
        )
        return
    for n in nodes:
        typer.echo(f"{n.id} ({n.estimated_tokens} tok) — {n.summary}")


@cap_app.command("search")
def cap_search(
    query: str = typer.Argument(...),
    phase: str | None = typer.Option(None, "--phase"),
    files: list[str] = typer.Option([], "--files"),
    top_k: int = typer.Option(8, "--top-k"),
    global_db: Path | None = typer.Option(None, "--global-db"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    store = _open_store(global_db)
    scope = repo_scope_for(resolve_repo_root())
    state = ExecutionState(phase=phase, active_files=list(files))
    payload = CapabilityRetriever(store).discover(
        query, repo_scope=scope, state=state, top_k=top_k
    )
    typer.echo(json.dumps(payload, indent=2) if as_json else json.dumps(payload["results"], indent=2))


@cap_app.command("show")
def cap_show(
    cap_id: str = typer.Argument(..., help="Capability ID or `<type>:<name>`."),
    depth: int = typer.Option(2, "--depth"),
    budget: int = typer.Option(4000, "--budget"),
    global_db: Path | None = typer.Option(None, "--global-db"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    store = _open_store(global_db)
    resolved_id = cap_id
    if not cap_id.startswith(("global:", "repo:")) and ":" in cap_id:
        t, n = cap_id.split(":", 1)
        node = store.resolve_by_type_name(t, n, repo_scope=repo_scope_for(resolve_repo_root()))
        if node is not None:
            resolved_id = node.id
    bundle = CapabilityRetriever(store).load_subgraph(
        [resolved_id], max_depth=depth, token_budget=budget
    )
    typer.echo(json.dumps(bundle.to_dict(), indent=2) if as_json else json.dumps(bundle.to_dict(), indent=2))


@cap_app.command("add")
def cap_add(
    path: Path = typer.Argument(..., help="Markdown file or skill directory."),
    cap_type: str = typer.Option("skill", "--type"),
    scope: str = typer.Option("repo", "--scope", help="'repo' or 'global'."),
    global_db: Path | None = typer.Option(None, "--global-db"),
) -> None:
    store = _open_store(global_db)
    md_file = (path / "SKILL.md") if path.is_dir() else path
    if not md_file.is_file():
        typer.echo(f"Error: file not found: {md_file}", err=True)
        raise typer.Exit(1)
    raw = md_file.read_text(encoding="utf-8")
    meta, body = _parse_frontmatter(raw)
    name = str(meta.get("name") or (path.name if path.is_dir() else path.stem)).strip().lower()
    summary = _first_summary_line(meta, body, name)
    resolved_scope = "global" if scope == "global" else repo_scope_for(resolve_repo_root())
    try:
        node, _ = store.upsert_capability(
            name=name,
            cap_type=cap_type,
            scope=resolved_scope,
            summary=summary,
            body=body,
            tags=[str(t) for t in meta.get("tags", [])]
            if isinstance(meta.get("tags"), list)
            else [],
            origin="user",
        )
    except ValidationError as exc:
        typer.echo(f"Validation error ({exc.code}): {exc.message}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Added {node.id} ({node.estimated_tokens} tok)")


@cap_app.command("remove")
def cap_remove(
    cap_id: str = typer.Argument(...),
    force: bool = typer.Option(False, "--force"),
    global_db: Path | None = typer.Option(None, "--global-db"),
) -> None:
    store = _open_store(global_db)
    try:
        removed = store.delete_capability(cap_id, force=force)
    except ValidationError as exc:
        typer.echo(f"Error ({exc.code}): {exc.message}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Removed: {removed} ({cap_id})")


@cap_app.command("reindex")
def cap_reindex(
    embeddings: bool = typer.Option(False, "--embeddings"),
    global_db: Path | None = typer.Option(None, "--global-db"),
) -> None:
    cfg = load_config(global_db=global_db)
    store = CapabilityStore(cfg.capabilities_db)
    store.rebuild_fts()
    embedded = 0
    if embeddings:
        provider = LiteRTLMEmbeddingProvider(
            base_url=cfg.litert_base_url,
            model=cfg.litert_model,
            connect_timeout=cfg.litert_connect_timeout,
            read_timeout=cfg.litert_read_timeout,
        )
        for node in store.list_effective(include_body=False):
            vec, err = provider.embed_document(node.title, f"{node.summary}\n{' '.join(node.tags)}")
            if vec is None:
                typer.echo(f"Embedding skipped: {err}", err=True)
                break
            store.put_embedding(node.id, provider.model, node.content_hash, vec)
            embedded += 1
    typer.echo(f"FTS5 rebuilt. Embeddings updated: {embedded}")


@cap_app.command("seed")
def cap_seed(global_db: Path | None = typer.Option(None, "--global-db")) -> None:
    store = _open_store(global_db)
    res = seed_global_catalog(store)
    typer.echo(json.dumps(res))


@cap_app.command("validate")
def cap_validate(global_db: Path | None = typer.Option(None, "--global-db")) -> None:
    store = _open_store(global_db)
    res = store.validate_integrity()
    typer.echo(json.dumps(res, indent=2))
    if not res["ok"]:
        raise typer.Exit(1)


@cap_app.command("tui")
def cap_tui(global_db: Path | None = typer.Option(None, "--global-db")) -> None:
    """Open the interactive Textual TUI for the capability graph."""
    try:
        from buddhi.cli.tui_capabilities import run_capabilities_tui
    except ImportError as exc:
        typer.echo(
            "Textual is not installed. Install with: uv sync --extra tui "
            "(or pip install 'buddhi-ai[tui]').",
            err=True,
        )
        raise typer.Exit(1) from exc

    store = _open_store(global_db)
    scope = repo_scope_for(resolve_repo_root())
    run_capabilities_tui(store, repo_scope=scope)
