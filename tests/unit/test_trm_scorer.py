"""Unit tests for TRMScorer ONNX backend and graceful DiffusionScorer fallback."""

from __future__ import annotations

import logging
import math
from pathlib import Path

import pytest

from buddhi.codegraph.scoring import (
    DiffusionScorer,
    LocalNeighborhoodMatrix,
    TRMScorer,
    get_scorer,
)
from buddhi.codegraph.scoring.trm import _WARNED_KEYS, resolve_bundled_model_traversable

ort = pytest.importorskip("onnxruntime")
np = pytest.importorskip("numpy")


def _make_synthetic_subgraph(n: int) -> tuple[LocalNeighborhoodMatrix, list[float]]:
    node_ids = [f"fn:src/pkg/mod_{i % 3}.py:func_{i}" for i in range(n)]
    adj = np.zeros((n, n), dtype=np.float32)
    for i in range(n - 1):
        adj[i, i + 1] = 1.0
        if i + 2 < n:
            adj[i + 2, i] = 0.6
    edge_types = (adj > 0).astype(np.int32)
    comms = np.array([i % 3 for i in range(n)], dtype=np.int64)
    feats = np.zeros((n, 3), dtype=np.float32)
    node_meta = {
        nid: {
            "id": nid,
            "file_path": f"src/pkg/mod_{i % 3}.py" if i % 5 != 0 else f"tests/test_mod_{i}.py",
            "name": f"func_{i}",
            "start_line": 1,
            "end_line": 10 + (i % 40),
        }
        for i, nid in enumerate(node_ids)
    }
    anchors = [1.0 if i == 0 else (0.5 if i == 1 else 0.0) for i in range(n)]
    sub = LocalNeighborhoodMatrix(
        node_ids=node_ids,
        adj_matrix=adj,
        edge_type_matrix=edge_types,
        community_ids=comms,
        node_features=feats,
        node_meta=node_meta,
    )
    return sub, anchors


def test_bundled_model_resource_exists() -> None:
    trav = resolve_bundled_model_traversable()
    assert trav.read_bytes()[:2] != b""


@pytest.mark.parametrize("n", [5, 32, 128])
def test_trm_scorer_dynamic_graph_sizes(n: int) -> None:
    sub, anchors = _make_synthetic_subgraph(n)
    scorer = TRMScorer()
    mask = scorer.score(sub, anchors, steps=6)

    assert mask.backend == "trm_onnx"
    assert mask.steps == 6
    assert mask.latency_ms >= 0.0
    assert len(mask.scores) == n
    for nid, prob in mask.scores.items():
        assert nid in sub.node_ids
        assert math.isfinite(prob)
        assert 0.0 <= prob <= 1.0


def test_trm_scorer_fallback_on_invalid_model_path(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    bad_path = tmp_path / "does-not-exist.onnx"
    _WARNED_KEYS.discard(f"load_failed:{bad_path.resolve()}")
    sub, anchors = _make_synthetic_subgraph(8)
    scorer = TRMScorer(model_path=bad_path)

    with caplog.at_level(logging.WARNING, logger="buddhi.codegraph.scoring.trm"):
        mask1 = scorer.score(sub, anchors)
        mask2 = scorer.score(sub, anchors)

    assert mask1.backend == "diffusion"
    assert mask2.backend == "diffusion"
    assert len(mask1.scores) == 8
    warnings = [r for r in caplog.records if "Failed to load TRM ONNX model" in r.message]
    assert len(warnings) == 1


def test_get_scorer_factory() -> None:
    assert isinstance(get_scorer("diffusion"), DiffusionScorer)
    auto_scorer = get_scorer("auto")
    assert isinstance(auto_scorer, TRMScorer)
    trm_scorer = get_scorer("trm")
    assert isinstance(trm_scorer, TRMScorer)
    with pytest.raises(ValueError):
        get_scorer("unknown_backend")
