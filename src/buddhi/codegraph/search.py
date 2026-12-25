"""Lexically anchored graph retrieval (LARGER-style) with tree output & text fallback."""

from __future__ import annotations

import os
from collections import defaultdict
from pathlib import Path
from typing import Any

from buddhi.codegraph.languages import IGNORED_DIRS, detect_language
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.tokens import estimate_tokens


def search_code(
    db_path: Path,
    query: str,
    *,
    top_n: int = 5,
    mode: str = "graph",
    k_hops: int = 2,
    min_confidence: float = 0.5,
    token_budget: int = 1200,
    node_kinds: list[str] | None = None,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Search the code graph via lexically anchored k-hop expansion or full-text fallback."""
    if mode == "text":
        root = repo_root or db_path.parent.parent.parent
        return _search_text_fallback(root, query, top_n=top_n, token_budget=token_budget)

    store = CodeGraphStore(db_path)
    anchors = store.search_fts(query, limit=max(1, top_n), node_kinds=node_kinds)
    if not anchors:
        # Selective abstention (REQ-4.4): avoid injecting noisy tokens when nothing matches
        return {
            "query": query,
            "mode": "graph",
            "count": 0,
            "abstained": True,
            "budget_exceeded": False,
            "results": [],
            "tree": "",
        }

    # Build community priors from lexical anchors
    anchor_comms: dict[int, int] = defaultdict(int)
    for a in anchors:
        cid = a.get("community_id")
        if cid is not None:
            anchor_comms[int(cid)] += 1

    # Expand confidence-filtered k-hop neighborhood around anchor nodes
    expanded_edges: list[dict[str, Any]] = []
    seen_nodes: set[str] = {str(a["id"]) for a in anchors}
    frontier: list[str] = list(seen_nodes)
    if k_hops > 0:
        for _hop in range(min(k_hops, 4)):
            if not frontier or len(seen_nodes) >= max(20, top_n * 6):
                break
            nbr_edges = store.get_neighbors(
                frontier,
                edge_kinds=[
                    "calls",
                    "async_calls",
                    "http_calls",
                    "imports",
                    "inherits",
                    "implements",
                    "tests",
                ],
                min_confidence=min_confidence,
                direction="both",
                limit=40,
            )
            next_frontier: list[str] = []
            for e in nbr_edges:
                expanded_edges.append(e)
                for end in (str(e["source_id"]), str(e["target_id"])):
                    if end not in seen_nodes:
                        seen_nodes.add(end)
                        next_frontier.append(end)
            frontier = next_frontier[:20]

    nodes_map = store.get_nodes_by_ids(list(seen_nodes))

    # Build adjacency weighted by confidence * community prior
    adj: dict[str, list[tuple[str, str, float]]] = defaultdict(list)
    for e in expanded_edges:
        src, tgt = str(e["source_id"]), str(e["target_id"])
        conf = float(e["confidence_score"])
        tgt_comm = (nodes_map.get(tgt) or {}).get("community_id")
        prior = 1.2 if (tgt_comm is not None and int(tgt_comm) in anchor_comms) else 1.0
        score = conf * prior
        adj[src].append((tgt, str(e["kind"]), score))

    for src in adj:
        adj[src].sort(key=lambda item: item[2], reverse=True)

    # Render compact indented tree under strict token_budget
    lines: list[str] = []
    used_tokens = 0
    budget_exceeded = False
    rendered: set[str] = set()

    for a in anchors:
        aid = str(a["id"])
        line = f"[{a['kind']}] {a['name']} @ {a.get('file_path', '')}:{a.get('start_line', 1)}"
        sig = str(a.get("signature") or "").strip()
        if sig:
            line += f" | {sig[:100]}"
        cost = estimate_tokens(line + "\n")
        if used_tokens + cost > token_budget and lines:
            budget_exceeded = True
            break
        lines.append(line)
        used_tokens += cost
        rendered.add(aid)

        for nbr_id, rel, score in adj.get(aid, ())[:5]:
            if nbr_id in rendered:
                continue
            nbr = nodes_map.get(nbr_id)
            if not nbr:
                continue
            sub = (
                f"  -[{rel} {min(1.0, score):.2f}]-> [{nbr['kind']}] {nbr['name']} "
                f"@ {nbr.get('file_path', '')}:{nbr.get('start_line', 1)}"
            )
            sub_cost = estimate_tokens(sub + "\n")
            if used_tokens + sub_cost > token_budget:
                budget_exceeded = True
                break
            lines.append(sub)
            used_tokens += sub_cost
            rendered.add(nbr_id)
        if budget_exceeded:
            break

    if budget_exceeded:
        lines.append("... [truncated for token budget]")

    return {
        "query": query,
        "mode": "graph",
        "count": len(anchors),
        "expanded_node_count": len(rendered),
        "abstained": False,
        "estimated_tokens": used_tokens,
        "budget_exceeded": budget_exceeded,
        "results": anchors,
        "tree": "\n".join(lines),
    }


def _search_text_fallback(
    repo_root: Path,
    query: str,
    *,
    top_n: int = 10,
    token_budget: int = 1200,
) -> dict[str, Any]:
    """Bounded case-insensitive substring fallback search inside repo root."""
    needle = query.strip().casefold()
    if not needle:
        return {"query": query, "mode": "text", "count": 0, "abstained": True, "results": []}

    matches: list[dict[str, Any]] = []
    used_tokens = 0
    truncated = False

    for dirpath, dirnames, filenames in os.walk(repo_root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        cur = Path(dirpath)
        for fname in sorted(filenames):
            fpath = cur / fname
            if detect_language(fpath) is None:
                continue
            try:
                text = fpath.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            rel = fpath.relative_to(repo_root).as_posix()
            for idx, line in enumerate(text.splitlines(), start=1):
                if needle in line.casefold():
                    snippet = line.strip()[:160]
                    cost = estimate_tokens(f"{rel}:{idx}: {snippet}\n")
                    if used_tokens + cost > token_budget and matches:
                        truncated = True
                        break
                    matches.append({"file_path": rel, "line": idx, "snippet": snippet})
                    used_tokens += cost
                    if len(matches) >= top_n * 3:
                        truncated = True
                        break
            if truncated:
                break
        if truncated:
            break

    return {
        "query": query,
        "mode": "text",
        "count": len(matches),
        "abstained": len(matches) == 0,
        "estimated_tokens": used_tokens,
        "budget_exceeded": truncated,
        "results": matches,
    }
