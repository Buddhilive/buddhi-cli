---
name: debug
description: Investigate a bug, error, or unexpected behavior using this codebase's code graph and OKF memory. Produce a root-cause explanation and fix plan without applying the fix. Use when investigating issues with /debug or diagnosing errors.
version: 2.0.0
requires_agents: terminal-runner
requires_skills: okf-context, code-navigation
artifact_outputs: root-cause-plan
---

# /debug

$ARGUMENTS

Do not write code in this skill. Only investigate and produce a fix plan. Find the
real root cause in this codebase, not a plausible guess.

## Steps

1. **Ensure fresh code graph**: Call `buddhi_graph(action="status")` (or `buddhi_graph(action="index")` / `buddhi generate` via `terminal-runner` if stale).
2. Gather the symptom from `$ARGUMENTS`. If any detail is missing, ask one question at
   a time: the error or symptom, reproduction steps, expected vs. actual behavior, and
   recent changes (`git log` via `terminal-runner`). Stop and wait for each answer
   before asking the next question. Do not batch questions.
3. Before reading raw source, use Buddhi MCP tools (`buddhi_search`, `buddhi_read`,
   `buddhi_memory`, see `code-navigation` and `okf-context`) to trace the subsystem
   the symptom points to.
4. List candidate root causes in order of likelihood based on step 3. If the failing
   area spans multiple domains, you can dispatch the relevant specialist agents under
   `.agents/agents/` to narrow the candidates.
5. Investigate systematically instead of accepting the first plausible hypothesis.
   Reproduce the failure via `terminal-runner` when possible, inspect real logs and
   output, and eliminate candidates one by one using that evidence.
6. Report the confirmed root cause with `file:line` references from the graph or source.
   Include a concrete fix plan that states what to change and where. Do not write or
   apply the fix. Suggest running `/verify` after someone applies the fix to prove it
   works.
