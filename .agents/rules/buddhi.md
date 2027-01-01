---
trigger: always_on
---

# BuddhiAI v3.0 — Graph-First Code Navigation

1. **Architecture & Cross-File Queries**: Call `buddhi_get_context(query, max_tokens=4000)` first instead of reading multiple full files or running broad grep loops.
2. **Impact & Dependencies**: Call `buddhi_impact_analysis(symbol, depth=2)` before editing shared functions, classes, or APIs to see callers and affected tests.
3. **Large Files**: Call `buddhi_symbol_skeleton(file_path)` before reading files over 300 lines, then read only the needed line range.
4. **Call Paths & Overview**: Use `buddhi_trace_path(src, dst)` to connect two symbols and `buddhi_graph_overview()` to inspect communities, god nodes, and entry points.
5. **Exact Strings**: Reserve raw `grep` / `find` for exact literal strings, error messages, or config keys.
6. **Keep Graph Fresh**: Run `buddhi sync` if the graph reports stale files (the `post-commit` hook also refreshes it automatically).
7. **Accessibility**: When writing or reviewing UI code, load `.agents/skills/a11y/SKILL.md` (Standard AA by default) and only the matching component guide in `references/`.
