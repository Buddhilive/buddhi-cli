"""FastMCP StdIO server entrypoint (`buddhi-mcp`) exposing 5 focused v3.0 tools."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from buddhi.core.paths import resolve_repo_root
from buddhi.mcp.tools_code import (
    exec_buddhi_get_context,
    exec_buddhi_graph_overview,
    exec_buddhi_impact_analysis,
    exec_buddhi_symbol_skeleton,
    exec_buddhi_trace_path,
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


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def buddhi_get_context(
    query: str,
    max_tokens: int = 4000,
    steps: int = 6,
    scorer: str = "auto",
    cwd: str | None = None,
) -> str:
    """Return a 3-tier token-budgeted context slice using SubgraphScorer (auto|trm|diffusion)."""
    return exec_buddhi_get_context(
        query=query,
        max_tokens=max_tokens,
        steps=steps,
        scorer=scorer,
        cwd=cwd or _active_root(),
        db_path=_STATE["db_path"],
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def buddhi_impact_analysis(
    symbol: str,
    depth: int = 2,
    cwd: str | None = None,
) -> str:
    """Return callers, affected tests, and blast radius for a symbol."""
    return exec_buddhi_impact_analysis(
        symbol=symbol,
        depth=depth,
        cwd=cwd or _active_root(),
        db_path=_STATE["db_path"],
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def buddhi_symbol_skeleton(
    file_path: str,
    cwd: str | None = None,
) -> str:
    """Return signatures/outline for a file without reading the full body."""
    return exec_buddhi_symbol_skeleton(
        file_path=file_path,
        cwd=cwd or _active_root(),
        db_path=_STATE["db_path"],
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def buddhi_trace_path(
    src_symbol: str,
    dst_symbol: str,
    cwd: str | None = None,
) -> str:
    """Find the shortest dependency path between two symbols."""
    return exec_buddhi_trace_path(
        src_symbol=src_symbol,
        dst_symbol=dst_symbol,
        cwd=cwd or _active_root(),
        db_path=_STATE["db_path"],
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def buddhi_graph_overview(
    cwd: str | None = None,
) -> str:
    """Summarize Leiden communities, god nodes, and entry points."""
    return exec_buddhi_graph_overview(
        cwd=cwd or _active_root(),
        db_path=_STATE["db_path"],
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="BuddhiAI CLI v3.0.0 FastMCP StdIO Server")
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
