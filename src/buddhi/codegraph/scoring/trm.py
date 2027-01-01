"""Tiny Recursive Model (ONNX) subgraph relevance scorer backend."""

from __future__ import annotations

import importlib.resources as importlib_resources
import logging
import math
import time
from pathlib import Path, PurePosixPath
from typing import Any

from buddhi.codegraph.scoring.diffusion import DiffusionScorer
from buddhi.codegraph.scoring.protocol import (
    LocalNeighborhoodMatrix,
    NodeProbabilityMask,
)

logger = logging.getLogger(__name__)

DEFAULT_MODEL_RESOURCE = "buddhi-trm.onnx"
DEFAULT_MODEL_PACKAGE = "buddhi.assets.models"

# Module-level lazy InferenceSession cache: cache_key -> (session, input_names, output_name)
_SESSION_CACHE: dict[str, tuple[Any, list[str], str]] = {}
_WARNED_KEYS: set[str] = set()


def _warn_once(key: str, msg: str) -> None:
    if key not in _WARNED_KEYS:
        _WARNED_KEYS.add(key)
        logger.warning("%s", msg)


def resolve_bundled_model_traversable() -> Any:
    """Return the importlib.resources Traversable for the bundled buddhi-trm.onnx."""
    return importlib_resources.files(DEFAULT_MODEL_PACKAGE).joinpath(DEFAULT_MODEL_RESOURCE)


def _node_line_count(meta: dict[str, Any]) -> int:
    start = int(meta.get("start_line") or 1)
    end = int(meta.get("end_line") or start)
    return max(1, end - start + 1)


def _is_test_node(nid: str, meta: dict[str, Any]) -> float:
    fp = str(meta.get("file_path") or "").lower()
    name = str(meta.get("name") or "").lower()
    return 1.0 if ("test" in fp or "test" in name or "test" in nid.lower()) else 0.0


def _parent_dir(file_path: str) -> str:
    if not file_path:
        return ""
    norm = file_path.replace("\\", "/")
    return str(PurePosixPath(norm).parent)


class TRMScorer:
    """ONNX Runtime backend wrapping the bundled 6-step Tiny Recursive Model."""

    backend_name = "trm_onnx"

    def __init__(
        self,
        *,
        model_path: Path | str | None = None,
        fallback: DiffusionScorer | None = None,
    ) -> None:
        self.model_path = Path(model_path).expanduser().resolve() if model_path is not None else None
        self._fallback = fallback if fallback is not None else DiffusionScorer()

    def _cache_key(self) -> str:
        return str(self.model_path) if self.model_path is not None else "__bundled_buddhi_trm__"

    def _get_session(self) -> tuple[Any, list[str], str] | None:
        key = self._cache_key()
        if key in _SESSION_CACHE:
            return _SESSION_CACHE[key]

        try:
            import onnxruntime as ort  # type: ignore[import-not-found]
        except ImportError:
            _warn_once(
                "missing_onnxruntime",
                "onnxruntime is not installed; falling back to DiffusionScorer.",
            )
            return None

        try:
            if self.model_path is not None:
                if not self.model_path.is_file():
                    raise FileNotFoundError(f"TRM model not found: {self.model_path}")
                session = ort.InferenceSession(
                    str(self.model_path), providers=["CPUExecutionProvider"]
                )
            else:
                traversable = resolve_bundled_model_traversable()
                with importlib_resources.as_file(traversable) as resolved_path:
                    session = ort.InferenceSession(
                        str(resolved_path), providers=["CPUExecutionProvider"]
                    )
            input_names = [inp.name for inp in session.get_inputs()]
            output_names = [out.name for out in session.get_outputs()]
            output_name = output_names[0] if output_names else "prob_mask"
        except Exception as exc:
            _warn_once(
                f"load_failed:{key}",
                f"Failed to load TRM ONNX model ({key}): {exc}; falling back to DiffusionScorer.",
            )
            return None

        entry = (session, input_names, output_name)
        _SESSION_CACHE[key] = entry
        return entry

    def is_available(self) -> bool:
        """Return True if onnxruntime and the target model load cleanly."""
        return self._get_session() is not None

    def score(
        self,
        subgraph: LocalNeighborhoodMatrix,
        anchor_scores: Any,
        steps: int = 6,
    ) -> NodeProbabilityMask:
        t0 = time.perf_counter_ns()
        node_ids = subgraph.node_ids
        n = len(node_ids)
        clamped_steps = max(1, int(steps))
        if n == 0:
            return NodeProbabilityMask(
                scores={},
                backend=self.backend_name,
                steps=clamped_steps,
                latency_ms=0.0,
            )

        session_info = self._get_session()
        if session_info is None:
            return self._fallback.score(subgraph, anchor_scores, steps=clamped_steps)

        try:
            import numpy as np  # type: ignore[import-not-found]
        except ImportError:
            _warn_once(
                "missing_numpy",
                "numpy is not installed; falling back to DiffusionScorer.",
            )
            return self._fallback.score(subgraph, anchor_scores, steps=clamped_steps)

        session, input_names, output_name = session_info
        try:
            raw_adj = np.asarray(subgraph.adj_matrix, dtype=np.float32)
            if raw_adj.shape != (n, n):
                raw_adj = np.zeros((n, n), dtype=np.float32)

            # Raw degrees before self-loops & normalization
            off_diag = raw_adj.copy()
            np.fill_diagonal(off_diag, 0.0)
            out_deg = (off_diag > 0).sum(axis=1).astype(np.float32)
            in_deg = (off_diag > 0).sum(axis=0).astype(np.float32)
            total_deg = in_deg + out_deg

            # Row-normalized adjacency with 0.5 * I self-loops
            adj_with_self = raw_adj + 0.5 * np.eye(n, dtype=np.float32)
            row_sums = adj_with_self.sum(axis=1, keepdims=True)
            adj_norm = np.divide(
                adj_with_self,
                np.where(row_sums > 0.0, row_sums, 1.0),
            ).astype(np.float32)

            # Normalize anchor_scores to [0, 1] with shape (N, 1)
            anc = np.asarray(anchor_scores, dtype=np.float32).reshape(-1)
            if anc.shape[0] < n:
                padded = np.zeros(n, dtype=np.float32)
                padded[: anc.shape[0]] = anc
                anc = padded
            elif anc.shape[0] > n:
                anc = anc[:n]
            anc = np.maximum(anc, 0.0)
            anc_max = float(anc.max()) if n > 0 else 0.0
            if anc_max > 0.0:
                anc = anc / anc_max
            anchor_col = anc.reshape(n, 1).astype(np.float32)

            # Determine top anchor's directory for same_dir_as_top_anchor feature
            top_idx = int(np.argmax(anc)) if n > 0 else 0
            top_meta = subgraph.node_meta.get(node_ids[top_idx], {})
            top_dir = _parent_dir(str(top_meta.get("file_path") or ""))

            # 6 aligned node features:
            # [min(deg/20, 1), min(in_deg/10, 1), min(out_deg/10, 1),
            #  min(log1p(lines)/8, 1), is_test, same_dir_as_top_anchor]
            node_feats = np.zeros((n, 6), dtype=np.float32)
            for i, nid in enumerate(node_ids):
                meta = subgraph.node_meta.get(nid, {})
                lines = _node_line_count(meta)
                fp = str(meta.get("file_path") or "")
                same_dir = 1.0 if (top_dir and _parent_dir(fp) == top_dir) else 0.0
                node_feats[i, 0] = min(float(total_deg[i]) / 20.0, 1.0)
                node_feats[i, 1] = min(float(in_deg[i]) / 10.0, 1.0)
                node_feats[i, 2] = min(float(out_deg[i]) / 10.0, 1.0)
                node_feats[i, 3] = min(math.log1p(lines) / 8.0, 1.0)
                node_feats[i, 4] = _is_test_node(nid, meta)
                node_feats[i, 5] = same_dir

            feed_candidates = {
                "adj": adj_norm,
                "node_feats": node_feats,
                "anchor_scores": anchor_col,
            }
            if input_names and all(name in feed_candidates for name in input_names):
                feeds = {name: feed_candidates[name] for name in input_names}
            else:
                feeds = feed_candidates

            outputs = session.run([output_name], feeds)
            probs = np.asarray(outputs[0], dtype=np.float32).reshape(-1)
            probs = np.nan_to_num(probs, nan=0.0, posinf=1.0, neginf=0.0)
            probs = np.clip(probs, 0.0, 1.0)
            score_map = {node_ids[i]: float(probs[i]) for i in range(n)}
        except Exception as exc:
            _warn_once(
                f"infer_failed:{self._cache_key()}",
                f"TRM ONNX inference failed: {exc}; falling back to DiffusionScorer.",
            )
            return self._fallback.score(subgraph, anchor_scores, steps=clamped_steps)

        latency_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
        return NodeProbabilityMask(
            scores=score_map,
            backend=self.backend_name,
            steps=6,
            latency_ms=round(latency_ms, 3),
        )
