"""Lean FTS5 code-graph search helper for `buddhi_search`."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from buddhi.codegraph.store import CodeGraphStore


def search_code(db_path: Path, query: str, *, top_n: int = 5) -> dict[str, Any]:
    store = CodeGraphStore(db_path)
    hits = store.search_fts(query, limit=max(1, top_n))
    return {"query": query, "count": len(hits), "results": hits}
