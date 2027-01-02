"""Unit tests for TRMScorer ONNX backend and graceful DiffusionScorer fallback."""

from __future__ import annotations

import logging
import math
from pathlib import Path

import pytest

from buddhi.codegraph.scoring import (
    BudgetedSlicePacker,
    DiffusionScorer,
    HybridScorer,
    LocalNeighborhoodMatrix,
    NodeProbabilityMask,
    TRMScorer,
    get_scorer,
)
from buddhi.codegraph.scoring.hybrid import _minmax_normalize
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
    assert isinstance(auto_scorer, HybridScorer)
    hybrid_scorer = get_scorer("hybrid")
    assert isinstance(hybrid_scorer, HybridScorer)
    trm_scorer = get_scorer("trm")
    assert isinstance(trm_scorer, TRMScorer)
    with pytest.raises(ValueError):
        get_scorer("unknown_backend")


def test_hybrid_scorer_blends_minmax_normalized_masks() -> None:
    sub, anchors = _make_synthetic_subgraph(8)
    scorer = HybridScorer()
    mask = scorer.score(sub, anchors, steps=6)

    assert mask.backend == "hybrid"
    assert mask.steps == 6
    assert len(mask.scores) == 8

    diff_scores = DiffusionScorer().score(sub, anchors, steps=6).scores
    trm_scores = TRMScorer().score(sub, anchors, steps=6).scores
    diff_norm = _minmax_normalize(diff_scores, sub.node_ids)
    trm_norm = _minmax_normalize(trm_scores, sub.node_ids)
    for nid in sub.node_ids:
        expected = 0.6 * diff_norm[nid] + 0.4 * trm_norm[nid]
        assert mask.scores[nid] == pytest.approx(expected, abs=1e-6)


def test_hybrid_scorer_fallback_when_trm_unavailable(tmp_path: Path) -> None:
    bad_path = tmp_path / "missing-trm.onnx"
    _WARNED_KEYS.discard(f"load_failed:{bad_path.resolve()}")
    sub, anchors = _make_synthetic_subgraph(6)
    scorer = HybridScorer(model_path=bad_path)

    assert not scorer.is_available()
    mask = scorer.score(sub, anchors, steps=6)
    assert mask.backend == "diffusion"
    assert len(mask.scores) == 6


def test_packer_probability_cutoff_and_min_nodes_floor() -> None:
    node_meta = {
        f"fn:src/a.py:f{i}": {
            "id": f"fn:src/a.py:f{i}",
            "kind": "function",
            "name": f"f{i}",
            "file_path": "src/a.py",
            "start_line": i * 5 + 1,
            "end_line": i * 5 + 3,
            "signature": f"def f{i}():",
        }
        for i in range(6)
    }
    packer = BudgetedSlicePacker()

    # Cutoff drops low-score tail below max(0.05, top_score * 0.10) = 0.10
    mask_cutoff = NodeProbabilityMask(
        scores={
            "fn:src/a.py:f0": 1.00,
            "fn:src/a.py:f1": 0.50,
            "fn:src/a.py:f2": 0.20,
            "fn:src/a.py:f3": 0.15,
            "fn:src/a.py:f4": 0.09,
            "fn:src/a.py:f5": 0.02,
        },
        backend="hybrid",
        steps=6,
        latency_ms=1.0,
    )
    packed = packer.pack(mask_cutoff, node_meta, [], max_tokens=4000)
    assert packed["selected_nodes"] == [
        "fn:src/a.py:f0",
        "fn:src/a.py:f1",
        "fn:src/a.py:f2",
        "fn:src/a.py:f3",
    ]

    # Safety floor keeps at least min_nodes=3 even when scores fall below cutoff
    mask_floor = NodeProbabilityMask(
        scores={
            "fn:src/a.py:f0": 0.04,
            "fn:src/a.py:f1": 0.03,
            "fn:src/a.py:f2": 0.02,
            "fn:src/a.py:f3": 0.01,
            "fn:src/a.py:f4": 0.005,
        },
        backend="hybrid",
        steps=6,
        latency_ms=1.0,
    )
    packed_floor = packer.pack(mask_floor, node_meta, [], max_tokens=4000, min_nodes=3)
    assert packed_floor["selected_nodes"] == [
        "fn:src/a.py:f0",
        "fn:src/a.py:f1",
        "fn:src/a.py:f2",
    ]
