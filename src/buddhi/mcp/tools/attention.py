"""Phase 2 lazy tool attention MCP handlers (``buddhi_attention_route``, ``buddhi_load_schema``)."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from buddhi.core.errors import CoreError, SqliteVecNotInstalledError

if TYPE_CHECKING:
    from buddhi.core.tool_attention import LazySchemaLoader

_SCHEMA_LOADERS: dict[Path, LazySchemaLoader] = {}
_LOADER_LOCK = threading.Lock()


def clear_schema_loader_cache(root_path: Path | None = None) -> None:
    """Clear cached ``LazySchemaLoader`` instances (all or for one workspace)."""
    with _LOADER_LOCK:
        if root_path is None:
            _SCHEMA_LOADERS.clear()
        else:
            _SCHEMA_LOADERS.pop(root_path.resolve(), None)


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
        with CoreDatabase(ws_root, embedding_dim=768) as db, _LOADER_LOCK:
            loader = _SCHEMA_LOADERS.get(ws_root)
            if loader is None:
                loader = LazySchemaLoader(db)
                _SCHEMA_LOADERS[ws_root] = loader
            else:
                loader.db = db
            schemas = loader.load_schemas(node_ids)
        return json.dumps(schemas, ensure_ascii=False)
    except SqliteVecNotInstalledError as exc:
        return json.dumps({"error": str(exc)})
    except (CoreError, ValueError) as exc:
        return json.dumps({"error": f"Schema load failed: {exc}"})
