"""High-level typed topology, traversal, call-path, architecture & diff-impact queries."""

from __future__ import annotations

import subprocess
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from buddhi.codegraph.builder import build_code_graph, detect_dirty_files
from buddhi.codegraph.registry import delete_project as registry_delete_project
from buddhi.codegraph.registry import list_projects as registry_list_projects
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.tokens import estimate_tokens


def _format_tree_lines(
    root_id: str,
    children_map: dict[str, list[tuple[str, str, float]]],
    nodes_map: dict[str, dict[str, Any]],
    *,
    max_depth: int,
    token_budget: int,
) -> tuple[str, bool, int]:
    """Serialize a directed subgraph as an indented spatial tree within token_budget."""
    lines: list[str] = []
    used_tokens = 0
    truncated = False
    visited_stack: set[str] = set()

    def _label(nid: str, edge_info: tuple[str, float] | None = None) -> str:
        n = nodes_map.get(nid)
        if not n:
            return f"{nid}"
        loc = ""
        if n.get("file_path"):
            sl = n.get("start_line") or 1
            loc = f" @ {n['file_path']}:{sl}"
        prefix = f"-[{edge_info[0]} {edge_info[1]:.2f}]-> " if edge_info else ""
        return f"{prefix}[{n['kind']}] {n['name']}{loc}"

    def _dfs(nid: str, depth: int, edge_info: tuple[str, float] | None) -> None:
        nonlocal used_tokens, truncated
        if truncated:
            return
        line = ("  " * depth) + _label(nid, edge_info)
        cost = estimate_tokens(line + "\n")
        if used_tokens + cost > token_budget and lines:
            truncated = True
            return
        lines.append(line)
        used_tokens += cost
        if depth >= max_depth or nid in visited_stack:
            return
        visited_stack.add(nid)
        for child_id, rel, conf in children_map.get(nid, ()):
            _dfs(child_id, depth + 1, (rel, conf))
            if truncated:
                break
        visited_stack.discard(nid)

    _dfs(root_id, 0, None)
    if truncated:
        lines.append("... [truncated for token budget]")
    return "\n".join(lines), truncated, used_tokens


def traverse_bfs(
    store: CodeGraphStore,
    start: str,
    *,
    node_kinds: list[str] | None = None,
    edge_kinds: list[str] | None = None,
    max_depth: int = 3,
    min_confidence: float = 0.5,
    direction: str = "out",
    token_budget: int = 1200,
    max_nodes: int = 60,
) -> dict[str, Any]:
    """Single-action type- & relation-aware BFS formatted as an indented tree (REQ-4.2)."""
    anchor = store.find_symbol(start)
    if anchor is None:
        hits = store.search_fts(start, limit=1)
        if not hits:
            return {"error": f"Start symbol not found: {start!r}"}
        anchor = hits[0]

    root_id = str(anchor["id"])
    allowed_types = {k.lower() for k in node_kinds} if node_kinds else None
    visited: set[str] = {root_id}
    children_map: dict[str, list[tuple[str, str, float]]] = defaultdict(list)
    queue: deque[tuple[str, int]] = deque([(root_id, 0)])
    discovered_ids: set[str] = {root_id}

    while queue and len(visited) < max_nodes:
        cur_id, depth = queue.popleft()
        if depth >= max_depth:
            continue
        edges = store.get_neighbors(
            [cur_id],
            edge_kinds=edge_kinds,
            min_confidence=min_confidence,
            direction=direction,
            limit=40,
        )
        # Batch-fetch candidate neighbors to apply type filter
        cand_ids = [
            str(e["target_id"]) if str(e["source_id"]) == cur_id else str(e["source_id"])
            for e in edges
        ]
        c_nodes = store.get_nodes_by_ids(cand_ids)
        for e, nbr_id in zip(edges, cand_ids, strict=False):
            if nbr_id in visited:
                continue
            nbr = c_nodes.get(nbr_id)
            if nbr is None:
                continue
            if allowed_types and str(nbr["kind"]).lower() not in allowed_types:
                continue
            visited.add(nbr_id)
            discovered_ids.add(nbr_id)
            children_map[cur_id].append((nbr_id, str(e["kind"]), float(e["confidence_score"])))
            queue.append((nbr_id, depth + 1))
            if len(visited) >= max_nodes:
                break

    nodes_map = store.get_nodes_by_ids(list(discovered_ids))
    tree_text, truncated, est_tok = _format_tree_lines(
        root_id,
        children_map,
        nodes_map,
        max_depth=max_depth,
        token_budget=token_budget,
    )
    return {
        "action": "traverse_bfs",
        "start": root_id,
        "node_count": len(visited),
        "estimated_tokens": est_tok,
        "budget_exceeded": truncated,
        "tree": tree_text,
    }


def trace_call_path(
    store: CodeGraphStore,
    source: str,
    target: str | None = None,
    *,
    max_depth: int = 5,
    min_confidence: float = 0.5,
    direction: str = "out",
) -> dict[str, Any]:
    """Trace multi-hop call paths from `source` (and optionally to `target`)."""
    src_node = store.find_symbol(source)
    if src_node is None:
        hits = store.search_fts(source, limit=1)
        if not hits:
            return {"error": f"Source symbol not found: {source!r}"}
        src_node = hits[0]
    src_id = str(src_node["id"])

    tgt_id: str | None = None
    if target:
        tgt_node = store.find_symbol(target)
        if tgt_node is None:
            hits = store.search_fts(target, limit=1)
            if not hits:
                return {"error": f"Target symbol not found: {target!r}"}
            tgt_node = hits[0]
        tgt_id = str(tgt_node["id"])

    call_kinds = ["calls", "async_calls", "http_calls"]
    queue: deque[list[tuple[str, str, float]]] = deque([[(src_id, "start", 1.0)]])
    visited: set[str] = {src_id}
    paths: list[list[dict[str, Any]]] = []

    while queue and len(paths) < 5:
        path = queue.popleft()
        cur_id = path[-1][0]
        if len(path) - 1 >= max_depth:
            if tgt_id is None:
                paths.append(_materialize_path(store, path))
            continue
        edges = store.get_neighbors(
            [cur_id],
            edge_kinds=call_kinds,
            min_confidence=min_confidence,
            direction=direction,
            limit=25,
        )
        progressed = False
        for e in edges:
            nbr_id = str(e["target_id"]) if str(e["source_id"]) == cur_id else str(e["source_id"])
            if nbr_id in {p[0] for p in path}:
                continue
            new_path = [*path, (nbr_id, str(e["kind"]), float(e["confidence_score"]))]
            if tgt_id and nbr_id == tgt_id:
                paths.append(_materialize_path(store, new_path))
                progressed = True
                continue
            if nbr_id not in visited:
                visited.add(nbr_id)
                queue.append(new_path)
                progressed = True
        if tgt_id is None and not progressed and len(path) > 1:
            paths.append(_materialize_path(store, path))

    return {
        "action": "trace_call_path",
        "source": src_id,
        "target": tgt_id,
        "path_count": len(paths),
        "paths": paths,
    }


def _materialize_path(
    store: CodeGraphStore,
    path: list[tuple[str, str, float]],
) -> list[dict[str, Any]]:
    nmap = store.get_nodes_by_ids([p[0] for p in path])
    out: list[dict[str, Any]] = []
    for nid, rel, conf in path:
        n = nmap.get(nid, {})
        out.append(
            {
                "id": nid,
                "name": n.get("name", nid),
                "file_path": n.get("file_path", ""),
                "start_line": n.get("start_line"),
                "edge": rel,
                "confidence": conf,
            }
        )
    return out


def detect_changes(
    store: CodeGraphStore,
    repo_root: Path,
    *,
    base_ref: str | None = None,
    min_confidence: float = 0.5,
) -> dict[str, Any]:
    """Compute git diff changed files and their 1-hop blast-radius callers/dependents."""
    changed_files: list[str] = []
    if (repo_root / ".git").exists():
        cmd = ["git", "diff", "--name-only"]
        if base_ref:
            cmd.append(base_ref)
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                timeout=3.0,
                check=False,
            )
            if proc.returncode == 0:
                changed_files = sorted(
                    {
                        line.strip().replace("\\", "/")
                        for line in proc.stdout.splitlines()
                        if line.strip()
                    }
                )
        except (OSError, subprocess.SubprocessError):
            pass

    if not changed_files:
        return {
            "action": "detect_changes",
            "changed_files": [],
            "affected_symbols": [],
            "impacted_callers": [],
        }

    affected = store.get_nodes_in_files(changed_files)
    aff_ids = [str(n["id"]) for n in affected]
    inbound = store.get_neighbors(
        aff_ids,
        edge_kinds=["calls", "async_calls", "imports", "inherits", "implements", "tests"],
        min_confidence=min_confidence,
        direction="in",
        limit=100,
    )
    caller_ids = sorted({str(e["source_id"]) for e in inbound} - set(aff_ids))
    callers_map = store.get_nodes_by_ids(caller_ids)
    impacted_files = sorted(
        {str(n.get("file_path", "")) for n in callers_map.values() if n.get("file_path")}
    )
    return {
        "action": "detect_changes",
        "changed_files": changed_files,
        "affected_symbol_count": len(affected),
        "impacted_file_count": len(impacted_files),
        "impacted_files": impacted_files[:30],
        "impacted_callers": [
            {
                "id": cid,
                "name": n.get("name"),
                "kind": n.get("kind"),
                "file_path": n.get("file_path"),
                "start_line": n.get("start_line"),
            }
            for cid, n in list(callers_map.items())[:25]
        ],
    }


def get_architecture(
    store: CodeGraphStore,
    *,
    token_budget: int = 1200,
    top_n: int = 20,
) -> dict[str, Any]:
    """Community/module overview with two-level module-then-file fallback under budget (REQ-4.4)."""
    stats = store.stats()
    communities = store.list_communities(top_n=top_n)
    gods = store.god_nodes(top_n=10)

    # Full detail lines (level 1: communities + top files)
    full_lines = [
        f"Community {c['id']} [{c['label']}]: {c['node_count']} nodes, "
        f"cohesion={c['cohesion']}, files={', '.join(c['top_files'][:3])}"
        for c in communities
    ]
    full_text = "\n".join(full_lines)
    if estimate_tokens(full_text) <= token_budget:
        return {
            "action": "architecture",
            "mode": "full",
            "stats": stats,
            "communities": communities,
            "hubs": gods,
            "estimated_tokens": estimate_tokens(full_text),
            "budget_exceeded": False,
        }

    # Two-level fallback (level 2: compact module labels only)
    compact_comms = [
        {
            "id": c["id"],
            "label": c["label"],
            "node_count": c["node_count"],
            "cohesion": c["cohesion"],
        }
        for c in communities[: min(12, len(communities))]
    ]
    return {
        "action": "architecture",
        "mode": "module_summary",
        "stats": stats,
        "communities": compact_comms,
        "hubs": gods[:5],
        "budget_exceeded": True,
        "hint": (
            "Full file outlines exceeded token_budget; query specific modules via traverse_bfs."
        ),
    }


def run_graph_action(
    db_path: Path,
    action: str,
    *,
    top_n: int = 10,
    repo_root: Path | None = None,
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
) -> dict[str, Any]:
    """Dispatch typed high-level actions on the per-repo code graph."""
    store = CodeGraphStore(db_path)

    if action == "stats":
        return store.stats()
    if action == "god_nodes":
        return {"action": "god_nodes", "nodes": store.god_nodes(top_n=top_n)}
    if action == "schema":
        return {"action": "schema", **store.schema_summary()}
    if action == "architecture":
        return get_architecture(store, token_budget=token_budget, top_n=top_n)
    if action == "traverse_bfs":
        if not start:
            return {"error": "start symbol is required for action='traverse_bfs'"}
        return traverse_bfs(
            store,
            start,
            node_kinds=node_kinds,
            edge_kinds=edge_kinds,
            max_depth=max_depth,
            min_confidence=min_confidence,
            direction=direction,
            token_budget=token_budget,
        )
    if action == "trace_call_path":
        if not start:
            return {"error": "start symbol is required for action='trace_call_path'"}
        return trace_call_path(
            store,
            start,
            target,
            max_depth=max_depth,
            min_confidence=min_confidence,
            direction=direction,
        )
    if action == "detect_changes":
        root = repo_root or db_path.parent.parent.parent
        return detect_changes(store, root, base_ref=base_ref, min_confidence=min_confidence)
    if action == "index":
        root = repo_root or db_path.parent.parent.parent
        return build_code_graph(root, db_path=db_path, incremental=incremental)
    if action == "status":
        root = repo_root or db_path.parent.parent.parent
        return {
            "action": "status",
            **store.stats(),
            "freshness": detect_dirty_files(root, db_path),
        }
    if action == "list_projects":
        items = registry_list_projects()
        return {"action": "list_projects", "count": len(items), "projects": items}
    if action == "delete_project":
        if not project:
            return {"error": "project (repo_id or path) is required for action='delete_project'"}
        return {"action": "delete_project", **registry_delete_project(project)}

    return {
        "error": f"Unknown action {action!r}",
        "supported_actions": [
            "stats",
            "god_nodes",
            "schema",
            "architecture",
            "traverse_bfs",
            "trace_call_path",
            "detect_changes",
            "index",
            "status",
            "list_projects",
            "delete_project",
        ],
    }
