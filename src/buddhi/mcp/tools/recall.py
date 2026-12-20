"""A-MEM / Mem0 memory recall MCP handler (``buddhi_memory_recall``)."""

from __future__ import annotations

import json
from pathlib import Path

from buddhi.core.errors import CoreError, SqliteVecNotInstalledError


def execute_memory_recall(
    query: str,
    *,
    include_archival: bool = False,
    top_k: int = 5,
    root_path: Path | None = None,
) -> str:
    """Query active ``memory_notes`` and optionally evicted ``recall_messages``."""
    try:
        from buddhi.core.db import CoreDatabase
        from buddhi.core.embeddings import HashTFIDFEmbeddingProvider
        from buddhi.core.memory_engine import MemoryEngine
    except ImportError as exc:
        return json.dumps(
            {
                "error": f"Core dependencies unavailable: {exc}. "
                'Install with: uv pip install "buddhi-ai[core]"'
            }
        )

    ws_root = (root_path or Path.cwd()).resolve()
    try:
        with CoreDatabase(ws_root, embedding_dim=768) as db:
            engine = MemoryEngine(db, HashTFIDFEmbeddingProvider(dimension=768))
            hits = engine.recall(query, top_k=top_k, include_archival=include_archival)
        return json.dumps([h.to_dict() for h in hits], ensure_ascii=False)
    except SqliteVecNotInstalledError as exc:
        return json.dumps({"error": str(exc)})
    except (CoreError, ValueError) as exc:
        return json.dumps({"error": f"Memory recall failed: {exc}"})
