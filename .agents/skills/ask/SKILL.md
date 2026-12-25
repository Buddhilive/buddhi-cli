---
name: ask
description: Answer user questions about the codebase using the code graph and OKF project memory, after updating the graph if stale. Use when the user asks architecture or code queries with /ask or asks general questions about symbols and relationships.
version: 2.0.0
requires_agents: terminal-runner
requires_skills: okf-context, code-navigation
artifact_outputs: none
---

# /ask

$ARGUMENTS

Answer queries and explain architecture, functions, classes, and workflows in this codebase.
Ground answers in Buddhi's topological code graph and OKF project memory. Do not write code in this skill.

## Steps

1. **Ensure fresh code graph**: Call `buddhi_graph(action="status")` (or `buddhi_graph(action="index")` / `buddhi generate` via `terminal-runner` if stale).
2. **Query code graph and memory**:
   - Use Buddhi MCP tools (`buddhi_search`, `buddhi_read`, `buddhi_memory`, see `code-navigation` and `okf-context`)
     to find relevant symbols, functions, classes, and community clusters.
   - If MCP tools are unavailable or return no matches, query `.buddhi/graphs/tree-graph.db` directly with SQLite.
3. **Formulate grounded answer**:
   - Write a concise, direct explanation that answers the user's question.
   - Include specific `file:line` citations (e.g. `src/module/service.py:45-60`) for every
     claim, symbol definition, and call-site.
   - Explain interactions between components (callers, callees, dependencies) using the code
     graph structure.
   - If the user's question is ambiguous, ask a clarifying question with concrete options grounded in what the graph returned.
