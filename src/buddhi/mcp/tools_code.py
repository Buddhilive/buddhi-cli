"""BuddhiAI v3.0 MCP tools (plus legacy code-graph helpers kept for tests)."""

from __future__ import annotations

import json
import time
from collections import deque
from pathlib import Path
from typing import Any

from buddhi.codegraph.analyze import run_graph_action
from buddhi.codegraph.builder import ensure_fresh_graph
from buddhi.codegraph.scoring import get_scorer
from buddhi.codegraph.scoring.neighborhood import get_scored_context, shortest_path_between
from buddhi.codegraph.search import search_code
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.paths import code_graph_db_path, compute_repo_id, resolve_repo_root
from buddhi.core.tokens import count_tokens, estimate_tokens
from buddhi.metrics import record_event

_NO_AUTO_REFRESH_ACTIONS: frozenset[str] = frozenset(
    {"index", "status", "list_projects", "delete_project"}
)


def _graph_result_count(action: str, res: dict[str, object]) -> int:
    if action == "stats":
        val = res.get("nodes")
        return int(val) if isinstance(val, int | float) else 0
    if action == "god_nodes":
        nodes = res.get("nodes")
        return len(nodes) if isinstance(nodes, list) else 0
    if action == "architecture":
        comms = res.get("communities")
        return len(comms) if isinstance(comms, list) else 0
    for key in ("nodes", "results", "items", "paths", "edges", "projects", "changed_files"):
        val = res.get(key)
        if isinstance(val, list):
            return len(val)
    count = res.get("count")
    return int(count) if isinstance(count, int | float) else 0


# ---------------------------------------------------------------------------
# v3.0 Focused MCP Tools (5)
# ---------------------------------------------------------------------------


def exec_buddhi_get_context(
    *,
    query: str,
    max_tokens: int = 4000,
    steps: int = 6,
    scorer: str = "auto",
    cwd: str | None = None,
    db_path: Path | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    target_db = db_path or code_graph_db_path(repo_root)
    if not target_db.is_file():
        ensure_fresh_graph(repo_root, db_path=target_db)

    store = CodeGraphStore(target_db)
    active_scorer = get_scorer(scorer)
    res = get_scored_context(
        store,
        query,
        repo_root=repo_root,
        max_tokens=max_tokens,
        steps=steps,
        scorer=active_scorer,
    )
    elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_get_context",
        repo_id=repo_id,
        query_text=query,
        result_count=len(res.get("selected_nodes") or []),
        est_tokens=int(res.get("tokens_returned") or 0),
        tokens_returned=int(res.get("tokens_returned") or 0),
        baseline_raw_tokens=int(res.get("baseline_raw_tokens") or 0),
        tokens_saved=int(res.get("tokens_saved") or 0),
        scorer_backend=str(res.get("backend") or "diffusion"),
        duration_ms=elapsed_ms,
        metadata={"community_ids": res.get("community_ids") or [], "steps": steps},
    )
    return json.dumps(res, indent=2)


def exec_buddhi_impact_analysis(
    *,
    symbol: str,
    depth: int = 2,
    cwd: str | None = None,
    db_path: Path | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    target_db = db_path or code_graph_db_path(repo_root)
    store = CodeGraphStore(target_db)
    root_node = store.find_symbol(symbol)
    if root_node is None:
        return json.dumps({"error": f"Symbol not found: {symbol}"})

    root_id = str(root_node["id"])
    visited: set[str] = {root_id}
    callers: list[str] = []
    affected_tests: set[str] = set()
    affected_files: set[str] = set()
    queue: deque[tuple[str, int]] = deque([(root_id, 0)])

    while queue:
        cur, d = queue.popleft()
        if d >= max(1, depth):
            continue
        inc = store.get_neighbors([cur], direction="in", limit=120)
        for e in inc:
            src = str(e["source_id"])
            if src in visited or src.startswith(("project:", "folder:")):
                continue
            visited.add(src)
            callers.append(src)
            if "test" in src.lower():
                affected_tests.add(src)
            queue.append((src, d + 1))

    meta_map = store.get_nodes_by_ids(callers)
    for m in meta_map.values():
        fp = str(m.get("file_path") or "")
        if fp:
            affected_files.add(fp)
            if "test" in fp.lower():
                affected_tests.add(fp)

    out = {
        "symbol": symbol,
        "node_id": root_id,
        "depth": depth,
        "blast_radius": len(callers),
        "callers": callers[:60],
        "affected_files": sorted(affected_files),
        "affected_tests": sorted(affected_tests),
    }
    payload = json.dumps(out, indent=2)
    tok = count_tokens(payload)
    baseline = 0
    for fp in affected_files:
        p = repo_root / fp
        if p.is_file():
            try:
                baseline += count_tokens(p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                pass
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_impact_analysis",
        repo_id=repo_id,
        query_text=symbol,
        result_count=len(callers),
        est_tokens=tok,
        tokens_returned=tok,
        baseline_raw_tokens=max(baseline, tok),
        tokens_saved=max(0, baseline - tok),
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
    )
    return payload


def exec_buddhi_symbol_skeleton(
    *,
    file_path: str,
    cwd: str | None = None,
    db_path: Path | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    target_db = db_path or code_graph_db_path(repo_root)
    rel = Path(file_path)
    if rel.is_absolute():
        try:
            rel_posix = rel.resolve().relative_to(repo_root).as_posix()
        except ValueError:
            return json.dumps({"error": f"Path outside repository root: {file_path}"})
    else:
        rel_posix = file_path.replace("\\", "/").lstrip("./")

    store = CodeGraphStore(target_db)
    nodes = store.get_nodes_in_files([rel_posix])
    symbols = [
        {
            "id": n["id"],
            "kind": n["kind"],
            "name": n["name"],
            "start_line": n["start_line"],
            "end_line": n["end_line"],
            "signature": n.get("signature") or "",
        }
        for n in nodes
        if n.get("kind") != "file"
    ]
    abs_file = repo_root / rel_posix
    baseline = 0
    if abs_file.is_file():
        try:
            baseline = count_tokens(abs_file.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            pass
    out = {"file_path": rel_posix, "symbol_count": len(symbols), "symbols": symbols}
    payload = json.dumps(out, indent=2)
    tok = count_tokens(payload)
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_symbol_skeleton",
        repo_id=repo_id,
        query_text=rel_posix,
        result_count=len(symbols),
        est_tokens=tok,
        tokens_returned=tok,
        baseline_raw_tokens=max(baseline, tok),
        tokens_saved=max(0, baseline - tok),
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
    )
    return payload


def exec_buddhi_trace_path(
    *,
    src_symbol: str,
    dst_symbol: str,
    max_depth: int = 6,
    cwd: str | None = None,
    db_path: Path | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    target_db = db_path or code_graph_db_path(repo_root)
    store = CodeGraphStore(target_db)
    res = shortest_path_between(store, src_symbol, dst_symbol, max_depth=max_depth)
    payload = json.dumps(res, indent=2)
    tok = count_tokens(payload)
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_trace_path",
        repo_id=repo_id,
        query_text=f"{src_symbol}->{dst_symbol}",
        result_count=len(res.get("path") or []),
        est_tokens=tok,
        tokens_returned=tok,
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
    )
    return payload


def exec_buddhi_graph_overview(
    *,
    top_n: int = 10,
    cwd: str | None = None,
    db_path: Path | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    target_db = db_path or code_graph_db_path(repo_root)
    store = CodeGraphStore(target_db)
    stats = store.stats()
    communities = store.list_communities(top_n=top_n)
    god_nodes = store.god_nodes(top_n=top_n)
    # Lightweight entry-point detection: routes or main/cli/command functions
    entry_points: list[dict[str, Any]] = []
    for n in god_nodes:
        name = str(n.get("name") or "")
        if n.get("kind") == "route" or name in {"main", "cli", "app"} or name.endswith("_command"):
            entry_points.append(n)
    out = {
        "stats": stats,
        "communities": communities,
        "god_nodes": god_nodes,
        "entry_points": entry_points[:top_n],
    }
    payload = json.dumps(out, indent=2)
    tok = count_tokens(payload)
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_graph_overview",
        repo_id=repo_id,
        result_count=len(communities) + len(god_nodes),
        est_tokens=tok,
        tokens_returned=tok,
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
    )
    return payload


# ---------------------------------------------------------------------------
# Internal helpers kept for existing codegraph unit tests
# ---------------------------------------------------------------------------


def exec_buddhi_graph(
    *,
    action: str = "stats",
    top_n: int = 10,
    start: str | None = None,
    target: str | None = None,
    node_kinds: list[str] | None = None,
    edge_kinds: list[str] | None = None,
    max_depth: int = 3,
    min_confidence: float = 0.5,
    direction: str = "out",
    token_budget: int = 1200,
    base_ref: str | None = None,
    incremental: bool = True,
    project: str | None = None,
    cwd: str | None = None,
    db_path: Path | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    target_db = db_path or code_graph_db_path(repo_root)

    freshness: dict[str, object] | None = None
    if action not in _NO_AUTO_REFRESH_ACTIONS:
        freshness = ensure_fresh_graph(repo_root, db_path=target_db)

    res = run_graph_action(
        target_db,
        action,
        top_n=top_n,
        repo_root=repo_root,
        start=start,
        target=target,
        node_kinds=node_kinds,
        edge_kinds=edge_kinds,
        max_depth=max_depth,
        min_confidence=min_confidence,
        direction=direction,
        token_budget=token_budget,
        base_ref=base_ref,
        incremental=incremental,
        project=project,
    )
    if freshness and freshness.get("stale"):
        res["stale"] = True
        res["stale_message"] = freshness.get("message")

    is_err = isinstance(res, dict) and "error" in res
    payload = json.dumps(res, indent=2)
    est_raw = res.get("estimated_tokens") if isinstance(res, dict) else None
    est_tokens = int(est_raw) if isinstance(est_raw, int | float) else estimate_tokens(payload)
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_graph",
        repo_id=repo_id,
        action=action,
        result_count=0 if is_err or not isinstance(res, dict) else _graph_result_count(action, res),
        est_tokens=est_tokens,
        status="error" if is_err else "ok",
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
    )
    return payload


def exec_buddhi_search(
    *,
    query: str,
    top_n: int = 5,
    mode: str = "graph",
    k_hops: int = 2,
    min_confidence: float = 0.5,
    token_budget: int = 1200,
    node_kinds: list[str] | None = None,
    cwd: str | None = None,
    db_path: Path | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    target_db = db_path or code_graph_db_path(repo_root)
    freshness = ensure_fresh_graph(repo_root, db_path=target_db) if mode != "text" else None
    res = search_code(
        target_db,
        query,
        top_n=top_n,
        mode=mode,
        k_hops=k_hops,
        min_confidence=min_confidence,
        token_budget=token_budget,
        node_kinds=node_kinds,
        repo_root=repo_root,
    )
    if freshness and freshness.get("stale"):
        res["stale"] = True
        res["stale_message"] = freshness.get("message")
    payload = json.dumps(res, indent=2)
    est_raw = res.get("estimated_tokens") if isinstance(res, dict) else None
    est_tokens = int(est_raw) if isinstance(est_raw, int | float) else estimate_tokens(payload)
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_search",
        repo_id=repo_id,
        query_text=query,
        result_count=len(res.get("results", [])) if isinstance(res, dict) else 0,
        est_tokens=est_tokens,
        status="error" if isinstance(res, dict) and "error" in res else "ok",
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
    )
    return payload


def exec_buddhi_read(
    *,
    path: str,
    symbol: str | None = None,
    start_line: int | None = None,
    end_line: int | None = None,
    cwd: str | None = None,
    db_path: Path | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    candidate = (repo_root / path).resolve()
    if not candidate.is_relative_to(repo_root) or not candidate.is_file():
        return json.dumps({"error": f"File not found or outside repo root: {path!r}"})
    lines = candidate.read_text(encoding="utf-8", errors="replace").splitlines()
    s = max(1, start_line or 1)
    e = min(len(lines), end_line or len(lines))
    if symbol:
        target_db = db_path or code_graph_db_path(repo_root)
        rel = candidate.relative_to(repo_root).as_posix()
        node = CodeGraphStore(target_db).find_symbol(symbol, rel_path=rel)
        if node and node.get("start_line") and node.get("end_line"):
            s = max(1, int(node["start_line"]))
            e = min(len(lines), int(node["end_line"]))
    sliced = "\n".join(f"{i}: {lines[i - 1]}" for i in range(s, e + 1))
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_read",
        repo_id=repo_id,
        query_text=symbol or candidate.relative_to(repo_root).as_posix(),
        result_count=max(0, e - s + 1),
        est_tokens=estimate_tokens(sliced),
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
    )
    return json.dumps(
        {
            "path": candidate.relative_to(repo_root).as_posix(),
            "start_line": s,
            "end_line": e,
            "content": sliced,
        },
        indent=2,
    )
