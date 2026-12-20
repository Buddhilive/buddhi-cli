"""Error hierarchy for BuddhiAI CLI 2.0 core substrate."""

from __future__ import annotations


class CoreError(Exception):
    """Base exception for all BuddhiAI CLI 2.0 core substrate failures."""


class SqliteVecNotInstalledError(CoreError):
    """Raised when the optional ``sqlite-vec`` dependency is not installed."""


class SchemaMigrationError(CoreError):
    """Raised when a core database schema migration fails."""


class EmbeddingDimensionMismatchError(CoreError):
    """Raised when vector dimensions disagree with an existing ``node_embeddings`` table."""


class GraphSyncError(CoreError):
    """Raised when projecting ``tree-graph.db`` or capabilities into ``core.db`` fails."""


class ContextBudgetExceededError(CoreError):
    """Raised when immutable prompt context alone exceeds ``max_token_budget``."""


class MemoryNoteNotFoundError(CoreError):
    """Raised when a referenced ``memory_notes`` record does not exist."""
