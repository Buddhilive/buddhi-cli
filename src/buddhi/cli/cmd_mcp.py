"""Typer CLI command: `buddhi mcp`."""

from __future__ import annotations

from pathlib import Path

import typer

from buddhi.mcp.server import main as run_mcp_main


def mcp_command(
    root: Path | None = typer.Option(None, "--root", "-r", help="Repository root path."),
    db_path: Path | None = typer.Option(None, "--db-path", help="Override tree-graph.db path."),
    capabilities_db: Path | None = typer.Option(
        None, "--capabilities-db", help="Override global capabilities.db path."
    ),
) -> None:
    """Start the BuddhiAI v2.0.0 FastMCP StdIO server."""
    argv: list[str] = []
    if root is not None:
        argv.extend(["--root", str(root)])
    if db_path is not None:
        argv.extend(["--db-path", str(db_path)])
    if capabilities_db is not None:
        argv.extend(["--capabilities-db", str(capabilities_db)])
    run_mcp_main(argv)
