---
name: status
description: Report a point-in-time dashboard of this harness's state (code graph health, memory budget and staleness, TokenWise savings, and git status). Use when checking harness health with /status.
version: 2.0.0
requires_agents: terminal-runner
artifact_outputs: status-report
---

# /status

$ARGUMENTS

A quick dashboard of the harness's own state, not the project source. Do not write anything to disk.

## Steps

1. Call `buddhi_graph(action="status")` (or inspect `.buddhi/graphs/tree-graph.db`) and report node/edge counts and staleness.
2. Run `buddhi memory status` (or `buddhi_memory(action="status")`) to report:
   - Total OKF concepts by kind.
   - `MEMORY.md` line count and byte size vs. the strict 200-line / 25KB limit.
   - Any stale concepts (`sources[].content_hash` mismatch).
3. Run `buddhi tokenwise report` via `terminal-runner` to report cumulative token savings if `.buddhi/tokenwise.db` exists.
4. Run `buddhi doctor --json` via `terminal-runner` if a full harness health check is helpful.
5. Run `git branch --show-current` and `git status` via `terminal-runner`. Report the current branch and a short working-tree summary.
6. Present all findings as one concise status report in the conversation.
