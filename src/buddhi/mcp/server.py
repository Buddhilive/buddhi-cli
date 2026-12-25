"""FastMCP StdIO server entrypoint (`buddhi-mcp`) exposing 8 lean tools & resources."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from buddhi.capabilities.catalog import seed_global_catalog
from buddhi.capabilities.embeddings import LiteRTLMEmbeddingProvider
from buddhi.capabilities.session import SessionTracker
from buddhi.capabilities.store import CapabilityStore
from buddhi.core.config import load_config
from buddhi.core.paths import resolve_repo_root
from buddhi.mcp.resources import (
    render_capability_index,
    render_capability_markdown,
    render_capability_resource,
    render_current_state,
)
from buddhi.mcp.tools_capabilities import (
    exec_discover_capabilities,
    exec_load_capabilities,
    exec_set_state,
    exec_upsert_capability,
)
from buddhi.mcp.tools_code import (
    exec_buddhi_graph,
    exec_buddhi_memory,
    exec_buddhi_read,
    exec_buddhi_search,
)

mcp = FastMCP("buddhi-ai")

_STATE: dict[str, Any] = {
    "root": None,
    "db_path": None,
    "capabilities_db": None,
    "store": None,
    "tracker": None,
    "embedding_provider": None,
}


def _ensure_store() -> tuple[CapabilityStore, SessionTracker, LiteRTLMEmbeddingProvider | None]:
    if _STATE["store"] is None:
        cfg = load_config(global_db=_STATE["capabilities_db"])
        store = CapabilityStore(cfg.capabilities_db)
        if store.validate_integrity()["capabilities"] == 0:
            seed_global_catalog(store)
        tracker = SessionTracker(store)
        provider = (
            LiteRTLMEmbeddingProvider(
                base_url=cfg.litert_base_url,
                model=cfg.litert_model,
                connect_timeout=cfg.litert_connect_timeout,
                read_timeout=cfg.litert_read_timeout,
            )
            if cfg.embeddings_enabled
            else None
        )
        _STATE["store"] = store
        _STATE["tracker"] = tracker
        _STATE["embedding_provider"] = provider
    return _STATE["store"], _STATE["tracker"], _STATE["embedding_provider"]


def _active_root(cwd: str | None = None) -> str:
    if cwd:
        return str(resolve_repo_root(cwd))
    if _STATE["root"] is not None:
        return str(_STATE["root"])
    return str(resolve_repo_root())


# --- Capability Tools (4) ---


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def buddhi_discover_capabilities(
    intent: str,
    types: list[str] | None = None,
    phase: str | None = None,
    active_files: list[str] | None = None,
    top_k: int = 8,
    token_budget: int = 800,
    strict_gating: bool = True,
    include_gated: bool = False,
    cwd: str | None = None,
) -> str:
    """Phase 1: discover compact, state-gated capability summaries via FTS5 + wRRF + DTDR.

    Call at the start of a task, or on `/plan` (`phase="plan"`) or `/grill-me` (`phase="grill"`).
    """
    store, tracker, emb = _ensure_store()
    return exec_discover_capabilities(
        store,
        tracker,
        emb,
        intent=intent,
        types=types,
        phase=phase,
        active_files=active_files,
        top_k=top_k,
        token_budget=token_budget,
        strict_gating=strict_gating,
        include_gated=include_gated,
        cwd=cwd or _active_root(),
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def buddhi_load_capabilities(
    ids: list[str],
    max_depth: int = 2,
    token_budget: int = 4000,
    include_optional: bool = False,
    include_resources: bool = False,
    cwd: str | None = None,
) -> str:
    """Phase 2: load full capability bodies and mandatory dependency subgraph within budget."""
    store, tracker, _ = _ensure_store()
    return exec_load_capabilities(
        store,
        tracker,
        ids=ids,
        max_depth=max_depth,
        token_budget=token_budget,
        include_optional=include_optional,
        include_resources=include_resources,
        cwd=cwd or _active_root(),
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, idempotentHint=True))
def buddhi_set_state(
    phase: str | None = None,
    active_files: list[str] | None = None,
    loaded_ids: list[str] | None = None,
    last_outcome: str | None = None,
    reset: bool = False,
    cwd: str | None = None,
) -> str:
    """Update active ExecutionState phase (`plan`, `grill`, `build`, `verify`, `review`) and return unlocked hints.

    Command aliases such as `grill-me` are normalized automatically.
    """
    store, tracker, _ = _ensure_store()
    return exec_set_state(
        store,
        tracker,
        phase=phase,
        active_files=active_files,
        loaded_ids=loaded_ids,
        last_outcome=last_outcome,
        reset=reset,
        cwd=cwd or _active_root(),
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False))
def buddhi_upsert_capability(
    action: str,
    name: str,
    type: str,
    scope: str = "repo",
    summary: str = "",
    body: str = "",
    title: str | None = None,
    tags: list[str] | None = None,
    preconditions: dict[str, Any] | None = None,
    edges: list[dict[str, Any]] | None = None,
    resources: dict[str, str] | None = None,
    origin: str = "agent-staged",
    cwd: str | None = None,
) -> str:
    """Create, update, stage, or delete a capability with schema, cap, and cycle validation."""
    store, _, _ = _ensure_store()
    return exec_upsert_capability(
        store,
        action=action,
        name=name,
        cap_type=type,
        scope=scope,
        summary=summary,
        body=body,
        title=title,
        tags=tags,
        preconditions=preconditions,
        edges=edges,
        resources=resources,
        origin=origin,
        cwd=cwd or _active_root(),
    )


# --- Lean Core Code-Graph & Memory Tools (4) ---


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def buddhi_graph(
    action: str = "stats",
    top_n: int = 10,
    start: str | None = None,
    target: str | None = None,
    node_kinds: list[str] | None = None,
    edge_kinds: list[str] | None = None,
    max_depth: int = 3,
    min_confidence: float = 0.5,
    direction: str = "out",
    token_budget: int = 1200,
    base_ref: str | None = None,
    incremental: bool = True,
    project: str | None = None,
    cwd: str | None = None,
) -> str:
    """Query or manage the per-repo code graph.

    Actions: `stats`, `god_nodes`, `schema`, `architecture`, `traverse_bfs`,
    `trace_call_path`, `detect_changes`, `index`, `status`, `list_projects`, `delete_project`.
    """
    return exec_buddhi_graph(
        action=action,
        top_n=top_n,
        start=start,
        target=target,
        node_kinds=node_kinds,
        edge_kinds=edge_kinds,
        max_depth=max_depth,
        min_confidence=min_confidence,
        direction=direction,
        token_budget=token_budget,
        base_ref=base_ref,
        incremental=incremental,
        project=project,
        cwd=cwd or _active_root(),
        db_path=_STATE["db_path"],
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def buddhi_search(
    query: str,
    top_n: int = 5,
    mode: str = "graph",
    k_hops: int = 2,
    min_confidence: float = 0.5,
    token_budget: int = 1200,
    node_kinds: list[str] | None = None,
    cwd: str | None = None,
) -> str:
    """Search via lexically anchored k-hop expansion (`mode='graph'`) or text fallback (`mode='text'`)."""
    return exec_buddhi_search(
        query=query,
        top_n=top_n,
        mode=mode,
        k_hops=k_hops,
        min_confidence=min_confidence,
        token_budget=token_budget,
        node_kinds=node_kinds,
        cwd=cwd or _active_root(),
        db_path=_STATE["db_path"],
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def buddhi_read(
    path: str,
    symbol: str | None = None,
    start_line: int | None = None,
    end_line: int | None = None,
    cwd: str | None = None,
) -> str:
    """Read a focused file slice or symbol range strictly inside the active repository."""
    return exec_buddhi_read(
        path=path,
        symbol=symbol,
        start_line=start_line,
        end_line=end_line,
        cwd=cwd or _active_root(),
        db_path=_STATE["db_path"],
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False))
def buddhi_memory(
    action: str = "list",
    query: str = "",
    kind: str | None = None,
    active_files: list[str] | None = None,
    node_id: str | None = None,
    title: str = "",
    summary: str = "",
    body: str = "",
    path_globs: list[str] | None = None,
    tags: list[str] | None = None,
    cwd: str | None = None,
) -> str:
    """Search, read, list, add, or update OKF v0.2 project memory concepts."""
    return exec_buddhi_memory(
        action=action,
        query=query,
        kind=kind,
        active_files=active_files,
        node_id=node_id,
        title=title,
        summary=summary,
        body=body,
        path_globs=path_globs,
        tags=tags,
        cwd=cwd or _active_root(),
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def tokenwise_recall(
    id: str,
    query: str | None = None,
    cwd: str | None = None,
) -> str:
    """Recall the full original tool output trimmed by TokenWise using its recall blob ID."""
    import re

    from buddhi.tokenwise.store import TokenWiseStore, tokenwise_db_path

    root = _active_root(cwd)
    db_file = tokenwise_db_path(root)
    if not db_file.is_file():
        return f"TokenWise store not found at {db_file}."
    blob = TokenWiseStore(db_file).get_blob(id)
    if blob is None:
        return f"No TokenWise blob found for id `{id}`."
    text = str(blob["raw_text"])
    if query:
        try:
            pattern = re.compile(query, re.IGNORECASE)
            matches = [ln for ln in text.splitlines() if pattern.search(ln)]
        except re.error:
            low = query.lower()
            matches = [ln for ln in text.splitlines() if low in ln.lower()]
        return "\n".join(matches) if matches else f"(no lines matched query: {query})"
    return text


# --- Dynamic Database-Backed MCP Resources ---


@mcp.resource("buddhi://capabilities/index")
def res_capabilities_index() -> str:
    store, _, _ = _ensure_store()
    return render_capability_index(store, _active_root())


@mcp.resource("buddhi://capability/{cap_type}/{name}")
def res_capability_markdown(cap_type: str, name: str) -> str:
    store, _, _ = _ensure_store()
    return render_capability_markdown(store, cap_type, name, _active_root())


@mcp.resource("buddhi://capability/{cap_type}/{name}/resource/{rel_path}")
def res_capability_embedded(cap_type: str, name: str, rel_path: str) -> str:
    store, _, _ = _ensure_store()
    return render_capability_resource(store, cap_type, name, rel_path, _active_root())


@mcp.resource("buddhi://state/current")
def res_current_state() -> str:
    _, tracker, _ = _ensure_store()
    return render_current_state(tracker, _active_root())


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="BuddhiAI CLI v2.0.0 FastMCP StdIO Server")
    parser.add_argument("--root", "-r", type=Path, default=None, help="Repository root path")
    parser.add_argument("--db-path", type=Path, default=None, help="Override tree-graph.db path")
    parser.add_argument(
        "--capabilities-db",
        type=Path,
        default=None,
        help="Override global capabilities.db path",
    )
    args = parser.parse_args(argv)
    if args.root is not None:
        _STATE["root"] = args.root.expanduser().resolve()
    if args.db_path is not None:
        _STATE["db_path"] = args.db_path.expanduser().resolve()
    if args.capabilities_db is not None:
        _STATE["capabilities_db"] = args.capabilities_db.expanduser().resolve()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
