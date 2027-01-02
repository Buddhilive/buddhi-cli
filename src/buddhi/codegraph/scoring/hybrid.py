"""Hybrid subgraph scorer blending DiffusionScorer and TRMScorer."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from buddhi.codegraph.scoring.diffusion import DiffusionScorer
from buddhi.codegraph.scoring.protocol import (
    LocalNeighborhoodMatrix,
    NodeProbabilityMask,
)
from buddhi.codegraph.scoring.trm import TRMScorer


def _minmax_normalize(scores: dict[str, float], node_ids: list[str]) -> dict[str, float]:
    """Min-max normalize scores over `node_ids` into [0.0, 1.0]."""
    if not node_ids:
        return {}
    vals = [float(scores.get(nid, 0.0)) for nid in node_ids]
    lo = min(vals)
    hi = max(vals)
    span = hi - lo
    if span <= 1e-12:
        return {nid: 0.0 for nid in node_ids}
    return {nid: (float(scores.get(nid, 0.0)) - lo) / span for nid in node_ids}


class HybridScorer:
    """Blends min-max normalized DiffusionScorer and TRMScorer probability masks."""

    backend_name = "hybrid"

    def __init__(
        self,
        *,
        model_path: Path | str | None = None,
        diffusion_weight: float = 0.6,
        trm_weight: float = 0.4,
        diffusion: DiffusionScorer | None = None,
        trm: TRMScorer | None = None,
    ) -> None:
        self.diffusion_weight = float(diffusion_weight)
        self.trm_weight = float(trm_weight)
        self._diffusion = diffusion if diffusion is not None else DiffusionScorer()
        self._trm = (
            trm if trm is not None else TRMScorer(model_path=model_path, fallback=self._diffusion)
        )

    def is_available(self) -> bool:
        """Return True when the underlying TRMScorer backend is available."""
        return self._trm.is_available()

    def score(
        self,
        subgraph: LocalNeighborhoodMatrix,
        anchor_scores: Any,
        steps: int = 6,
    ) -> NodeProbabilityMask:
        t0 = time.perf_counter_ns()
        node_ids = subgraph.node_ids
        clamped_steps = max(1, min(int(steps), 16))
        if not node_ids:
            return NodeProbabilityMask(
                scores={},
                backend=self.backend_name,
                steps=clamped_steps,
                latency_ms=0.0,
            )

        diff_mask = self._diffusion.score(subgraph, anchor_scores, steps=clamped_steps)
        if not self._trm.is_available():
            return diff_mask

        trm_mask = self._trm.score(subgraph, anchor_scores, steps=clamped_steps)
        if trm_mask.backend != self._trm.backend_name:
            return diff_mask

        diff_norm = _minmax_normalize(diff_mask.scores, node_ids)
        trm_norm = _minmax_normalize(trm_mask.scores, node_ids)

        dw = self.diffusion_weight
        tw = self.trm_weight
        blended = {
            nid: dw * diff_norm[nid] + tw * trm_norm[nid]
            for nid in node_ids
        }

        latency_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
        return NodeProbabilityMask(
            scores=blended,
            backend=self.backend_name,
            steps=clamped_steps,
            latency_ms=round(latency_ms, 3),
        )
