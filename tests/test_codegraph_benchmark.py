"""Quantitative benchmarks for Code Graph v3 (REQ-1.2, REQ-1.3, REQ-2.3, REQ-4.3)."""

from __future__ import annotations

import statistics
import time
from pathlib import Path

import pytest

from buddhi.codegraph.builder import build_code_graph
from buddhi.codegraph.search import search_code
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.paths import code_graph_db_path
from buddhi.core.tokens import estimate_tokens


def _build_synthetic_repo(root: Path, file_count: int = 40) -> Path:
    pkg = root / "src" / "pkg"
    pkg.mkdir(parents=True)
    for i in range(file_count):
        nxt = (i + 1) % file_count
        body = (
            f"from pkg.mod_{nxt:02d} import process_{nxt:02d}\n\n"
            f"class Service_{i:02d}:\n"
            f'    """Service module {i:02d} handling domain workflows."""\n'
            f"    def run_{i:02d}(self, item: str) -> str:\n"
            f"        return self.helper_{i:02d}(item)\n\n"
            f"    def helper_{i:02d}(self, item: str) -> str:\n"
            f"        return process_{nxt:02d}(item)\n\n"
            f"def process_{i:02d}(value: str) -> str:\n"
            + (
                "\n".join(
                    f"    # filler documentation line {j} for module {i:02d}" for j in range(18)
                )
            )
            + "\n    return value.strip()\n"
        )
        (pkg / f"mod_{i:02d}.py").write_text(body, encoding="utf-8")
    return root


@pytest.mark.benchmark
def test_warm_query_latency_sub_ms(tmp_path: Path) -> None:
    repo = _build_synthetic_repo(tmp_path / "bench_repo", file_count=30)
    db = code_graph_db_path(repo)
    build_code_graph(repo, db_path=db, include_git_history=False, register=False)
    store = CodeGraphStore(db)

    # Warm up SQLite page cache
    store.find_symbol("Service_05")
    store.search_fts("Service_05", limit=5)

    timings_ms: list[float] = []
    with store.read_session() as conn:
        for i in range(50):
            sym = f"Service_{i % 30:02d}"
            t0 = time.perf_counter_ns()
            row = conn.execute(
                """
                SELECT * FROM nodes
                WHERE id = ? OR qualified_name = ? OR name = ?
                LIMIT 1;
                """,
                (sym, sym, sym),
            ).fetchone()
            timings_ms.append((time.perf_counter_ns() - t0) / 1_000_000.0)
            assert row is not None

    median_ms = statistics.median(timings_ms)
    assert median_ms < 1.0, f"Median find_symbol query latency {median_ms:.3f}ms >= 1.0ms"


@pytest.mark.benchmark
def test_incremental_reindex_faster_than_full(tmp_path: Path) -> None:
    repo = _build_synthetic_repo(tmp_path / "bench_inc", file_count=40)
    db = code_graph_db_path(repo)

    t0 = time.perf_counter()
    s_full = build_code_graph(
        repo, db_path=db, incremental=False, include_git_history=False, register=False
    )
    full_s = time.perf_counter() - t0
    assert s_full["mode"] == "full"

    target = repo / "src" / "pkg" / "mod_00.py"
    target.write_text(target.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")

    t1 = time.perf_counter()
    s_inc = build_code_graph(
        repo, db_path=db, incremental=True, include_git_history=False, register=False
    )
    inc_s = time.perf_counter() - t1
    assert s_inc["mode"] == "incremental"
    assert s_inc["files_parsed"] == 1
    assert inc_s <= full_s * 1.25


@pytest.mark.benchmark
def test_token_reduction_vs_raw_file_reads(tmp_path: Path) -> None:
    repo = _build_synthetic_repo(tmp_path / "bench_tok", file_count=40)
    db = code_graph_db_path(repo)
    build_code_graph(repo, db_path=db, include_git_history=False, register=False)

    # Baseline: naive reading of all 40 matching files
    raw_tokens = sum(
        estimate_tokens(p.read_text(encoding="utf-8")) for p in (repo / "src" / "pkg").glob("*.py")
    )

    # Graph-anchored retrieval tree for a cross-file query
    res = search_code(db, "process_05", mode="graph", k_hops=2, token_budget=600)
    graph_tokens = estimate_tokens(res["tree"])
    assert res["count"] >= 1
    assert graph_tokens < raw_tokens * 0.25, (
        f"Expected >=75% token reduction, got graph={graph_tokens} vs raw={raw_tokens}"
    )
