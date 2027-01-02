"""TRM-ready pluggable subgraph scoring package."""

from __future__ import annotations

from pathlib import Path

from buddhi.codegraph.scoring.diffusion import DiffusionScorer
from buddhi.codegraph.scoring.hybrid import HybridScorer
from buddhi.codegraph.scoring.packer import BudgetedSlicePacker
from buddhi.codegraph.scoring.protocol import (
    EDGE_KIND_WEIGHTS,
    NODE_KIND_IDS,
    LocalNeighborhoodMatrix,
    NodeProbabilityMask,
    SubgraphScorer,
)
from buddhi.codegraph.scoring.trm import TRMScorer


def get_scorer(
    backend: str = "auto",
    *,
    model_path: Path | str | None = None,
) -> SubgraphScorer:
    """Return a configured SubgraphScorer backend.

    - `"diffusion"`: deterministic Personalized PageRank scorer.
    - `"hybrid"`: min-max normalized blend of DiffusionScorer (0.6) + TRMScorer (0.4),
      falling back cleanly to `DiffusionScorer` when TRM is unavailable.
    - `"trm"`: `TRMScorer` (falls back cleanly to `DiffusionScorer` on error).
    - `"auto"`: defaults to `HybridScorer` (with `DiffusionScorer` fallback).
    """
    key = (backend or "auto").strip().lower()
    if key == "diffusion":
        return DiffusionScorer()
    if key in {"auto", "hybrid"}:
        hybrid = HybridScorer(model_path=model_path)
        if hybrid.is_available():
            return hybrid
        return DiffusionScorer()
    if key in {"trm", "trm_onnx"}:
        trm = TRMScorer(model_path=model_path)
        if trm.is_available():
            return trm
        return DiffusionScorer()
    raise ValueError(
        f"Unknown scorer backend: {backend!r} (expected 'auto', 'hybrid', 'diffusion', or 'trm')"
    )


__all__ = [
    "BudgetedSlicePacker",
    "DiffusionScorer",
    "EDGE_KIND_WEIGHTS",
    "HybridScorer",
    "LocalNeighborhoodMatrix",
    "NODE_KIND_IDS",
    "NodeProbabilityMask",
    "SubgraphScorer",
    "TRMScorer",
    "get_scorer",
]
