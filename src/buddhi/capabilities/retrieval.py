"""Two-phase capability retrieval: Phase 1 (wRRF + ISO + DTDR + gating) & Phase 2 (BFS)."""

from __future__ import annotations

import time
from collections import deque
from typing import Any

from buddhi.capabilities.embeddings import EmbeddingProvider, cosine_similarity
from buddhi.capabilities.gating import evaluate_state_gate
from buddhi.capabilities.store import CapabilityStore
from buddhi.core.config import (
    DEFAULT_DISCOVERY_BUDGET,
    DEFAULT_DISCOVERY_TOP_K,
    DEFAULT_DTDR_DECAY,
    DEFAULT_LOAD_BUDGET,
    DEFAULT_WRRF_K,
    MAX_TRAVERSAL_DEPTH,
)
from buddhi.core.models import (
    MANDATORY_RELATIONS,
    OPTIONAL_HINT_RELATIONS,
    CapabilityNode,
    DiscoveryHit,
    ExecutionState,
    LoadedCapability,
    SubgraphBundle,
)
from buddhi.core.tokens import estimate_tokens, truncate_to_tokens

# Type-specific wRRF weights: (w_lex, w_iso, w_graph)
TYPE_WRRF_WEIGHTS: dict[str, tuple[float, float, float]] = {
    "skill": (0.45, 0.35, 0.20),
    "rule": (0.25, 0.25, 0.50),
    "workflow": (0.35, 0.30, 0.35),
    "agent": (0.35, 0.35, 0.30),
    "tool": (0.40, 0.35, 0.25),
    "template": (0.30, 0.20, 0.50),
}

DTDR_RELATION_WEIGHTS: dict[str, float] = {
    "transitions_to": 1.0,
    "requires_skill": 0.9,
    "requires_agent": 0.9,
    "applies_rule": 0.85,
    "invokes_tool": 0.7,
    "belongs_to_workflow": 0.6,
    "optional_skill": 0.5,
}


def _compute_dtdr_scores(
    store: CapabilityStore,
    state: ExecutionState,
    candidate_ids: set[str],
    decay: float = DEFAULT_DTDR_DECAY,
) -> dict[str, float]:
    """Score candidates by 1–2 hop outgoing edges from recency-ordered `state.loaded_ids`."""
    if not state.loaded_ids:
        return {}
    scores: dict[str, float] = {}
    hop1_frontier: dict[str, float] = {}

    edges_hop1 = store.get_outgoing_edges(state.loaded_ids)
    recency_map = {cid: decay**idx for idx, cid in enumerate(state.loaded_ids)}

    for edge in edges_hop1:
        rel_w = DTDR_RELATION_WEIGHTS.get(edge.relation)
        if rel_w is None:
            continue
        boost = recency_map.get(edge.source_id, 0.0) * rel_w * edge.weight
        if boost <= 0:
            continue
        if edge.target_id in candidate_ids:
            scores[edge.target_id] = scores.get(edge.target_id, 0.0) + boost
        if boost > hop1_frontier.get(edge.target_id, 0.0):
            hop1_frontier[edge.target_id] = boost

    if hop1_frontier:
        edges_hop2 = store.get_outgoing_edges(hop1_frontier.keys())
        for edge in edges_hop2:
            if edge.target_id not in candidate_ids:
                continue
            rel_w = DTDR_RELATION_WEIGHTS.get(edge.relation)
            if rel_w is None:
                continue
            boost = hop1_frontier[edge.source_id] * 0.5 * rel_w * edge.weight
            scores[edge.target_id] = scores.get(edge.target_id, 0.0) + boost

    return scores


def _ranks_from_scores(score_map: dict[str, float]) -> dict[str, int]:
    ordered = sorted(score_map.items(), key=lambda kv: (-kv[1], kv[0]))
    return {cid: rank for rank, (cid, _) in enumerate(ordered, start=1)}


class CapabilityRetriever:
    """Executes Phase 1 discovery and Phase 2 bounded subgraph loading."""

    def __init__(
        self,
        store: CapabilityStore,
        *,
        embedding_provider: EmbeddingProvider | None = None,
        wrrf_k: int = DEFAULT_WRRF_K,
    ) -> None:
        self.store = store
        self.embedding_provider = embedding_provider
        self.wrrf_k = wrrf_k

    def discover(
        self,
        intent: str,
        *,
        repo_scope: str | None = None,
        types: list[str] | None = None,
        state: ExecutionState | None = None,
        top_k: int = DEFAULT_DISCOVERY_TOP_K,
        token_budget: int = DEFAULT_DISCOVERY_BUDGET,
        strict_gating: bool = True,
        include_gated: bool = False,
    ) -> dict[str, Any]:
        """Phase 1: return compact, state-gated, wRRF-ranked capability summaries."""
        t0 = time.perf_counter_ns()
        active_state = state or ExecutionState()

        visible = self.store.list_effective(repo_scope=repo_scope, types=types, include_body=False)
        gated_out: list[dict[str, str]] = []
        eligible: dict[str, CapabilityNode] = {}
        gate_status_map: dict[str, str] = {}

        for node in visible:
            passed, reason = evaluate_state_gate(node, active_state)
            if passed:
                eligible[node.id] = node
                gate_status_map[node.id] = "pass"
            elif strict_gating:
                if include_gated:
                    gated_out.append({"id": node.id, "reason": reason or "gated"})
            else:
                eligible[node.id] = node
                gate_status_map[node.id] = f"gated:{reason}"

        candidate_ids = set(eligible.keys())
        fallback_note: str | None = None

        # Signal 1: Lexical FTS5 BM25 (lower bm25 score = better match)
        lex_hits = self.store.fts_search(intent, candidate_ids=candidate_ids, limit=100)
        lex_ranks = {cid: rank for rank, (cid, _) in enumerate(lex_hits, start=1)}

        # Signal 2: DTDR graph boost from unfolding ExecutionState
        dtdr_scores = _compute_dtdr_scores(self.store, active_state, candidate_ids)
        last_outcome = active_state.recent_outcomes[-1] if active_state.recent_outcomes else None
        if last_outcome == "error":
            for cid, node in eligible.items():
                if any(tag in {"debug", "verify", "test"} for tag in node.tags):
                    dtdr_scores[cid] = dtdr_scores.get(cid, 0.0) + 0.25
        graph_ranks = _ranks_from_scores(dtdr_scores)

        # Signal 3: Optional LiteRT-LM ISO vector similarity
        iso_ranks: dict[str, int] = {}
        mode = "fts5"
        if self.embedding_provider is not None and intent.strip() and candidate_ids:
            q_vec, err = self.embedding_provider.embed_query(intent)
            if q_vec is None:
                fallback_note = err or "embedding provider unavailable"
            else:
                q_norm = sum(v * v for v in q_vec) ** 0.5
                cached = self.store.get_cached_embeddings(
                    candidate_ids, self.embedding_provider.model
                )
                iso_scores: dict[str, float] = {}
                for cid, node in eligible.items():
                    hit = cached.get(cid)
                    if hit is None or hit[0] != node.content_hash:
                        continue
                    sim = cosine_similarity(q_vec, q_norm, hit[1], hit[2])
                    if sim > 0.0:
                        iso_scores[cid] = sim
                if iso_scores:
                    iso_ranks = _ranks_from_scores(iso_scores)
                    mode = "hybrid"
                else:
                    fallback_note = "no cached embeddings matched active content hashes"

        # Precompute dependency hints & resource counts for eligible nodes
        edges = self.store.get_outgoing_edges(candidate_ids)
        mandatory_map: dict[str, list[str]] = {}
        optional_map: dict[str, list[str]] = {}
        for e in edges:
            if e.relation in MANDATORY_RELATIONS:
                mandatory_map.setdefault(e.source_id, []).append(e.target_id)
            elif e.relation in OPTIONAL_HINT_RELATIONS:
                optional_map.setdefault(e.source_id, []).append(e.target_id)
        res_counts = self.store.get_resource_counts(candidate_ids)

        # Fuse rankings via type-specific wRRF (renormalize over active signals)
        scored_hits: list[DiscoveryHit] = []
        has_iso = mode == "hybrid"
        has_graph = bool(graph_ranks)
        for cid, node in eligible.items():
            r_lex = lex_ranks.get(cid)
            r_iso = iso_ranks.get(cid)
            r_graph = graph_ranks.get(cid)
            if r_lex is None and r_iso is None and r_graph is None:
                continue

            w_lex, w_iso, w_graph = TYPE_WRRF_WEIGHTS.get(node.type, (0.4, 0.3, 0.3))
            if not has_iso:
                w_iso = 0.0
            if not has_graph:
                w_graph = 0.0
            total = w_lex + w_iso + w_graph
            if total > 0.0:
                w_lex /= total
                w_iso /= total
                w_graph /= total

            s_lex = (w_lex / (self.wrrf_k + r_lex)) if r_lex is not None else 0.0
            s_iso = (w_iso / (self.wrrf_k + r_iso)) if r_iso is not None else 0.0
            s_graph = (w_graph / (self.wrrf_k + r_graph)) if r_graph is not None else 0.0
            fused = s_lex + s_iso + s_graph

            scored_hits.append(
                DiscoveryHit(
                    id=cid,
                    type=node.type,
                    name=node.name,
                    scope=node.scope,
                    title=node.title,
                    summary=node.summary,
                    score=fused,
                    signals={"lex": s_lex, "iso": s_iso, "graph": s_graph},
                    est_tokens=node.estimated_tokens,
                    mandatory_deps=sorted(set(mandatory_map.get(cid, []))),
                    optional_deps=sorted(set(optional_map.get(cid, []))),
                    resource_count=res_counts.get(cid, 0),
                    gate_status=gate_status_map[cid],
                )
            )

        scored_hits.sort(key=lambda h: (-h.score, h.id))

        packed: list[dict[str, Any]] = []
        used_tokens = 0
        for hit in scored_hits[: max(1, top_k)]:
            summary_cost = estimate_tokens(
                f"{hit.id} {hit.title} {hit.summary} {' '.join(hit.mandatory_deps)}"
            )
            if packed and used_tokens + summary_cost > token_budget:
                break
            packed.append(hit.to_dict())
            used_tokens += summary_cost

        latency_ms = round((time.perf_counter_ns() - t0) / 1_000_000.0, 2)
        diagnostics: dict[str, Any] = {"mode": mode, "latency_ms": latency_ms}
        if fallback_note:
            diagnostics["fallback_note"] = fallback_note

        result: dict[str, Any] = {"results": packed, "diagnostics": diagnostics}
        if include_gated:
            result["gated_out"] = gated_out
        return result

    def load_subgraph(
        self,
        ids: list[str],
        *,
        max_depth: int = 2,
        token_budget: int = DEFAULT_LOAD_BUDGET,
        include_optional: bool = False,
        include_resources: bool = False,
    ) -> SubgraphBundle:
        """Phase 2: bounded cycle-safe BFS loading mandatory dependencies within token budget."""
        depth_cap = max(0, min(int(max_depth), MAX_TRAVERSAL_DEPTH))
        budget_cap = max(1, int(token_budget))

        # (node_id, priority_tier, hop_distance, via_weight)
        selected: dict[str, tuple[int, int, float]] = {}
        queue: deque[tuple[str, int, int]] = deque()
        for seed_id in dict.fromkeys(ids):
            node = self.store.get_by_id(seed_id)
            if node is None:
                continue
            selected[seed_id] = (0, 0, 1.0)
            queue.append((seed_id, 0, 0))

        optional_hints: dict[str, dict[str, Any]] = {}
        while queue:
            cur_id, cur_tier, cur_hop = queue.popleft()
            if cur_hop >= depth_cap:
                continue
            for edge in self.store.get_outgoing_edges([cur_id]):
                if edge.relation in MANDATORY_RELATIONS:
                    if edge.relation in {"requires_skill", "applies_rule"}:
                        dep_tier = 1
                    elif edge.relation == "belongs_to_workflow":
                        dep_tier = 2
                    else:
                        dep_tier = 3
                    existing = selected.get(edge.target_id)
                    if existing is None or (dep_tier, cur_hop + 1) < (existing[0], existing[1]):
                        selected[edge.target_id] = (dep_tier, cur_hop + 1, edge.weight)
                        queue.append((edge.target_id, dep_tier, cur_hop + 1))
                elif edge.relation in OPTIONAL_HINT_RELATIONS:
                    if include_optional and edge.target_id not in selected:
                        selected[edge.target_id] = (4, cur_hop + 1, edge.weight)
                        queue.append((edge.target_id, 4, cur_hop + 1))
                    elif edge.target_id not in selected and edge.target_id not in optional_hints:
                        target = self.store.get_by_id(edge.target_id)
                        if target is not None:
                            optional_hints[edge.target_id] = {
                                "id": target.id,
                                "type": target.type,
                                "name": target.name,
                                "summary": target.summary,
                                "via_edge": edge.relation,
                            }

        ordered_ids = sorted(
            selected.keys(),
            key=lambda cid: (selected[cid][0], selected[cid][1], -selected[cid][2], cid),
        )

        loaded_nodes: list[LoadedCapability] = []
        used = 0
        truncated_count = 0
        notice: str | None = None

        for cid in ordered_ids:
            node = self.store.get_by_id(cid)
            if node is None:
                continue
            tier, hop, _ = selected[cid]
            header_cost = estimate_tokens(f"{node.id} {node.title} {node.summary}")
            body_text = node.body
            body_cost = estimate_tokens(body_text)
            node_cost = header_cost + body_cost
            was_truncated = False

            if used + node_cost > budget_cap:
                remaining = budget_cap - used - header_cost
                if not loaded_nodes:
                    # Tight-budget guard: always return top seed truncated to budget
                    body_text, was_truncated = truncate_to_tokens(body_text, max(1, remaining))
                    body_cost = estimate_tokens(body_text)
                    node_cost = header_cost + body_cost
                    if was_truncated:
                        truncated_count += 1
                        notice = (
                            f"Token budget ({budget_cap}) smaller than top capability "
                            f"{node.id!r}; body truncated to fit."
                        )
                else:
                    truncated_count += 1
                    notice = (
                        f"Token budget ({budget_cap}) reached; {truncated_count} "
                        "lower-priority node(s) omitted or truncated."
                    )
                    continue

            res_entries: list[dict[str, Any]] = []
            for res in self.store.list_resources(cid, include_body=include_resources):
                entry: dict[str, Any] = {
                    "rel_path": res.rel_path,
                    "mime_type": res.mime_type,
                    "size_bytes": res.byte_size,
                }
                if include_resources:
                    content_str = res.body.decode("utf-8", errors="replace")
                    r_cost = estimate_tokens(content_str)
                    if used + node_cost + r_cost <= budget_cap:
                        entry["content"] = content_str
                        node_cost += r_cost
                    else:
                        entry["truncated"] = True
                        truncated_count += 1
                res_entries.append(entry)

            used += node_cost
            loaded_nodes.append(
                LoadedCapability(
                    id=node.id,
                    type=node.type,
                    name=node.name,
                    scope=node.scope,
                    title=node.title,
                    summary=node.summary,
                    priority=tier,
                    hop=hop,
                    est_tokens=node_cost,
                    truncated=was_truncated,
                    metadata=node.metadata,
                    body=body_text,
                    resources=res_entries,
                )
            )

        return SubgraphBundle(
            nodes=loaded_nodes,
            optional_hints=list(optional_hints.values()),
            budget_requested=budget_cap,
            budget_used=used,
            truncated_count=truncated_count,
            notice=notice,
        )
