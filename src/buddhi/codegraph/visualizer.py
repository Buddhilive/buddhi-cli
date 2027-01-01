"""Zero-dependency interactive HTML graph visualizer & architecture report (`buddhi view`)."""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from buddhi.codegraph.store import CodeGraphStore

_PALETTE = [
    "#38bdf8",
    "#34d399",
    "#fbbf24",
    "#f87171",
    "#a78bfa",
    "#fb923c",
    "#2dd4bf",
    "#f472b6",
    "#60a5fa",
    "#a3e635",
    "#e879f9",
    "#facc15",
]


def _render_html(graph_data: dict[str, Any], tours: list[dict[str, Any]], title: str) -> str:
    """Return a self-contained HTML file with zero external CDN dependencies."""
    data_json = json.dumps(graph_data, separators=(",", ":")).replace("</", "<\\/")
    tours_json = json.dumps(tours, separators=(",", ":")).replace("</", "<\\/")
    safe_title = title.replace("<", "&lt;").replace(">", "&gt;")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{safe_title} — Buddhi Graph Explorer</title>
<style>
  :root {{
    --bg: #0b1120; --panel: #111827; --border: #1f2937;
    --text: #e5e7eb; --muted: #9ca3af; --accent: #38bdf8; --god: #f59e0b; --path: #22c55e;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); display: flex; flex-direction: column; height: 100vh; overflow: hidden; }}
  header {{ display: flex; align-items: center; gap: 10px; padding: 8px 14px; background: var(--panel); border-bottom: 1px solid var(--border); flex-wrap: wrap; }}
  header h1 {{ font-size: 14px; font-weight: 600; color: var(--accent); margin-right: 8px; }}
  input, select, button {{ background: #0f172a; color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 5px 9px; font-size: 12px; }}
  button {{ cursor: pointer; }}
  button:hover {{ border-color: var(--accent); }}
  main {{ flex: 1; display: flex; min-height: 0; }}
  aside#sidebar {{ width: 260px; background: var(--panel); border-right: 1px solid var(--border); overflow-y: auto; padding: 10px; font-size: 12px; }}
  aside#inspector {{ width: 290px; background: var(--panel); border-left: 1px solid var(--border); overflow-y: auto; padding: 12px; font-size: 12px; }}
  #canvas-wrap {{ flex: 1; position: relative; min-width: 0; }}
  canvas {{ display: block; width: 100%; height: 100%; cursor: grab; }}
  .section-title {{ font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); margin: 10px 0 6px; }}
  .comm-row {{ display: flex; align-items: center; justify-content: space-between; padding: 4px 6px; border-radius: 4px; cursor: pointer; }}
  .comm-row:hover {{ background: #1e293b; }}
  .dot {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; margin-right: 6px; }}
  .badge {{ font-size: 10px; padding: 1px 5px; border-radius: 99px; background: #1e293b; color: var(--muted); }}
  .god-badge {{ background: #78350f; color: #fde68a; }}
  .meta {{ color: var(--muted); margin-top: 4px; line-height: 1.45; }}
  pre.sig {{ background: #0b1120; padding: 6px; border-radius: 4px; overflow-x: auto; margin-top: 6px; border: 1px solid var(--border); font-size: 11px; }}
  .list-item {{ padding: 2px 0; cursor: pointer; color: var(--accent); }}
  .list-item:hover {{ text-decoration: underline; }}
  #hint {{ position: absolute; bottom: 8px; left: 10px; font-size: 11px; color: var(--muted); background: rgba(17,24,39,.85); padding: 4px 8px; border-radius: 6px; pointer-events: none; }}
</style>
</head>
<body>
<header>
  <h1>Buddhi Graph Explorer</h1>
  <input id="search" type="search" placeholder="Search symbol or file..." aria-label="Search symbols">
  <select id="tour-select" aria-label="Guided tour"><option value="">Guided Tour...</option></select>
  <button id="btn-reset" type="button">Reset View</button>
  <button id="btn-clear-path" type="button">Clear Path</button>
  <span id="stats" class="meta" style="margin:0 0 0 auto;"></span>
</header>
<main>
  <aside id="sidebar">
    <div class="section-title">Communities (click to collapse)</div>
    <div id="comm-list"></div>
  </aside>
  <div id="canvas-wrap">
    <canvas id="c" aria-label="Interactive code graph canvas"></canvas>
    <div id="hint">Click node to inspect · Shift+Click 2 nodes for shortest path · Drag to pan · Scroll to zoom</div>
  </div>
  <aside id="inspector">
    <div class="section-title">Node Inspector</div>
    <div id="inspector-body" class="meta">Select any node on the canvas.</div>
  </aside>
</main>
<script>
const GRAPH = {data_json};
const TOURS = {tours_json};
const PALETTE = {json.dumps(_PALETTE)};

const canvas = document.getElementById("c");
const ctx = canvas.getContext("2d");
const nodes = GRAPH.nodes;
const edges = GRAPH.edges;
const nodeMap = new Map(nodes.map((n, i) => [n.id, i]));
const adj = Array.from({{length: nodes.length}}, () => []);
const outEdges = Array.from({{length: nodes.length}}, () => []);
const inEdges = Array.from({{length: nodes.length}}, () => []);
edges.forEach((e) => {{
  const s = nodeMap.get(e.s), t = nodeMap.get(e.t);
  if (s === undefined || t === undefined) return;
  adj[s].push(t); adj[t].push(s);
  outEdges[s].push({{idx: t, kind: e.k}});
  inEdges[t].push({{idx: s, kind: e.k}});
}});

// Deterministic radial initial layout grouped by community
const commGroups = new Map();
nodes.forEach((n, i) => {{
  const cid = n.c ?? -1;
  if (!commGroups.has(cid)) commGroups.set(cid, []);
  commGroups.get(cid).push(i);
  n.x = 0; n.y = 0; n.vx = 0; n.vy = 0;
}});
const cKeys = Array.from(commGroups.keys());
cKeys.forEach((cid, ci) => {{
  const angle = (2 * Math.PI * ci) / Math.max(1, cKeys.length);
  const cx = Math.cos(angle) * 260, cy = Math.sin(angle) * 260;
  const members = commGroups.get(cid);
  members.forEach((idx, mi) => {{
    const a2 = (2 * Math.PI * mi) / Math.max(1, members.length);
    const r = 18 + Math.sqrt(mi) * 16;
    nodes[idx].x = cx + Math.cos(a2) * r;
    nodes[idx].y = cy + Math.sin(a2) * r;
  }});
}});

// Run lightweight force relaxation steps
for (let step = 0; step < 90; step++) {{
  for (let i = 0; i < nodes.length; i++) {{
    for (let j = i + 1; j < nodes.length; j++) {{
      const dx = nodes[j].x - nodes[i].x, dy = nodes[j].y - nodes[i].y;
      const d2 = dx * dx + dy * dy + 16;
      const f = 140 / d2;
      const fx = dx * f, fy = dy * f;
      nodes[i].vx -= fx; nodes[i].vy -= fy;
      nodes[j].vx += fx; nodes[j].vy += fy;
    }}
  }}
  edges.forEach((e) => {{
    const s = nodeMap.get(e.s), t = nodeMap.get(e.t);
    if (s === undefined || t === undefined) return;
    const dx = nodes[t].x - nodes[s].x, dy = nodes[t].y - nodes[s].y;
    const fx = dx * 0.015, fy = dy * 0.015;
    nodes[s].vx += fx; nodes[s].vy += fy;
    nodes[t].vx -= fx; nodes[t].vy -= fy;
  }});
  nodes.forEach((n) => {{
    n.x += n.vx * 0.35; n.y += n.vy * 0.35;
    n.vx *= 0.6; n.vy *= 0.6;
  }});
}}

let camX = 0, camY = 0, zoom = 1;
let collapsed = new Set();
let selected = null;
let pathStart = null;
let pathNodes = new Set();
let pathEdges = new Set();
let tourNodes = new Set();
let query = "";

function colorFor(c) {{ return PALETTE[Math.abs(c ?? 0) % PALETTE.length]; }}
function resize() {{
  canvas.width = canvas.clientWidth * devicePixelRatio;
  canvas.height = canvas.clientHeight * devicePixelRatio;
  draw();
}}
window.addEventListener("resize", resize);

function worldToScreen(x, y) {{
  return [(x - camX) * zoom + canvas.width / 2, (y - camY) * zoom + canvas.height / 2];
}}
function screenToWorld(sx, sy) {{
  return [(sx * devicePixelRatio - canvas.width / 2) / zoom + camX, (sy * devicePixelRatio - canvas.height / 2) / zoom + camY];
}}

function draw() {{
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  // Edges
  ctx.lineWidth = Math.max(0.8, zoom);
  edges.forEach((e) => {{
    const s = nodeMap.get(e.s), t = nodeMap.get(e.t);
    if (s === undefined || t === undefined) return;
    if (collapsed.has(nodes[s].c ?? -1) || collapsed.has(nodes[t].c ?? -1)) return;
    const key = e.s + "|" + e.t;
    const rev = e.t + "|" + e.s;
    const isPath = pathEdges.has(key) || pathEdges.has(rev);
    ctx.strokeStyle = isPath ? "#22c55e" : "rgba(148,163,184,0.22)";
    ctx.lineWidth = isPath ? 2.8 * devicePixelRatio : 1 * devicePixelRatio;
    const [x1, y1] = worldToScreen(nodes[s].x, nodes[s].y);
    const [x2, y2] = worldToScreen(nodes[t].x, nodes[t].y);
    ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
  }});
  // Nodes
  nodes.forEach((n, i) => {{
    if (collapsed.has(n.c ?? -1)) return;
    const [sx, sy] = worldToScreen(n.x, n.y);
    const hit = !query || n.name.toLowerCase().includes(query) || n.fp.toLowerCase().includes(query);
    const isSel = selected === i;
    const isPath = pathNodes.has(i) || tourNodes.has(n.id);
    const baseR = (n.god ? 9 : 4.5 + Math.min(5, Math.sqrt(n.deg))) * zoom * devicePixelRatio;
    ctx.globalAlpha = hit ? 1.0 : 0.16;
    ctx.beginPath();
    ctx.arc(sx, sy, Math.max(2.5, baseR), 0, Math.PI * 2);
    ctx.fillStyle = isPath ? "#22c55e" : colorFor(n.c);
    ctx.fill();
    if (n.god || isSel || isPath) {{
      ctx.lineWidth = (isSel ? 3 : 2) * devicePixelRatio;
      ctx.strokeStyle = isSel ? "#ffffff" : (n.god ? "#f59e0b" : "#86efac");
      ctx.stroke();
    }}
    if (n.god || isSel || isPath || zoom > 1.35) {{
      ctx.fillStyle = "#f3f4f6";
      ctx.font = `${{Math.max(10, 11 * Math.min(1.4, zoom)) * devicePixelRatio}}px system-ui`;
      ctx.fillText(n.name, sx + baseR + 4, sy + 4);
    }}
  }});
  ctx.globalAlpha = 1.0;
}}

function findShortestPath(startIdx, endIdx) {{
  pathNodes.clear(); pathEdges.clear();
  const prev = new Map([[startIdx, null]]);
  const q = [startIdx];
  while (q.length) {{
    const cur = q.shift();
    if (cur === endIdx) break;
    for (const nxt of adj[cur]) {{
      if (!prev.has(nxt)) {{ prev.set(nxt, cur); q.push(nxt); }}
    }}
  }}
  if (!prev.has(endIdx)) return false;
  let cur = endIdx;
  while (cur !== null) {{
    pathNodes.add(cur);
    const p = prev.get(cur);
    if (p !== null) pathEdges.add(nodes[p].id + "|" + nodes[cur].id);
    cur = p;
  }}
  return true;
}}

function inspect(idx) {{
  selected = idx;
  const n = nodes[idx];
  const callers = inEdges[idx].slice(0, 12).map((e) => `<div class="list-item" data-idx="${{e.idx}}">&larr; ${{nodes[e.idx].name}} (${{e.kind}})</div>`).join("") || "<div>None</div>";
  const callees = outEdges[idx].slice(0, 12).map((e) => `<div class="list-item" data-idx="${{e.idx}}">&rarr; ${{nodes[e.idx].name}} (${{e.kind}})</div>`).join("") || "<div>None</div>";
  document.getElementById("inspector-body").innerHTML = `
    <div style="font-size:14px;font-weight:600;">${{n.name}} ${{n.god ? '<span class="badge god-badge">GOD</span>' : ''}}</div>
    <div class="meta">${{n.kind}} · ${{n.fp}}:${{n.line}}<br>Community: c${{n.c ?? '?'}} · Degree: ${{n.deg}} · ~${{n.tok}} tok</div>
    ${{n.sig ? `<pre class="sig">${{n.sig.replace(/</g,'&lt;')}}</pre>` : ''}}
    <div class="section-title">Callers (${{inEdges[idx].length}})</div>${{callers}}
    <div class="section-title">Callees (${{outEdges[idx].length}})</div>${{callees}}
  `;
  document.querySelectorAll("#inspector-body .list-item").forEach((el) => {{
    el.onclick = () => {{ inspect(Number(el.dataset.idx)); draw(); }};
  }});
  draw();
}}

// Sidebar communities
document.getElementById("stats").textContent = `${{nodes.length}} nodes · ${{edges.length}} edges · ${{GRAPH.communities.length}} communities`;
const commList = document.getElementById("comm-list");
GRAPH.communities.forEach((c) => {{
  const row = document.createElement("div");
  row.className = "comm-row";
  row.innerHTML = `<span><span class="dot" style="background:${{colorFor(c.id)}}"></span>${{c.label}}</span><span class="badge">${{c.node_count}}</span>`;
  row.onclick = () => {{
    if (collapsed.has(c.id)) collapsed.delete(c.id); else collapsed.add(c.id);
    row.style.opacity = collapsed.has(c.id) ? "0.45" : "1";
    draw();
  }};
  commList.appendChild(row);
}});

// Tours dropdown
const tourSel = document.getElementById("tour-select");
TOURS.forEach((t, i) => {{
  const opt = document.createElement("option");
  opt.value = String(i); opt.textContent = t.title;
  tourSel.appendChild(opt);
}});
tourSel.onchange = () => {{
  tourNodes.clear(); pathEdges.clear();
  if (tourSel.value === "") {{ draw(); return; }}
  const t = TOURS[Number(tourSel.value)];
  t.steps.forEach((s, i) => {{
    tourNodes.add(s.id);
    if (i > 0) pathEdges.add(t.steps[i - 1].id + "|" + s.id);
  }});
  if (t.steps.length && nodeMap.has(t.steps[0].id)) inspect(nodeMap.get(t.steps[0].id));
  draw();
}};

// Search & buttons
document.getElementById("search").oninput = (e) => {{ query = e.target.value.trim().toLowerCase(); draw(); }};
document.getElementById("btn-reset").onclick = () => {{ camX = 0; camY = 0; zoom = 1; draw(); }};
document.getElementById("btn-clear-path").onclick = () => {{ pathStart = null; pathNodes.clear(); pathEdges.clear(); tourNodes.clear(); tourSel.value = ""; draw(); }};

// Pointer pan/zoom/select
let dragging = false, moved = false, lastX = 0, lastY = 0;
canvas.onmousedown = (e) => {{ dragging = true; moved = false; lastX = e.clientX; lastY = e.clientY; }};
window.onmouseup = () => {{ dragging = false; }};
window.onmousemove = (e) => {{
  if (!dragging) return;
  const dx = e.clientX - lastX, dy = e.clientY - lastY;
  if (Math.abs(dx) > 2 || Math.abs(dy) > 2) moved = true;
  camX -= (dx * devicePixelRatio) / zoom;
  camY -= (dy * devicePixelRatio) / zoom;
  lastX = e.clientX; lastY = e.clientY;
  draw();
}};
canvas.onwheel = (e) => {{
  e.preventDefault();
  zoom = Math.max(0.25, Math.min(4.0, zoom * (e.deltaY < 0 ? 1.12 : 0.89)));
  draw();
}};
canvas.onclick = (e) => {{
  if (moved) return;
  const rect = canvas.getBoundingClientRect();
  const [wx, wy] = screenToWorld(e.clientX - rect.left, e.clientY - rect.top);
  let best = null, bestD = 18 / zoom;
  nodes.forEach((n, i) => {{
    if (collapsed.has(n.c ?? -1)) return;
    const d = Math.hypot(n.x - wx, n.y - wy);
    if (d < bestD) {{ bestD = d; best = i; }}
  }});
  if (best === null) return;
  if (e.shiftKey && pathStart !== null && pathStart !== best) {{
    findShortestPath(pathStart, best);
    pathStart = null;
  }} else {{
    pathStart = best;
  }}
  inspect(best);
}};

resize();
</script>
</body>
</html>
"""


def generate_visual_report(
    repo_root: Path,
    db_path: Path,
    *,
    max_nodes: int = 350,
) -> dict[str, Any]:
    """Generate self-contained `.buddhi/graph.html` and `.buddhi/GRAPH_REPORT.md`."""
    store = CodeGraphStore(db_path)
    nodes, edges = store.load_all_nodes_edges()
    communities = store.list_communities(top_n=30)

    # Filter to meaningful code/config nodes for a crisp interactive visualization
    eligible = [n for n in nodes if n.kind not in {"project", "folder", "package", "module"}]
    deg_in: Counter[str] = Counter()
    deg_total: Counter[str] = Counter()
    for e in edges:
        if e.kind == "member_of":
            continue
        deg_total[e.source_id] += 1
        deg_total[e.target_id] += 1
        deg_in[e.target_id] += 1

    eligible.sort(key=lambda n: deg_total[n.id], reverse=True)
    shown = eligible[:max_nodes]
    shown_ids = {n.id for n in shown}

    god_cutoff = max(1, math.ceil(len(shown) * 0.05))
    god_ids = {n.id for n in sorted(shown, key=lambda n: deg_in[n.id], reverse=True)[:god_cutoff]}

    graph_nodes = [
        {
            "id": n.id,
            "name": n.name,
            "kind": n.kind,
            "fp": n.file_path,
            "line": n.start_line,
            "c": n.community_id if n.community_id is not None else -1,
            "deg": deg_total[n.id],
            "god": n.id in god_ids,
            "tok": max(1, (n.end_line - n.start_line + 1) * 10),
            "sig": (n.signature or "")[:160],
        }
        for n in shown
    ]
    graph_edges = [
        {"s": e.source_id, "t": e.target_id, "k": e.kind}
        for e in edges
        if e.source_id in shown_ids and e.target_id in shown_ids and e.kind != "member_of"
    ]

    # Load existing tours.json if present for the Guided Tour overlay
    tours: list[dict[str, Any]] = []
    tours_file = repo_root / ".buddhi" / "tours.json"
    if tours_file.is_file():
        try:
            loaded = json.loads(tours_file.read_text(encoding="utf-8"))
            tours = list(loaded.get("tours") or [])
        except (OSError, ValueError):
            tours = []

    out_dir = repo_root / ".buddhi"
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / "graph.html"
    report_path = out_dir / "GRAPH_REPORT.md"

    html = _render_html(
        {"nodes": graph_nodes, "edges": graph_edges, "communities": communities},
        tours,
        repo_root.name,
    )
    html_path.write_text(html, encoding="utf-8")

    # Build GRAPH_REPORT.md (communities, god nodes, orphan files, cross-module coupling)
    file_nodes = [n for n in nodes if n.kind == "file"]
    orphan_files = sorted(n.file_path for n in file_nodes if deg_in[n.id] == 0 and deg_total[n.id] <= 1)

    node_comm = {n.id: n.community_id for n in nodes if n.community_id is not None}
    cross_coupling: Counter[tuple[int, int]] = Counter()
    for e in edges:
        if e.kind in {"calls", "imports", "inherits"}:
            c1 = node_comm.get(e.source_id)
            c2 = node_comm.get(e.target_id)
            if c1 is not None and c2 is not None and c1 != c2:
                pair = (min(c1, c2), max(c1, c2))
                cross_coupling[pair] += 1

    md = [
        f"# Graph Report — {repo_root.name}",
        "",
        f"- **Total Nodes:** {len(nodes):,}",
        f"- **Total Edges:** {len(edges):,}",
        f"- **Communities:** {len(communities)}",
        f"- **Visualized Nodes:** {len(graph_nodes)} (top by degree)",
        "",
        "## God Nodes (top 5% by in-degree)",
        "",
    ]
    god_list = [n for n in shown if n.id in god_ids]
    for n in sorted(god_list, key=lambda x: deg_in[x.id], reverse=True)[:15]:
        md.append(f"- **{n.name}** (`{n.kind}`, `{n.file_path}:{n.start_line}`) — in-degree `{deg_in[n.id]}`, total `{deg_total[n.id]}`")

    md.extend(["", "## Communities", ""])
    for c in communities[:15]:
        md.append(
            f"- **c{c['id']} {c['label']}** — `{c['node_count']}` nodes, cohesion `{c['cohesion']:.2f}`"
        )

    md.extend(["", "## Cross-Community Coupling", ""])
    if cross_coupling:
        for (c1, c2), cnt in cross_coupling.most_common(10):
            md.append(f"- `c{c1}` ↔ `c{c2}`: `{cnt}` edge(s)")
    else:
        md.append("_No cross-community edges detected._")

    md.extend(["", "## Orphan Files", ""])
    if orphan_files:
        for fp in orphan_files[:25]:
            md.append(f"- `{fp}`")
    else:
        md.append("_None detected._")

    report_path.write_text("\n".join(md) + "\n", encoding="utf-8")
    _ = defaultdict
    return {
        "html_path": str(html_path),
        "report_path": str(report_path),
        "nodes_shown": len(graph_nodes),
        "edges_shown": len(graph_edges),
        "communities": len(communities),
        "god_nodes": len(god_ids),
    }
