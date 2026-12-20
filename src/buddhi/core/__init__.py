"""BuddhiAI CLI 2.0 core substrate (SQLite + sqlite-vec, memory, context paging)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from buddhi.core.errors import (
    ContextBudgetExceededError,
    CoreError,
    EmbeddingDimensionMismatchError,
    GraphSyncError,
    MemoryNoteNotFoundError,
    SchemaMigrationError,
    SqliteVecNotInstalledError,
)

if TYPE_CHECKING:
    from buddhi.core.db import CoreDatabase, CoreDBConfig

__all__ = [
    "ContextBudgetExceededError",
    "CoreDBConfig",
    "CoreDatabase",
    "CoreError",
    "EmbeddingDimensionMismatchError",
    "GraphSyncError",
    "MemoryNoteNotFoundError",
    "SchemaMigrationError",
    "SqliteVecNotInstalledError",
]


def __getattr__(name: str) -> Any:
    if name in ("CoreDatabase", "CoreDBConfig"):
        from buddhi.core import db

        return getattr(db, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
