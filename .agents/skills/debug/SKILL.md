---
name: debug
description: Investigate a bug, error, or unexpected behavior using this codebase's docs and code graph. Produce a root-cause explanation and fix plan without applying the fix. Use when investigating issues with /debug or diagnosing errors.
version: 1.0.0
requires_agents: terminal-runner
requires_skills: okf-context
artifact_outputs: root-cause-plan
---

# /debug

$ARGUMENTS

Do not write code in this skill. Only investigate and produce a fix plan. Find the
real root cause in this codebase, not a plausible guess.

## Steps

1. **Update code graph**: Run `buddhi generate` via `terminal-runner`. This updates
   the code graph (`.buddhi/graphs/tree-graph.db` and `tree-graph.json`) before
   investigation.
2. Gather the symptom from `$ARGUMENTS`. If any detail is missing, ask one question at
   a time: the error or symptom, reproduction steps, expected vs. actual behavior, and
   recent changes (`git log` via `terminal-runner`). Stop and wait for each answer
   before asking the next question. Do not batch questions.
3. Before reading raw source, inspect `.buddhi/docs/` and use Buddhi MCP tools
   (`buddhi_search`, `buddhi_read`, see the `okf-context` skill). You can also query
   `.buddhi/graphs/tree-graph.db` or `tree-graph.json` for the subsystem the symptom
   points to.
4. List candidate root causes in order of likelihood based on step 3. If the failing
   area spans multiple domains, you can dispatch the relevant specialist agents under
   `agents/` to narrow the candidates. This is a judgment call, not a required step.
5. Investigate systematically instead of accepting the first plausible hypothesis.
   Reproduce the failure via `terminal-runner` when possible, inspect real logs and
   output, and eliminate candidates one by one using that evidence.
6. Report the confirmed root cause with `file:line` references from the graph or docs.
   Include a concrete fix plan that states what to change and where. Do not write or
   apply the fix. Suggest running `/verify` after someone applies the fix to prove it
   works.

