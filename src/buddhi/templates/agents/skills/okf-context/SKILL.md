---
name: okf-context
description: Use the codebase's generated OKF documentation under .buddhi/docs/ and Buddhi MCP code-graph tools as the first source of truth before reading raw source files.
when_to_use: "Whenever you need to explain, navigate, search, or reason about how this codebase works, before grepping or reading raw source files."
allowed-tools: view_file, grep_search
version: 1.1.0
---

# Prefer OKF docs and Buddhi MCP tools over reading raw source

This codebase has machine-generated, dependency-aware documentation under
`.buddhi/docs/` in Open Knowledge Format (OKF) markdown. A connected Buddhi MCP
server also provides graph-aware code search and reading. Reading these first is
cheaper and more reliable than deriving understanding from raw source every time.

## How to use it

1. **Check OKF documentation**: Start at `.buddhi/docs/index.md` to see the documented
   modules. Descend into each relevant subdirectory's `index.md`, and open concept `.md` files to inspect module summaries, entities, and call relationships.
2. **Query the code graph via MCP tools**:
   - **`buddhi_search(query, mode="full"|"signatures"|"map")`**:
     Use this for structural questions ("what calls this", "what depends on this",
     or finding symbols and architectural components). It runs community-aware,
     topology-driven retrieval across the code graph.
   - **`buddhi_read(filepath, mode="auto"|"signatures"|"map", budget=4000)`**:
     Use this to inspect source files with AST pruning and entropy filtering. It
     stays within token budget while preserving structure and type signatures.
3. **Safe fallback**: If the Buddhi MCP server is inactive or docs are missing or
   stale, query `.buddhi/graphs/tree-graph.db` or `tree-graph.json` directly, or
   read raw source files.
4. **Maintain freshness**: If you generate or change code and make existing OKF
   docs stale, suggest running `/document-codebase` (see the
   `repoagent-doc-generation` skill) to refresh the docs and graph.

Never treat an OKF doc as authoritative over the actual source code. It is a
cache of understanding, not ground truth. When the two conflict, the source wins
and the doc needs regeneration.
