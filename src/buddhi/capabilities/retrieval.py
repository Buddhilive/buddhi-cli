"""Hybrid FTS5 + local vector ISO wRRF retrieval, bipartite traversal, DTDR, and budget packing."""

from __future__ import annotations

from buddhi.capabilities.embeddings import (
    EmbeddingProvider,
    cosine_sparse,
    decode_sparse_vector,
)
from buddhi.capabilities.gating import StateGatingEngine, match_any_glob
from buddhi.capabilities.models import (
    CapabilityEdge,
    CapabilityKind,
    CapabilityNode,
    EdgeRelation,
    ExplainEntry,
    ExplainReport,
    RetrievalQuery,
    RetrievalSubgraph,
    SessionState,
    Tier1Stub,
)
from buddhi.storage.capability_repository import CapabilityRepository, sanitize_fts_query

# Type-specific weights for Reciprocal Rank Fusion (Agent-as-a-Graph)
_DEFAULT_TYPE_WEIGHTS: dict[CapabilityKind, float] = {
    "tool": 1.25,
    "skill": 1.15,
    "workflow": 1.10,
    "rule": 1.00,
    "agent_preset": 0.90,
    "mcp_server": 0.70,
}
_RRF_K = 60.0
_EXPLICIT_DEP_RELATIONS: list[EdgeRelation] = [
    "requires_skill",
    "requires_agent",
    "depends_on",
]


def _stub_from_node(
    node: CapabilityNode,
    *,
    score: float = 0.0,
    parent_id: str | None = None,
    gate_allowed: bool = True,
    gate_reason: str = "",
    origin_reason: str = "match",
) -> Tier1Stub:
    return Tier1Stub(
        id=node.id,
        kind=node.kind,
        name=node.name,
        canonical_key=node.canonical_key,
        summary=node.summary_tier1,
        parent_id=parent_id,
        score=round(score, 6),
        token_cost_tier1=node.token_cost_tier1,
        token_cost_tier2=node.token_cost_tier2,
        gate_allowed=gate_allowed,
        gate_reason=gate_reason,
        version_hash=node.version_hash,
        source=node.source,
        scope=node.scope,
        origin_reason=origin_reason,
    )


class CapabilityRetriever:
    """Executes local hybrid retrieval with wRRF, parent traversal, DTDR, and state gating."""

    def __init__(
        self,
        repo: CapabilityRepository,
        embeddings: EmbeddingProvider,
        gating: StateGatingEngine | None = None,
        *,
        type_weights: dict[CapabilityKind, float] | None = None,
    ) -> None:
        self.repo = repo
        self.embeddings = embeddings
        self.gating = gating or StateGatingEngine()
        self.type_weights = type_weights or dict(_DEFAULT_TYPE_WEIGHTS)

    def retrieve(
        self,
        query: RetrievalQuery,
        *,
        workspace_root: str = "",
        session: SessionState | None = None,
    ) -> RetrievalSubgraph:
        subgraph, _explain = self._run(query, workspace_root=workspace_root, session=session)
        return subgraph

    def explain(
        self,
        query: RetrievalQuery,
        *,
        workspace_root: str = "",
        session: SessionState | None = None,
    ) -> ExplainReport:
        _subgraph, report = self._run(query, workspace_root=workspace_root, session=session)
        return report

    def _run(
        self,
        query: RetrievalQuery,
        *,
        workspace_root: str = "",
        session: SessionState | None = None,
    ) -> tuple[RetrievalSubgraph, ExplainReport]:
        phase = session.phase if session else "plan"
        active_files = query.active_files or (session.active_files if session else [])

        # 1. Resolve active nodes with deterministic scope/source precedence
        winning_nodes, _conflicts = self.repo.resolve_precedence(workspace_root)
        nodes_by_id: dict[str, CapabilityNode] = {n.id: n for n in winning_nodes}
        allowed_kinds = set(query.kinds) if query.kinds else None

        # 2. Hybrid scoring: FTS5 BM25 + local vector cosine ISO
        sanitized_fts = sanitize_fts_query(query.intent)
        fts_hits = self.repo.search_fts(
            sanitized_fts,
            workspace_root=workspace_root,
            kinds=query.kinds,
            limit=max(50, query.top_k * 3),
        )
        fts_ranks: dict[str, int] = {h.node_id: idx + 1 for idx, h in enumerate(fts_hits)}

        query_vec = self.embeddings.embed(query.intent)
        emb_node_ids = None if len(nodes_by_id) > 100 else list(nodes_by_id.keys())
        emb_records = self.repo.list_embeddings(
            self.embeddings.provider_id,
            node_ids=emb_node_ids,
        )
        vec_scores: dict[str, float] = {}
        for rec in emb_records:
            node = nodes_by_id.get(rec.node_id)
            if node is None:
                continue
            if allowed_kinds and node.kind not in allowed_kinds:
                continue
            doc_vec = decode_sparse_vector(rec.vector_blob)
            sim = cosine_sparse(query_vec, doc_vec, doc_norm=rec.norm)
            if sim > 0.0:
                vec_scores[rec.node_id] = sim

        vec_ranked = sorted(vec_scores.items(), key=lambda kv: kv[1], reverse=True)
        vec_ranks: dict[str, int] = {nid: idx + 1 for idx, (nid, _) in enumerate(vec_ranked)}

        # 3. Type-weighted Reciprocal Rank Fusion (wRRF)
        candidate_ids = set(fts_ranks.keys()) | set(vec_ranks.keys())
        wrrf_scores: dict[str, float] = {}
        for nid in candidate_ids:
            node = nodes_by_id.get(nid)
            if node is None:
                continue
            if allowed_kinds and node.kind not in allowed_kinds:
                continue
            w_type = self.type_weights.get(node.kind, 1.0)
            s = 0.0
            if nid in fts_ranks:
                s += w_type / (_RRF_K + fts_ranks[nid])
            if nid in vec_ranks:
                s += w_type / (_RRF_K + vec_ranks[nid])
            wrrf_scores[nid] = s

        # 4. DTDR learned co-occurrence boost from session's last executed capability
        dtdr_boosts: dict[str, float] = {}
        if session and session.last_capability_id:
            trans_edges = self.repo.get_neighbors(
                [session.last_capability_id],
                direction="out",
                relations=["co_occurs_with"],
                min_weight=0.1,
            )
            for edge in trans_edges:
                if edge.target_id not in nodes_by_id:
                    continue
                if allowed_kinds and nodes_by_id[edge.target_id].kind not in allowed_kinds:
                    continue
                # Scale learned transition into the same band as top wRRF scores
                boost = min(0.05, 0.012 * edge.weight)
                dtdr_boosts[edge.target_id] = max(dtdr_boosts.get(edge.target_id, 0.0), boost)
                candidate_ids.add(edge.target_id)

        final_scores: dict[str, float] = {
            nid: wrrf_scores.get(nid, 0.0) + dtdr_boosts.get(nid, 0.0)
            for nid in candidate_ids
            if nid in nodes_by_id
        }

        # Seed top_k candidates for graph expansion
        seed_ids = [
            nid
            for nid, _ in sorted(final_scores.items(), key=lambda kv: kv[1], reverse=True)[
                : query.top_k
            ]
        ]

        # 5. Bipartite parent traversal (owns) + bounded DTDR explicit dependency expansion
        collected_edges: dict[tuple[str, str, str, str], CapabilityEdge] = {}
        parent_map: dict[str, str] = {}
        origin_reasons: dict[str, str] = {nid: "match" for nid in seed_ids}
        for nid in dtdr_boosts:
            if nid not in wrrf_scores:
                origin_reasons[nid] = "dtdr_transition"

        if seed_ids:
            parent_edges = self.repo.get_neighbors(seed_ids, direction="in", relations=["owns"])
            for edge in parent_edges:
                collected_edges[(edge.source_id, edge.target_id, edge.relation, edge.origin)] = edge
                if edge.target_id in seed_ids and edge.source_id in nodes_by_id:
                    parent_map.setdefault(edge.target_id, edge.source_id)

        # Bounded level-by-level BFS over explicit dependency edges (max_depth <= 2, cycle safe)
        visited: set[str] = set(seed_ids)
        frontier: list[str] = list(seed_ids)
        expanded_ids: list[str] = list(seed_ids)
        for _depth in range(query.max_depth):
            if not frontier:
                break
            dep_edges = self.repo.get_neighbors(
                frontier,
                direction="out",
                relations=_EXPLICIT_DEP_RELATIONS,
            )
            next_frontier: list[str] = []
            for edge in dep_edges:
                collected_edges[(edge.source_id, edge.target_id, edge.relation, edge.origin)] = edge
                tgt = edge.target_id
                if tgt not in nodes_by_id:
                    continue
                dep_score = max(0.001, final_scores.get(edge.source_id, 0.0) * 0.95)
                if dep_score > final_scores.get(tgt, 0.0):
                    final_scores[tgt] = dep_score
                    if origin_reasons.get(tgt, "match") == "match":
                        origin_reasons[tgt] = f"dep:{edge.relation}"
                if tgt in visited:
                    continue
                visited.add(tgt)
                expanded_ids.append(tgt)
                origin_reasons.setdefault(tgt, f"dep:{edge.relation}")
                next_frontier.append(tgt)
            frontier = next_frontier

        # 6. Identify mandatory & path-scoped rules (always prioritized inside budget)
        mandatory_nodes: list[CapabilityNode] = []
        mandatory_ids: set[str] = set()
        for node in winning_nodes:
            if node.kind != "rule":
                continue
            policy = node.gate_policy
            is_mandatory = policy.mandatory
            path_matched = bool(
                active_files
                and policy.path_globs
                and any(match_any_glob(af, policy.path_globs) for af in active_files)
            )
            if is_mandatory or path_matched:
                decision = self.gating.evaluate(node, session)
                if decision.allowed:
                    mandatory_nodes.append(node)
                    mandatory_ids.add(node.id)
                    origin_reasons[node.id] = "mandatory_rule" if is_mandatory else "path_rule"

        # 7. Token-budgeted packing
        budget_limit = query.token_budget
        budget_used = 0
        omitted_count = 0
        mandatory_stubs: list[Tier1Stub] = []
        active_stubs: list[Tier1Stub] = []
        locked_stubs: list[Tier1Stub] = []
        included_ids: set[str] = set()
        explain_entries: list[ExplainEntry] = []

        # Pack mandatory/path-scoped rules first
        for node in mandatory_nodes:
            cost = max(1, node.token_cost_tier1)
            if budget_used + cost <= budget_limit or not mandatory_stubs:
                mandatory_stubs.append(
                    _stub_from_node(
                        node,
                        score=final_scores.get(node.id, 0.0),
                        parent_id=parent_map.get(node.id),
                        gate_allowed=True,
                        origin_reason=origin_reasons.get(node.id, "mandatory_rule"),
                    )
                )
                budget_used += cost
                included_ids.add(node.id)
            else:
                omitted_count += 1

        # Rank expanded candidates and apply StateGatingEngine
        ranked_expanded = sorted(
            [nid for nid in expanded_ids if nid not in mandatory_ids],
            key=lambda nid: final_scores.get(nid, 0.0),
            reverse=True,
        )

        for nid in ranked_expanded:
            node = nodes_by_id.get(nid)
            if node is None:
                continue
            decision = self.gating.evaluate(node, session)
            stub = _stub_from_node(
                node,
                score=final_scores.get(nid, 0.0),
                parent_id=parent_map.get(nid),
                gate_allowed=decision.allowed,
                gate_reason=decision.reason,
                origin_reason=origin_reasons.get(nid, "match"),
            )
            included = False
            inc_reason = ""
            if not decision.allowed:
                if query.include_locked:
                    locked_stubs.append(stub)
                inc_reason = f"gated:{decision.reason}"
            else:
                cost = max(1, node.token_cost_tier1)
                if budget_used + cost <= budget_limit:
                    active_stubs.append(stub)
                    budget_used += cost
                    included_ids.add(nid)
                    included = True
                    inc_reason = origin_reasons.get(nid, "match")
                else:
                    omitted_count += 1
                    inc_reason = "budget_exceeded"

            explain_entries.append(
                ExplainEntry(
                    id=node.id,
                    kind=node.kind,
                    name=node.name,
                    fts_rank=fts_ranks.get(nid),
                    vector_rank=vec_ranks.get(nid),
                    vector_score=round(vec_scores.get(nid, 0.0), 6),
                    wrrf_score=round(wrrf_scores.get(nid, 0.0), 6),
                    dtdr_boost=round(dtdr_boosts.get(nid, 0.0), 6),
                    final_score=round(final_scores.get(nid, 0.0), 6),
                    gate_allowed=decision.allowed,
                    gate_reason=decision.reason,
                    included=included,
                    inclusion_reason=inc_reason,
                )
            )

        # Keep edges touching included nodes (plus ownership edges for included children)
        active_edges = [
            edge
            for edge in collected_edges.values()
            if edge.source_id in included_ids or edge.target_id in included_ids
        ]

        subgraph = RetrievalSubgraph(
            nodes=active_stubs,
            edges=active_edges,
            mandatory_rules=mandatory_stubs,
            locked_nodes=locked_stubs,
            budget_limit=budget_limit,
            budget_used=budget_used,
            omitted_count=omitted_count,
            phase=phase,
        )
        report = ExplainReport(
            intent=query.intent,
            sanitized_fts_query=sanitized_fts,
            provider=self.embeddings.provider_id,
            phase=phase,
            budget_limit=budget_limit,
            budget_used=budget_used,
            omitted_count=omitted_count,
            entries=explain_entries,
        )
        return subgraph, report
