---
trigger: always_on
---

# BuddhiAI Harness

1. **Codebase Navigation**: Use `buddhi_graph`, `buddhi_search`, and `buddhi_read` before reading full source files or running broad grep loops. If `stale: true`, call `buddhi_graph(action="index")`.
2. **Project Memory**: Use `buddhi_memory` to recall conventions, decisions, and feedback before planning or editing.
3. **TokenWise Output Recall**: Command outputs may be trimmed by `tokenwise_hook.py`. When a `[tokenwise: id=...]` marker appears, call `tokenwise_recall(id="...", query="...")` (or `buddhi tokenwise recall <id>`) only if you need the omitted lines.
4. **Verbose Commands**: Delegate verbose build, test, lint, and git commands to `terminal-runner` to keep raw logs out of the main context.
5. **Native `/grill-me` & `/plan` Alignment**: Do not create skills named `plan` or `grill-me`. During `/grill-me`, apply `grill-interview-prompts` and `explore-unknowns`. During `/plan`, apply `plan-checklist`, `code-navigation`, and `system-design` as needed.
6. **Skills**: Activate the matching skill in `.agents/skills/` for specialized tasks (review, verify, debug, testing, refactoring, UI/antislop, a11y, memory, TokenWise).
