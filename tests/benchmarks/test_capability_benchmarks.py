"""Benchmarks asserting SC-001 (token reduction), SC-002 (p95 latency), SC-004 (recall@5)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from tests.fixtures.capability_fixtures import seeded_capability_workspace

from buddhi.capabilities.models import DbCapabilityInput, RetrievalQuery
from buddhi.capabilities.service import CapabilityGraphService
from buddhi.mcp_server.capability_tools import CAPABILITY_META_TOOLS
from buddhi.runtime.tokenizer import estimate_tokens
from buddhi.storage.db import DatabaseManager


@pytest.mark.benchmark
@pytest.mark.asyncio
async def test_sc001_token_reduction_over_85_percent(isolated_env: dict[str, Path]) -> None:
    ws = isolated_env["workspace"]
    data = seeded_capability_workspace(ws, skills=30, rules=15, workflows=5, mcp_tools=15)

    # Eager prompt baseline = all .agents/ markdown + all full MCP tool schemas
    eager_chunks: list[str] = []
    for p in (ws / ".agents").rglob("*.md"):
        eager_chunks.append(p.read_text(encoding="utf-8"))
    eager_chunks.append(json.dumps(data["tools"]))
    eager_tokens = estimate_tokens("\n".join(eager_chunks))

    db = DatabaseManager(isolated_env["buddhi_home"] / "buddhi.db")
    db.initialize()
    svc = CapabilityGraphService(db, ws)
    try:
        await svc.sync_workspace(introspect_mcp=True, trust_mcp_override=True)
        meta_tokens = estimate_tokens(json.dumps(CAPABILITY_META_TOOLS))
        subgraph = svc.retrieve(
            RetrievalQuery(intent="module_2 specialized operation", top_k=8, token_budget=600)
        )
        dynamic_tokens = meta_tokens + subgraph.budget_used
        reduction = 1.0 - (dynamic_tokens / eager_tokens)
        assert meta_tokens < 1000
        assert reduction >= 0.85, (
            f"Expected >=85% token cut, got {reduction:.1%} ({dynamic_tokens}/{eager_tokens})"
        )
    finally:
        db.close()


@pytest.mark.benchmark
def test_sc002_p95_retrieval_latency_under_100ms(isolated_env: dict[str, Path]) -> None:
    ws = isolated_env["workspace"]
    db = DatabaseManager(isolated_env["buddhi_home"] / "buddhi.db")
    db.initialize()
    svc = CapabilityGraphService(db, ws)
    try:
        # Seed 500 capability nodes and 2,000 directed edges
        ids: list[str] = []
        for i in range(500):
            edges: list[tuple[str, str]] = []
            for offset in (1, 2, 3, 4):
                if i >= offset:
                    edges.append((ids[i - offset], "depends_on"))
            node = svc.upsert_db_capability(
                DbCapabilityInput(
                    kind="skill" if i % 2 == 0 else "tool",
                    name=f"bench-cap-{i:03d}",
                    summary_tier1=f"Domain module_{i % 20} task_{i % 10} operation_{i}",
                    payload_tier2="Bench payload text.",
                    edges=edges,  # type: ignore[arg-type]
                )
            )
            ids.append(node.id)

        latencies_ms: list[float] = []
        for q_idx in range(30):
            t0 = time.perf_counter()
            svc.retrieve(RetrievalQuery(intent=f"module_{q_idx % 20} task_{q_idx % 10}"))
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        latencies_ms.sort()
        p95 = latencies_ms[int(len(latencies_ms) * 0.95) - 1]
        assert p95 < 100.0, f"Expected p95 < 100ms, got {p95:.2f}ms"
    finally:
        db.close()


@pytest.mark.benchmark
def test_sc004_dependency_recall_at_5(isolated_env: dict[str, Path]) -> None:
    """Assert >=95% recall@5 for chained multi-step capabilities and <10% irrelevant injection."""
    ws = isolated_env["workspace"]
    db = DatabaseManager(isolated_env["buddhi_home"] / "buddhi.db")
    db.initialize()
    svc = CapabilityGraphService(db, ws)
    try:
        # 20 multi-step chains (alpha -> beta) + 40 unrelated distractors
        chains: list[tuple[str, str, str]] = []
        for i in range(20):
            prereq = svc.upsert_db_capability(
                DbCapabilityInput(
                    kind="skill",
                    name=f"chain-{i:02d}-prereq",
                    summary_tier1=f"Low-level helper zeta_{i:02d} verification routine",
                    payload_tier2=f"Prerequisite routine {i}.",
                )
            )
            entry = svc.upsert_db_capability(
                DbCapabilityInput(
                    kind="workflow",
                    name=f"chain-{i:02d}-entry",
                    summary_tier1=f"Workflow pipeline_{i:02d} orchestration task",
                    payload_tier2=f"Entry workflow {i}.",
                    edges=[(prereq.id, "depends_on")],
                )
            )
            chains.append((f"pipeline_{i:02d} orchestration", entry.id, prereq.id))

        unrelated_ids: set[str] = set()
        for j in range(40):
            dist = svc.upsert_db_capability(
                DbCapabilityInput(
                    kind="skill",
                    name=f"unrelated-{j:02d}",
                    summary_tier1=f"Unrelated domain catalog_{j:02d} billing invoice",
                    payload_tier2="Distractor content.",
                )
            )
            unrelated_ids.add(dist.id)

        hits = 0
        total_expected = 0
        irrelevant_count = 0
        total_returned = 0
        for intent, entry_id, prereq_id in chains:
            subgraph = svc.retrieve(
                RetrievalQuery(intent=intent, top_k=5, max_depth=1, token_budget=1500)
            )
            returned_ids = [n.id for n in subgraph.nodes]
            top5 = set(returned_ids[:5])
            total_expected += 2
            if entry_id in top5:
                hits += 1
            if prereq_id in top5:
                hits += 1
            total_returned += len(returned_ids)
            for rid in returned_ids:
                if rid in unrelated_ids:
                    irrelevant_count += 1

        recall_at_5 = hits / total_expected
        irrelevant_rate = irrelevant_count / max(1, total_returned)
        assert recall_at_5 >= 0.95, f"Expected recall@5 >= 95%, got {recall_at_5:.1%}"
        assert irrelevant_rate < 0.10, (
            f"Expected irrelevant injection < 10%, got {irrelevant_rate:.1%}"
        )
    finally:
        db.close()
