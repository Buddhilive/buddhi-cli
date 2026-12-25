"""Louvain community detection over the code graph via `igraph` (REQ-2.4)."""

from __future__ import annotations

from collections import Counter, defaultdict

import igraph as ig

from buddhi.codegraph.models import CommunityInfo, ExtractedEdge, ExtractedNode

_SKIP_NODE_KINDS: frozenset[str] = frozenset({"project", "folder", "package"})
_STRUCTURAL_SKIP_EDGES: frozenset[str] = frozenset({"member_of"})


def compute_louvain_communities(
    nodes: list[ExtractedNode],
    edges: list[ExtractedEdge],
) -> tuple[list[CommunityInfo], list[ExtractedEdge]]:
    """Run Louvain (`community_multilevel`), assign `community_id`, emit `member_of` edges."""
    active_nodes = [n for n in nodes if n.kind not in _SKIP_NODE_KINDS]
    if len(active_nodes) < 2:
        return [], []

    id_to_idx: dict[str, int] = {n.id: i for i, n in enumerate(active_nodes)}
    edge_weights: dict[tuple[int, int], float] = {}

    for e in edges:
        if e.kind in _STRUCTURAL_SKIP_EDGES:
            continue
        u = id_to_idx.get(e.source_id)
        v = id_to_idx.get(e.target_id)
        if u is None or v is None or u == v:
            continue
        key = (u, v) if u < v else (v, u)
        weight = max(0.1, float(e.confidence_score))
        edge_weights[key] = edge_weights.get(key, 0.0) + weight

    if not edge_weights:
        return [], []

    g = ig.Graph(n=len(active_nodes), directed=False)
    e_list = list(edge_weights.keys())
    g.add_edges(e_list)
    g.es["weight"] = [edge_weights[k] for k in e_list]

    partition = g.community_multilevel(weights="weight")
    membership: list[int] = list(partition.membership)

    members_by_comm: dict[int, list[int]] = defaultdict(list)
    for idx, cid in enumerate(membership):
        members_by_comm[cid].append(idx)
        active_nodes[idx].community_id = cid

    degrees = g.degree()
    communities: list[CommunityInfo] = []
    member_edges: list[ExtractedEdge] = []

    for cid, idxs in sorted(members_by_comm.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        member_set = set(idxs)
        internal_w = 0.0
        total_w = 0.0
        for (u, v), w in edge_weights.items():
            in_u = u in member_set
            in_v = v in member_set
            if in_u or in_v:
                total_w += w
                if in_u and in_v:
                    internal_w += w
        cohesion = round(internal_w / total_w, 3) if total_w > 0 else 0.0

        hub_idx = max(idxs, key=lambda i: (degrees[i], -i))
        hub_node = active_nodes[hub_idx]

        dir_counts: Counter[str] = Counter()
        file_counts: Counter[str] = Counter()
        for i in idxs:
            fp = active_nodes[i].file_path
            if fp:
                file_counts[fp] += 1
                parent = fp.rsplit("/", 1)[0] if "/" in fp else fp
                dir_counts[parent] += 1

        top_files = [fp for fp, _ in file_counts.most_common(5)]
        label = dir_counts.most_common(1)[0][0] if dir_counts else hub_node.name
        communities.append(
            CommunityInfo(
                id=cid,
                label=label,
                node_count=len(idxs),
                cohesion=cohesion,
                hub_node_id=hub_node.id,
                top_files=top_files,
            )
        )
        comm_node_id = f"community:{cid}"
        for i in idxs:
            member_edges.append(
                ExtractedEdge(
                    source_id=active_nodes[i].id,
                    target_id=comm_node_id,
                    kind="member_of",
                    context=label,
                    confidence="INFERRED",
                    confidence_score=1.0,
                    resolved=True,
                )
            )

    return communities, member_edges
