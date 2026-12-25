---
name: code-navigation
description: Graph-first, token-efficient codebase navigation via Buddhi MCP: lexically anchored k-hop search, typed BFS trees, call-path tracing, and diff impact analysis.
version: 2.0.0
---

# code-navigation

Use Buddhi's local SQLite code graph (`tree-graph.db`) before reading full source files or running broad grep loops.

## Workflow

1. **Start with Architecture**: For unfamiliar repos, call `buddhi_graph(action="architecture")` to get Louvain communities and hub nodes.
2. **Lexically Anchored Search**: Call `buddhi_search(query="...", mode="graph", k_hops=2, min_confidence=0.5, token_budget=1200)`. If `abstained: true`, retry with `mode="text"` or broader symbol terms.
3. **Targeted Structural Queries**:
   - Type- & relation-filtered tree: `buddhi_graph(action="traverse_bfs", start="Symbol", node_kinds=["class","function","method"], edge_kinds=["calls","inherits"], max_depth=3)`
   - Call chain: `buddhi_graph(action="trace_call_path", start="Caller", target="Callee")`
   - Change blast radius: `buddhi_graph(action="detect_changes")`
4. **Exact Implementation Slices**: Call `buddhi_read(path="...", symbol="...")` or explicit `start_line`/`end_line` only when you need exact code lines.
5. **Budget Overflow Delegation**: When a graph response sets `budget_exceeded: true` or requires exploring many modules, delegate exploration to a lightweight read-only subagent (`research`) instructed to return compact `file:line` citations only.
6. **Stale Graph**: If a response reports `stale: true`, call `buddhi_graph(action="index")` to refresh incrementally.
