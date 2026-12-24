"""The 4 lean core MCP tools: buddhi_graph, buddhi_search, buddhi_read, buddhi_memory."""

from __future__ import annotations

import json
import time
from pathlib import Path

from buddhi.codegraph.analyze import run_graph_action
from buddhi.codegraph.builder import ensure_fresh_graph
from buddhi.codegraph.search import search_code
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.paths import code_graph_db_path, compute_repo_id, resolve_repo_root
from buddhi.memory.store import MemoryStore
from buddhi.metrics import record_event

_NO_AUTO_REFRESH_ACTIONS: frozenset[str] = frozenset(
    {"index", "status", "list_projects", "delete_project"}
)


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
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_graph",
        repo_id=repo_id,
        action=action,
        status="error" if is_err else "ok",
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
    )
    return json.dumps(res, indent=2)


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

    freshness: dict[str, object] | None = None
    if mode != "text":
        freshness = ensure_fresh_graph(repo_root, db_path=target_db)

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

    count = len(res.get("results", [])) if isinstance(res, dict) else 0
    is_err = isinstance(res, dict) and "error" in res
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_search",
        repo_id=repo_id,
        query_text=query,
        result_count=count,
        status="error" if is_err else "ok",
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
    )
    return json.dumps(res, indent=2)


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
        record_event(
            source="mcp",
            tool_or_cmd="buddhi_read",
            repo_id=repo_id,
            query_text=symbol or path,
            status="error",
            error_code="not_found",
            duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
        )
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


def exec_buddhi_memory(
    *,
    action: str = "list",
    query: str = "",
    kind: str | None = None,
    active_files: list[str] | None = None,
    node_id: str | None = None,
    title: str = "",
    summary: str = "",
    body: str = "",
    path_globs: list[str] | None = None,
    tags: list[str] | None = None,
    cwd: str | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    store = MemoryStore(repo_root)
    if action == "list":
        nodes = [n.to_dict() for n in store.list_nodes(kind=kind)]
        record_event(
            source="mcp",
            tool_or_cmd="buddhi_memory",
            repo_id=repo_id,
            action="list",
            result_count=len(nodes),
            duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
        )
        return json.dumps({"count": len(nodes), "memories": nodes}, indent=2)
    if action == "search":
        nodes = [
            n.to_dict()
            for n in store.search(query=query, kind=kind, active_files=active_files)
        ]
        record_event(
            source="mcp",
            tool_or_cmd="buddhi_memory",
            repo_id=repo_id,
            action="search",
            query_text=query,
            result_count=len(nodes),
            duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
        )
        return json.dumps({"count": len(nodes), "memories": nodes}, indent=2)
    if action == "read":
        if not node_id:
            record_event(
                source="mcp",
                tool_or_cmd="buddhi_memory",
                repo_id=repo_id,
                action="read",
                status="error",
                error_code="missing_node_id",
                duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
            )
            return json.dumps({"error": "node_id is required for action='read'"})
        node = store.read(node_id)
        if node is None:
            record_event(
                source="mcp",
                tool_or_cmd="buddhi_memory",
                repo_id=repo_id,
                action="read",
                query_text=node_id,
                status="error",
                error_code="not_found",
                duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
            )
            return json.dumps({"error": f"Memory node {node_id!r} not found"})
        record_event(
            source="mcp",
            tool_or_cmd="buddhi_memory",
            repo_id=repo_id,
            action="read",
            query_text=node_id,
            result_count=1,
            duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
        )
        return json.dumps({**node.to_dict(), "body": node.body}, indent=2)
    if action in {"add", "update"}:
        if not title or not summary:
            record_event(
                source="mcp",
                tool_or_cmd="buddhi_memory",
                repo_id=repo_id,
                action=action,
                status="error",
                error_code="missing_fields",
                duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
            )
            return json.dumps({"error": "title and summary are required"})
        saved = store.save(
            title=title,
            summary=summary,
            body=body,
            kind=kind or "convention",
            tags=tags,
            path_globs=path_globs,
            node_id=node_id,
        )
        record_event(
            source="mcp",
            tool_or_cmd="buddhi_memory",
            repo_id=repo_id,
            action=action,
            query_text=title,
            result_count=1,
            duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
        )
        return json.dumps({"status": "ok", "memory": saved.to_dict()}, indent=2)
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_memory",
        repo_id=repo_id,
        action=action,
        status="error",
        error_code="invalid_action",
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
    )
    return json.dumps({"error": f"Unknown memory action {action!r}"})
