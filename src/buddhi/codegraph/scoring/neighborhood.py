"""Local neighborhood builder & query pipeline for SubgraphScorer backends."""

from __future__ import annotations

import time
from collections import deque
from pathlib import Path
from typing import Any

from buddhi.codegraph.scoring.diffusion import DiffusionScorer
from buddhi.codegraph.scoring.packer import BudgetedSlicePacker
from buddhi.codegraph.scoring.protocol import (
    EDGE_KIND_WEIGHTS,
    NODE_KIND_IDS,
    LocalNeighborhoodMatrix,
    SubgraphScorer,
)
from buddhi.codegraph.store import CodeGraphStore

try:
    import numpy as np  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]


def build_local_neighborhood(
    store: CodeGraphStore,
    query: str,
    *,
    max_nodes: int = 256,
    anchor_limit: int = 16,
    hops: int = 2,
) -> tuple[LocalNeighborhoodMatrix, list[float], list[str]]:
    """Expand FTS5 lexical anchors into a bounded LocalNeighborhoodMatrix (N <= max_nodes)."""
    anchors = store.search_fts(query, limit=anchor_limit)
    if not anchors:
        # Fallback: highest-degree nodes as seed context
        anchors = store.god_nodes(top_n=min(8, anchor_limit))

    anchor_ids: list[str] = []
    anchor_weights: dict[str, float] = {}
    for rank, row in enumerate(anchors):
        nid = str(row["id"])
        if nid not in anchor_weights:
            anchor_ids.append(nid)
            # Reciprocal rank weighting for lexical anchors
            anchor_weights[nid] = 1.0 / (1.0 + 0.35 * rank)

    if not anchor_ids:
        empty_adj: Any = np.zeros((0, 0), dtype=np.float32) if np is not None else []
        empty_et: Any = np.zeros((0, 0), dtype=np.int32) if np is not None else []
        empty_cm: Any = np.zeros((0,), dtype=np.int64) if np is not None else []
        empty_ft: Any = np.zeros((0, 3), dtype=np.float32) if np is not None else []
        return (
            LocalNeighborhoodMatrix(
                node_ids=[],
                adj_matrix=empty_adj,
                edge_type_matrix=empty_et,
                community_ids=empty_cm,
                node_features=empty_ft,
                node_meta={},
                edges=[],
            ),
            [],
            [],
        )

    # Bounded BFS expansion up to `max_nodes`
    visited: dict[str, int] = {}
    node_ids: list[str] = []
    for nid in anchor_ids:
        if len(node_ids) >= max_nodes:
            break
        visited[nid] = len(node_ids)
        node_ids.append(nid)

    frontier = list(node_ids)
    collected_edges: list[dict[str, Any]] = []
    edge_kind_to_id = {k: i + 1 for i, k in enumerate(sorted(EDGE_KIND_WEIGHTS.keys()))}

    for _ in range(max(1, hops)):
        if not frontier or len(node_ids) >= max_nodes:
            break
        edges = store.get_neighbors(frontier, direction="both", limit=min(400, max_nodes * 3))
        next_frontier: list[str] = []
        for e in edges:
            src = str(e["source_id"])
            tgt = str(e["target_id"])
            if src.startswith(("project:", "folder:")) or tgt.startswith(("project:", "folder:")):
                continue
            collected_edges.append(e)
            for cand in (src, tgt):
                if cand not in visited and len(node_ids) < max_nodes:
                    visited[cand] = len(node_ids)
                    node_ids.append(cand)
                    next_frontier.append(cand)
        frontier = next_frontier

    n = len(node_ids)
    node_meta = store.get_nodes_by_ids(node_ids)

    # Build adjacency, edge_type, community, and feature matrices
    degrees = [0.0] * n
    if np is not None:
        adj: Any = np.zeros((n, n), dtype=np.float32)
        et_mat: Any = np.zeros((n, n), dtype=np.int32)
    else:
        adj = [[0.0] * n for _ in range(n)]
        et_mat = [[0] * n for _ in range(n)]

    for e in collected_edges:
        src = str(e["source_id"])
        tgt = str(e["target_id"])
        i = visited.get(src)
        j = visited.get(tgt)
        if i is None or j is None:
            continue
        kind = str(e.get("kind") or "")
        wt = EDGE_KIND_WEIGHTS.get(kind, 0.4) * float(e.get("confidence_score") or 1.0)
        if wt > adj[i][j]:
            adj[i][j] = wt
            et_mat[i][j] = edge_kind_to_id.get(kind, 0)
        degrees[i] += 1.0
        degrees[j] += 1.0

    comms_list: list[int] = []
    feats_list: list[list[float]] = []
    anchor_vec: list[float] = []
    for idx, nid in enumerate(node_ids):
        meta = node_meta.get(nid, {})
        cid = meta.get("community_id")
        comms_list.append(int(cid) if cid is not None else -1)
        start = int(meta.get("start_line") or 1)
        end = int(meta.get("end_line") or start)
        est_tok = float(max(1, (end - start + 1) * 10))
        kind_id = float(NODE_KIND_IDS.get(str(meta.get("kind") or ""), 0))
        feats_list.append([degrees[idx], est_tok, kind_id])
        anchor_vec.append(anchor_weights.get(nid, 0.0))

    if np is not None:
        comms: Any = np.asarray(comms_list, dtype=np.int64)
        feats: Any = np.asarray(feats_list, dtype=np.float32)
    else:
        comms = comms_list
        feats = feats_list

    matrix = LocalNeighborhoodMatrix(
        node_ids=node_ids,
        adj_matrix=adj,
        edge_type_matrix=et_mat,
        community_ids=comms,
        node_features=feats,
        node_meta=node_meta,
        edges=collected_edges,
    )
    return matrix, anchor_vec, anchor_ids


def get_scored_context(
    store: CodeGraphStore,
    query: str,
    *,
    repo_root: Path | None = None,
    max_tokens: int = 4000,
    steps: int = 6,
    scorer: SubgraphScorer | None = None,
    max_nodes: int = 256,
) -> dict[str, Any]:
    """Run lexical anchor expansion -> SubgraphScorer -> BudgetedSlicePacker."""
    t0 = time.perf_counter_ns()
    active_scorer = scorer if scorer is not None else DiffusionScorer()
    subgraph, anchor_vec, anchor_ids = build_local_neighborhood(
        store, query, max_nodes=max_nodes
    )
    mask = active_scorer.score(subgraph, anchor_vec, steps=steps)
    packer = BudgetedSlicePacker(repo_root=repo_root)
    packed = packer.pack(mask, subgraph.node_meta, subgraph.edges, max_tokens=max_tokens)
    total_ms = (time.perf_counter_ns() - t0) / 1_000_000.0

    # Derive top community IDs among selected nodes for metrics tracking
    comm_counts: dict[int, int] = {}
    for nid in packed["selected_nodes"]:
        meta = subgraph.node_meta.get(nid)
        if meta and meta.get("community_id") is not None:
            cid = int(meta["community_id"])
            comm_counts[cid] = comm_counts.get(cid, 0) + 1
    top_comm_ids = [c for c, _ in sorted(comm_counts.items(), key=lambda kv: kv[1], reverse=True)[:3]]

    packed.update(
        {
            "query": query,
            "anchor_ids": anchor_ids,
            "neighborhood_size": len(subgraph.node_ids),
            "latency_ms": round(total_ms, 3),
            "community_ids": top_comm_ids,
        }
    )
    return packed


def shortest_path_between(
    store: CodeGraphStore,
    src_symbol: str,
    dst_symbol: str,
    *,
    max_depth: int = 6,
) -> dict[str, Any]:
    """BFS shortest dependency path between two symbols."""
    src_node = store.find_symbol(src_symbol)
    dst_node = store.find_symbol(dst_symbol)
    if src_node is None:
        return {"error": f"Source symbol not found: {src_symbol}"}
    if dst_node is None:
        return {"error": f"Target symbol not found: {dst_symbol}"}
    src_id = str(src_node["id"])
    dst_id = str(dst_node["id"])
    if src_id == dst_id:
        return {"found": True, "length": 0, "path": [src_id], "edges": []}

    queue: deque[tuple[str, list[str], list[dict[str, Any]]]] = deque([(src_id, [src_id], [])])
    visited = {src_id}
    while queue:
        cur, path, edge_path = queue.popleft()
        if len(edge_path) >= max_depth:
            continue
        neighbors = store.get_neighbors([cur], direction="both", limit=100)
        for e in neighbors:
            s = str(e["source_id"])
            t = str(e["target_id"])
            nxt = t if s == cur else s
            if nxt in visited or nxt.startswith(("project:", "folder:")):
                continue
            new_path = [*path, nxt]
            new_edges = [*edge_path, {"src": s, "dst": t, "kind": e["kind"]}]
            if nxt == dst_id:
                return {
                    "found": True,
                    "length": len(new_edges),
                    "path": new_path,
                    "edges": new_edges,
                }
            visited.add(nxt)
            queue.append((nxt, new_path, new_edges))
    return {"found": False, "src": src_id, "dst": dst_id, "max_depth": max_depth}
