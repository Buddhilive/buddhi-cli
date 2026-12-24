"""Automated quantitative benchmarks for SC-001, SC-002, SC-003, and SC-005."""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

import pytest
from typer.testing import CliRunner

from buddhi.capabilities.retrieval import CapabilityRetriever
from buddhi.capabilities.store import CapabilityStore
from buddhi.cli.app import app
from buddhi.core.models import ExecutionState
from buddhi.core.tokens import estimate_tokens

BENCHMARK_TASKS = Path(__file__).resolve().parent.parent / "fixtures" / "benchmark_tasks.json"


def _agents_static_tokens(agents_dir: Path) -> int:
    total = 0
    for folder in ("skills", "rules", "agents"):
        sub = agents_dir / folder
        if not sub.is_dir():
            continue
        for md in sub.rglob("*.md"):
            total += estimate_tokens(md.read_text(encoding="utf-8", errors="replace"))
    return total


@pytest.mark.benchmark
def test_sc001_static_agents_token_reduction(
    v1_1_0_repo: Path, isolated_buddhi_home: Path
) -> None:
    before = _agents_static_tokens(v1_1_0_repo / ".agents")
    res = CliRunner().invoke(
        app,
        ["init", "--repo", str(v1_1_0_repo), "--global-db", str(isolated_buddhi_home / "capabilities.db")],
    )
    assert res.exit_code == 0, res.output
    after = _agents_static_tokens(v1_1_0_repo / ".agents")
    reduction = (before - after) / max(1, before)
    assert reduction >= 0.75, f"SC-001 failed: before={before}, after={after}, reduction={reduction:.2%}"


@pytest.mark.benchmark
def test_sc002_and_sc003_turn_tokens_recall_and_deps(seeded_store: CapabilityStore) -> None:
    tasks = json.loads(BENCHMARK_TASKS.read_text(encoding="utf-8"))
    retriever = CapabilityRetriever(seeded_store)
    full_catalog_tokens = sum(
        n.estimated_tokens for n in seeded_store.list_effective(include_body=False)
    )

    hits = 0
    total_expected = 0
    dep_ok = 0
    dep_total = 0
    reductions: list[float] = []

    for task in tasks:
        state = ExecutionState(
            phase=task.get("phase"),
            active_files=list(task.get("active_files", [])),
        )
        p1 = retriever.discover(task["intent"], state=state, top_k=5, token_budget=800)
        p1_ids = [r["id"] for r in p1["results"]]
        p2 = retriever.load_subgraph(p1_ids[:1], max_depth=2, token_budget=4000)
        p2_ids = {n.id for n in p2.nodes}

        turn_tokens = estimate_tokens(json.dumps(p1)) + p2.budget_used
        reductions.append((full_catalog_tokens - turn_tokens) / max(1, full_catalog_tokens))

        for exp in task["expected"]:
            total_expected += 1
            if exp in p1_ids:
                hits += 1
        for dep in task.get("mandatory", []):
            if task["expected"][0] in p1_ids[:1]:
                dep_total += 1
                if dep in p2_ids:
                    dep_ok += 1

    recall = hits / max(1, total_expected)
    avg_reduction = statistics.mean(reductions)
    assert avg_reduction >= 0.70, f"SC-002 failed: avg_reduction={avg_reduction:.2%}"
    assert recall >= 0.90, f"SC-003 Recall@5 failed: {recall:.2%} ({hits}/{total_expected})"
    if dep_total > 0:
        assert dep_ok == dep_total, f"SC-003 mandatory deps failed: {dep_ok}/{dep_total}"


@pytest.mark.benchmark
def test_sc005_latency_p95_under_150ms(seeded_store: CapabilityStore) -> None:
    # Top up to >=120 nodes
    for i in range(50):
        seeded_store.upsert_capability(
            name=f"extra-skill-{i}",
            cap_type="skill",
            summary=f"Extra synthetic benchmark skill {i}",
            body=f"Detailed benchmark instructions for item {i}.",
        )
    retriever = CapabilityRetriever(seeded_store)
    p1_ms: list[float] = []
    p2_ms: list[float] = []

    for i in range(50):
        t0 = time.perf_counter_ns()
        res = retriever.discover("review code tests", state=ExecutionState(phase="review"), top_k=5)
        p1_ms.append((time.perf_counter_ns() - t0) / 1_000_000.0)
        seed = [res["results"][0]["id"]] if res["results"] else ["global:skill:code-review"]
        t1 = time.perf_counter_ns()
        retriever.load_subgraph(seed, max_depth=2, token_budget=4000)
        p2_ms.append((time.perf_counter_ns() - t1) / 1_000_000.0)

    p1_p95 = statistics.quantiles(p1_ms, n=100)[94]
    p2_p95 = statistics.quantiles(p2_ms, n=100)[94]
    assert p1_p95 < 150.0, f"SC-005 Phase 1 p95={p1_p95:.2f}ms >= 150ms"
    assert p2_p95 < 150.0, f"SC-005 Phase 2 p95={p2_p95:.2f}ms >= 150ms"
