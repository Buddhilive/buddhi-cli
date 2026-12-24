"""Topology query wrapper for `buddhi_graph`."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from buddhi.codegraph.store import CodeGraphStore


def run_graph_action(
    db_path: Path,
    action: str,
    *,
    top_n: int = 10,
) -> dict[str, Any]:
    store = CodeGraphStore(db_path)
    if action == "stats":
        return store.stats()
    if action == "god_nodes":
        return {"action": "god_nodes", "nodes": store.god_nodes(top_n=top_n)}
    return {"action": action, "stats": store.stats(), "note": "supported actions: stats, god_nodes"}
