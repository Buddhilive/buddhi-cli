"""Pre-compiled guided execution tours (`buddhi tour`)."""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path
from typing import Any

from buddhi.codegraph.store import CodeGraphStore


def _is_entry_point(node: dict[str, Any]) -> bool:
    kind = str(node.get("kind") or "")
    name = str(node.get("name") or "")
    fp = str(node.get("file_path") or "")
    if kind == "route":
        return True
    if kind not in {"function", "method"}:
        return False
    if name in {"main", "cli", "app", "entrypoint"}:
        return True
    if name.endswith("_command") or name.startswith(("cmd_", "handle_", "run_")):
        return True
    if fp.endswith(("cli/app.py", "mcp/server.py")) and not name.startswith("_"):
        return True
    return False


def _trace_chain(
    start_id: str,
    adj_out: dict[str, list[tuple[str, float, str]]],
    node_by_id: dict[str, dict[str, Any]],
    *,
    max_steps: int = 8,
    min_confidence: float = 0.6,
) -> list[dict[str, Any]]:
    """Bounded BFS/DFS along high-confidence CALLS edges to build a readable execution chain."""
    chain_ids: list[str] = [start_id]
    visited: set[str] = {start_id}
    queue: deque[tuple[str, int]] = deque([(start_id, 0)])

    while queue and len(chain_ids) < max_steps:
        cur, depth = queue.popleft()
        if depth >= 4:
            continue
        outs = sorted(
            (e for e in adj_out.get(cur, []) if e[1] >= min_confidence),
            key=lambda e: e[1],
            reverse=True,
        )
        for tgt, _conf, _kind in outs:
            if tgt in visited or tgt not in node_by_id:
                continue
            tgt_node = node_by_id[tgt]
            if str(tgt_node.get("kind") or "") in {"project", "folder", "package", "file"}:
                continue
            visited.add(tgt)
            chain_ids.append(tgt)
            queue.append((tgt, depth + 1))
            if len(chain_ids) >= max_steps:
                break

    steps: list[dict[str, Any]] = []
    for idx, nid in enumerate(chain_ids, start=1):
        n = node_by_id[nid]
        steps.append(
            {
                "step": idx,
                "id": nid,
                "name": str(n.get("name") or nid),
                "kind": str(n.get("kind") or ""),
                "file_path": str(n.get("file_path") or ""),
                "start_line": int(n.get("start_line") or 1),
                "end_line": int(n.get("end_line") or 1),
                "signature": str(n.get("signature") or ""),
            }
        )
    return steps


def generate_tours(
    repo_root: Path,
    db_path: Path,
    *,
    max_tours: int = 12,
    max_steps: int = 8,
    min_confidence: float = 0.6,
) -> dict[str, Any]:
    """Build `.buddhi/tours.json` and `.buddhi/TOURS.md` from high-confidence CALLS edges."""
    store = CodeGraphStore(db_path)
    nodes, edges = store.load_all_nodes_edges()
    node_by_id: dict[str, dict[str, Any]] = {
        n.id: {
            "id": n.id,
            "kind": n.kind,
            "name": n.name,
            "file_path": n.file_path,
            "start_line": n.start_line,
            "end_line": n.end_line,
            "signature": n.signature,
        }
        for n in nodes
    }

    adj_out: dict[str, list[tuple[str, float, str]]] = {}
    for e in edges:
        if e.kind in {"calls", "async_calls", "http_calls"}:
            adj_out.setdefault(e.source_id, []).append(
                (e.target_id, float(e.confidence_score), e.kind)
            )

    entry_candidates = [d for d in node_by_id.values() if _is_entry_point(d)]
    # Prioritize entry points with more outgoing calls
    entry_candidates.sort(key=lambda d: len(adj_out.get(d["id"], [])), reverse=True)

    tours: list[dict[str, Any]] = []
    seen_starts: set[str] = set()
    for ep in entry_candidates:
        ep_id = ep["id"]
        if ep_id in seen_starts:
            continue
        seen_starts.add(ep_id)
        steps = _trace_chain(
            ep_id,
            adj_out,
            node_by_id,
            max_steps=max_steps,
            min_confidence=min_confidence,
        )
        if len(steps) < 2:
            continue
        tours.append(
            {
                "id": f"tour-{len(tours) + 1}",
                "title": f"{ep['name']} ({ep['file_path']})",
                "entry_id": ep_id,
                "entry_kind": ep["kind"],
                "steps": steps,
            }
        )
        if len(tours) >= max_tours:
            break

    out_dir = repo_root / ".buddhi"
    out_dir.mkdir(parents=True, exist_ok=True)
    tours_json_path = out_dir / "tours.json"
    tours_md_path = out_dir / "TOURS.md"

    payload = {
        "repo_root": str(repo_root),
        "tour_count": len(tours),
        "tours": tours,
    }
    tours_json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    md_lines = [
        f"# Guided Code Tours — {repo_root.name}",
        "",
        f"Auto-generated from high-confidence `calls` edges (`{len(tours)}` tours).",
        "",
    ]
    if not tours:
        md_lines.append("_No multi-step execution chains detected yet. Run `buddhi sync` first._")
    for t in tours:
        md_lines.append(f"## {t['title']}")
        md_lines.append("")
        for s in t["steps"]:
            loc = f"`{s['file_path']}:{s['start_line']}`"
            sig = f" — `{s['signature'][:100]}`" if s["signature"] else ""
            md_lines.append(f"{s['step']}. **{s['name']}** ({s['kind']}, {loc}){sig}")
        md_lines.append("")

    tours_md_path.write_text("\n".join(md_lines), encoding="utf-8")
    return {
        "tour_count": len(tours),
        "tours_json": str(tours_json_path),
        "tours_md": str(tours_md_path),
    }
