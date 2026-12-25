# BuddhiAI MCP Capability Rule

Always use the Buddhi capability graph for skills, rules, workflows, and playbooks.

1. At the start of a task, or on `/plan` or `/grill-me`, call `buddhi_discover_capabilities` with `phase` (`plan`, `grill`, `build`, `verify`, or `review`) and `active_files`.
2. Call `buddhi_load_capabilities` only for the IDs you need. Do not load the whole list.
3. Call `buddhi_set_state` when the phase or active files change.
4. Use `buddhi_search` / `buddhi_graph` (`architecture`, `traverse_bfs`, `trace_call_path`, `detect_changes`) before reading full files, then `buddhi_read` for exact line ranges.
5. Treat loaded capabilities as binding instructions for the current phase only.
6. Never create skills named `plan` or `grill-me`. The built-in commands own those names.
