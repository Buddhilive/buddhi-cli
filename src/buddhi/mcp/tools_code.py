"""The 4 lean core MCP tools: buddhi_graph, buddhi_search, buddhi_read, buddhi_memory."""

from __future__ import annotations

import json
from pathlib import Path

from buddhi.codegraph.analyze import run_graph_action
from buddhi.codegraph.search import search_code
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.paths import code_graph_db_path, resolve_repo_root
from buddhi.memory.store import MemoryStore


def exec_buddhi_graph(
    *,
    action: str = "stats",
    top_n: int = 10,
    cwd: str | None = None,
    db_path: Path | None = None,
) -> str:
    repo_root = resolve_repo_root(cwd)
    target_db = db_path or code_graph_db_path(repo_root)
    return json.dumps(run_graph_action(target_db, action, top_n=top_n), indent=2)


def exec_buddhi_search(
    *,
    query: str,
    top_n: int = 5,
    cwd: str | None = None,
    db_path: Path | None = None,
) -> str:
    repo_root = resolve_repo_root(cwd)
    target_db = db_path or code_graph_db_path(repo_root)
    return json.dumps(search_code(target_db, query, top_n=top_n), indent=2)


def exec_buddhi_read(
    *,
    path: str,
    symbol: str | None = None,
    start_line: int | None = None,
    end_line: int | None = None,
    cwd: str | None = None,
    db_path: Path | None = None,
) -> str:
    repo_root = resolve_repo_root(cwd)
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
    repo_root = resolve_repo_root(cwd)
    store = MemoryStore(repo_root)
    if action == "list":
        nodes = [n.to_dict() for n in store.list_nodes(kind=kind)]
        return json.dumps({"count": len(nodes), "memories": nodes}, indent=2)
    if action == "search":
        nodes = [
            n.to_dict()
            for n in store.search(query=query, kind=kind, active_files=active_files)
        ]
        return json.dumps({"count": len(nodes), "memories": nodes}, indent=2)
    if action == "read":
        if not node_id:
            return json.dumps({"error": "node_id is required for action='read'"})
        node = store.read(node_id)
        if node is None:
            return json.dumps({"error": f"Memory node {node_id!r} not found"})
        return json.dumps({**node.to_dict(), "body": node.body}, indent=2)
    if action in {"add", "update"}:
        if not title or not summary:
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
        return json.dumps({"status": "ok", "memory": saved.to_dict()}, indent=2)
    return json.dumps({"error": f"Unknown memory action {action!r}"})
