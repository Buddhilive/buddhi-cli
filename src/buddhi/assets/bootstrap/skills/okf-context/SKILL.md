---
name: okf-context
description: Use the codebase's Buddhi MCP code-graph and OKF memory tools as the first source of truth before reading raw source files.
when_to_use: "Whenever you need to explain, navigate, search, or reason about how this codebase works, before grepping or reading raw source files."
version: 2.0.0
---

# Prefer Buddhi MCP code-graph & memory tools over reading raw source

A connected Buddhi MCP server provides graph-aware code search, focused file reading,
and Open Knowledge Format (OKF) project memory under `.agents/memory/`. Reading these
first is cheaper and more reliable than deriving understanding from raw source every time.

## How to use it

1. **Check project memory**: Call `buddhi_memory(action="list")` or `buddhi_memory(action="search", query="...")` to recall relevant conventions, decisions, and feedback.
2. **Query the code graph via MCP tools**:
   - **`buddhi_graph(action="architecture")`**: Get community clusters and hub nodes.
   - **`buddhi_search(query, mode="graph", k_hops=2, token_budget=1200)`**:
     Use this for structural questions ("what calls this", "what depends on this",
     or finding symbols and architectural components). If `abstained: true`, retry with
     `mode="text"`.
   - **`buddhi_read(path, symbol="...", start_line=..., end_line=...)`**:
     Use this to inspect focused symbol ranges or line slices strictly inside the repo.
3. **Safe fallback**: If the Buddhi MCP server is inactive or the graph is stale,
   call `buddhi_graph(action="index")` or run `buddhi generate`.

Never treat memory or graph caches as authoritative over actual source code. When the
two conflict, source wins and the graph should be re-indexed.
