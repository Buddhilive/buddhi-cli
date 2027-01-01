"""TRM-ready pluggable subgraph scoring protocol and data structures."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

# Canonical edge-kind weights for neighborhood adjacency construction
EDGE_KIND_WEIGHTS: dict[str, float] = {
    "calls": 1.0,
    "async_calls": 1.0,
    "http_calls": 0.95,
    "inherits": 0.9,
    "implements": 0.9,
    "uses_type": 0.75,
    "decorates": 0.7,
    "imports": 0.65,
    "tests": 0.8,
    "config_ref": 0.6,
    "contains": 0.5,
    "defines": 0.5,
    "reads": 0.6,
    "writes": 0.65,
    "throws": 0.55,
    "file_changes_with": 0.45,
    "member_of": 0.25,
}

NODE_KIND_IDS: dict[str, int] = {
    "project": 0,
    "package": 1,
    "folder": 2,
    "file": 3,
    "module": 4,
    "class": 5,
    "function": 6,
    "method": 7,
    "interface": 8,
    "enum": 9,
    "type": 10,
    "route": 11,
    "service": 12,
    "table": 13,
    "heading": 14,
    "config": 15,
}


@dataclass(slots=True)
class LocalNeighborhoodMatrix:
    """Compact representation of a local code-graph neighborhood (N <= 256)."""

    node_ids: list[str]
    adj_matrix: Any  # np.ndarray shape (N, N) or list[list[float]] fallback
    edge_type_matrix: Any  # np.ndarray shape (N, N) or list[list[int]] fallback
    community_ids: Any  # np.ndarray shape (N,) or list[int] fallback
    node_features: Any  # np.ndarray shape (N, 3): [degree, token_count, kind_id]
    node_meta: dict[str, dict[str, Any]] = field(default_factory=dict)
    edges: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class NodeProbabilityMask:
    """Normalized probability distribution over nodes in a local neighborhood."""

    scores: dict[str, float]
    backend: str
    steps: int
    latency_ms: float


class SubgraphScorer(Protocol):
    """Protocol implemented by DiffusionScorer (Phase 2) and TRMScorer (Phase 5)."""

    def score(
        self,
        subgraph: LocalNeighborhoodMatrix,
        anchor_scores: Any,
        steps: int = 6,
    ) -> NodeProbabilityMask:
        """Score nodes in `subgraph` conditioned on `anchor_scores`."""
        ...
