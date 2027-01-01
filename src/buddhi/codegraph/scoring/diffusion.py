"""Query-conditioned Personalized PageRank (DiffusionScorer) backend."""

from __future__ import annotations

import time
from typing import Any

from buddhi.codegraph.scoring.protocol import (
    LocalNeighborhoodMatrix,
    NodeProbabilityMask,
)

try:
    import numpy as np  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - pure-Python fallback when numpy is absent
    np = None  # type: ignore[assignment]


class DiffusionScorer:
    """Deterministic 4-8 step Personalized PageRank with Leiden community boost."""

    backend_name = "diffusion"

    def __init__(self, *, alpha: float = 0.85, community_boost: float = 0.15) -> None:
        self.alpha = float(alpha)
        self.community_boost = float(community_boost)

    def score(
        self,
        subgraph: LocalNeighborhoodMatrix,
        anchor_scores: Any,
        steps: int = 6,
    ) -> NodeProbabilityMask:
        t0 = time.perf_counter_ns()
        node_ids = subgraph.node_ids
        n = len(node_ids)
        clamped_steps = max(1, min(int(steps), 16))
        if n == 0:
            return NodeProbabilityMask(
                scores={},
                backend=self.backend_name,
                steps=clamped_steps,
                latency_ms=0.0,
            )

        if np is not None:
            scores_vec = self._score_numpy(subgraph, anchor_scores, clamped_steps)
            score_map = {node_ids[i]: float(scores_vec[i]) for i in range(n)}
        else:
            score_list = self._score_python(subgraph, anchor_scores, clamped_steps)
            score_map = {node_ids[i]: float(score_list[i]) for i in range(n)}

        latency_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
        return NodeProbabilityMask(
            scores=score_map,
            backend=self.backend_name,
            steps=clamped_steps,
            latency_ms=round(latency_ms, 3),
        )

    def _score_numpy(
        self,
        subgraph: LocalNeighborhoodMatrix,
        anchor_scores: Any,
        steps: int,
    ) -> Any:
        n = len(subgraph.node_ids)
        adj = np.asarray(subgraph.adj_matrix, dtype=np.float64)
        p0 = np.asarray(anchor_scores, dtype=np.float64).reshape(-1)
        if p0.shape[0] != n:
            p0 = np.ones(n, dtype=np.float64)
        p0 = np.maximum(p0, 0.0)
        s0 = float(p0.sum())
        p0 = (p0 / s0) if s0 > 0 else np.full(n, 1.0 / n, dtype=np.float64)

        # Make adjacency symmetric-blended and row-stochastic -> transition matrix W
        sym = adj + 0.5 * adj.T
        row_sums = sym.sum(axis=1, keepdims=True)
        w = np.divide(sym, np.where(row_sums > 0, row_sums, 1.0))

        p = p0.copy()
        a = self.alpha
        for _ in range(steps):
            p = (1.0 - a) * p0 + a * (w.T @ p)

        # Leiden community boost for nodes sharing community_id with top lexical anchors
        comms = np.asarray(subgraph.community_ids, dtype=np.int64)
        top_k = min(3, n)
        top_idx = np.argsort(p0)[::-1][:top_k]
        top_comms = {int(comms[i]) for i in top_idx if int(comms[i]) >= 0 and p0[i] > 0}
        if top_comms and self.community_boost > 0:
            mask = np.isin(comms, list(top_comms))
            p = np.where(mask, p * (1.0 + self.community_boost), p)

        total = float(p.sum())
        if total > 0:
            p = p / total
        return p

    def _score_python(
        self,
        subgraph: LocalNeighborhoodMatrix,
        anchor_scores: Any,
        steps: int,
    ) -> list[float]:
        n = len(subgraph.node_ids)
        adj = subgraph.adj_matrix
        p0 = [max(0.0, float(x)) for x in list(anchor_scores)[:n]]
        if len(p0) < n:
            p0.extend([0.0] * (n - len(p0)))
        s0 = sum(p0)
        p0 = [x / s0 for x in p0] if s0 > 0 else [1.0 / n] * n

        # Build row-normalized transition matrix W
        w_t: list[list[tuple[int, float]]] = [[] for _ in range(n)]
        for i in range(n):
            row = adj[i]
            weights = [float(row[j]) + 0.5 * float(adj[j][i]) for j in range(n)]
            rsum = sum(weights)
            if rsum > 0:
                inv = 1.0 / rsum
                for j, wt in enumerate(weights):
                    if wt > 0:
                        w_t[j].append((i, wt * inv))

        p = list(p0)
        a = self.alpha
        one_minus_a = 1.0 - a
        for _ in range(steps):
            nxt = [one_minus_a * p0[j] for j in range(n)]
            for j in range(n):
                acc = 0.0
                for i, w_ij in w_t[j]:
                    acc += w_ij * p[i]
                nxt[j] += a * acc
            p = nxt

        # Community boost
        comms = [int(c) for c in list(subgraph.community_ids)]
        ranked = sorted(range(n), key=lambda idx: p0[idx], reverse=True)[: min(3, n)]
        top_comms = {comms[i] for i in ranked if i < len(comms) and comms[i] >= 0 and p0[i] > 0}
        if top_comms and self.community_boost > 0:
            p = [
                val * (1.0 + self.community_boost)
                if (i < len(comms) and comms[i] in top_comms)
                else val
                for i, val in enumerate(p)
            ]

        total = sum(p)
        return [val / total for val in p] if total > 0 else [1.0 / n] * n
