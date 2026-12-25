"""FastMCP StdIO server entrypoint (`buddhi-mcp`) exposing 5 lean tools."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from buddhi.core.paths import resolve_repo_root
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
}


def _active_root(cwd: str | None = None) -> str:
    if cwd:
        return str(resolve_repo_root(cwd))
    if _STATE["root"] is not None:
        return str(_STATE["root"])
    return str(resolve_repo_root())


# --- Core Code-Graph, Memory & TokenWise Tools (5) ---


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
    """Search via k-hop graph expansion (`mode='graph'`) or text fallback (`mode='text'`)."""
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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="BuddhiAI CLI v2.0.0 FastMCP StdIO Server")
    parser.add_argument("--root", "-r", type=Path, default=None, help="Repository root path")
    parser.add_argument("--db-path", type=Path, default=None, help="Override tree-graph.db path")
    args = parser.parse_args(argv)
    if args.root is not None:
        _STATE["root"] = args.root.expanduser().resolve()
    if args.db_path is not None:
        _STATE["db_path"] = args.db_path.expanduser().resolve()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
