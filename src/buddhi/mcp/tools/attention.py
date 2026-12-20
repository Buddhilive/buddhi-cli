"""Phase 2 lazy tool attention MCP handlers (``buddhi_attention_route``, ``buddhi_load_schema``)."""

from __future__ import annotations

import json
from pathlib import Path

from buddhi.core.errors import CoreError, SqliteVecNotInstalledError


def _resolve_root(root_path: Path | None) -> Path:
    return (root_path or Path.cwd()).resolve()


def execute_attention_route(
    query: str,
    *,
    top_k: int = 5,
    kind: str | None = None,
    root_path: Path | None = None,
) -> str:
    """Return Phase 1 compact node summaries from ``core.db`` (omits ``payload_json``)."""
    try:
        from buddhi.core.db import CoreDatabase
        from buddhi.core.embeddings import HashTFIDFEmbeddingProvider
        from buddhi.core.tool_attention import ToolVectorStore
    except ImportError as exc:
        return json.dumps(
            {
                "error": f"Core dependencies unavailable: {exc}. "
                'Install with: uv pip install "buddhi-ai[core]"'
            }
        )

    ws_root = _resolve_root(root_path)
    try:
        with CoreDatabase(ws_root, embedding_dim=768) as db:
            store = ToolVectorStore(db, HashTFIDFEmbeddingProvider(dimension=768))
            hits = store.search(query, kind=kind, top_k=top_k)
        return json.dumps([h.to_dict() for h in hits], ensure_ascii=False)
    except SqliteVecNotInstalledError as exc:
        return json.dumps({"error": str(exc)})
    except (CoreError, ValueError) as exc:
        return json.dumps({"error": f"Attention route failed: {exc}"})


def execute_load_schema(
    node_ids: list[str],
    *,
    root_path: Path | None = None,
) -> str:
    """Return Phase 2 full ``payload_json`` dicts only for requested node IDs."""
    if not node_ids:
        return json.dumps({})

    try:
        from buddhi.core.db import CoreDatabase
        from buddhi.core.tool_attention import LazySchemaLoader
    except ImportError as exc:
        return json.dumps(
            {
                "error": f"Core dependencies unavailable: {exc}. "
                'Install with: uv pip install "buddhi-ai[core]"'
            }
        )

    ws_root = _resolve_root(root_path)
    try:
        with CoreDatabase(ws_root, embedding_dim=768) as db:
            loader = LazySchemaLoader(db)
            schemas = loader.load_schemas(node_ids)
        return json.dumps(schemas, ensure_ascii=False)
    except SqliteVecNotInstalledError as exc:
        return json.dumps({"error": str(exc)})
    except (CoreError, ValueError) as exc:
        return json.dumps({"error": f"Schema load failed: {exc}"})
