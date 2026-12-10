---
name: status
description: Report a point-in-time dashboard of this harness's state (docs/graph staleness, open plans, memory budget and staleness, and git status), not live agent sessions. Use when checking harness health with /status.
version: 2.0.0
requires_agents: terminal-runner
artifact_outputs: status-report
---

# /status

$ARGUMENTS

A quick dashboard of the harness's own generated state, not the project it
documents. Do not write anything to disk.

## Steps

1. Run `buddhi docs plan` via `terminal-runner`. Read `.buddhi/docs-plan.json`
   and report its total entries and the count of entries with
   `needs_generation: true` (stale docs relative to source).
2. Inspect `.buddhi/graphs/` for `tree-graph.json` and `tree-graph.db`. Report
   whether they exist and, if `tree-graph.json` exists, report its node and edge
   counts.
3. List active feature specifications under `.buddhi/specs/`.
4. Run `buddhi memory status` (or `buddhi_memory(action="status")`) to report:
   - Total OKF concepts by kind.
   - `MEMORY.md` line count and byte size vs. the strict 200-line / 25KB limit.
   - Any stale concepts (`sources[].content_hash` mismatch).
5. Run `git branch --show-current` and `git status` via `terminal-runner`.
   Report the current branch and a short working-tree summary.
6. Present all findings as one concise status report in the conversation.
