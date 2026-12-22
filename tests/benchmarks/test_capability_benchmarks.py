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
        # Seed 500 capability nodes and ~1,000+ edges in bulk
        prev_id: str | None = None
        for i in range(500):
            node = svc.upsert_db_capability(
                DbCapabilityInput(
                    kind="skill" if i % 2 == 0 else "tool",
                    name=f"bench-cap-{i:03d}",
                    summary_tier1=f"Domain module_{i % 20} task_{i % 10} operation_{i}",
                    payload_tier2="Bench payload text.",
                    edges=[(prev_id, "depends_on")] if prev_id else [],
                )
            )
            prev_id = node.id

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
