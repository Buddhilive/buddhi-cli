---
name: quick-plan
description: Build a lightweight implementation plan for a full-stack request. Classify touched domains, dispatch relevant specialist agents in parallel, and combine their findings into one grounded plan. Use when planning non-SDD changes with /quick-plan.
version: 1.0.0
requires_agents: frontend-specialist, backend-specialist, database-specialist, testing-specialist, security-specialist, deployment-specialist, git-specialist, terminal-runner
requires_skills: okf-context, system-design
artifact_outputs: implementation-plan
---

# /quick-plan

$ARGUMENTS

Do not write code in this skill. Only produce a plan. Write one implementation
plan grounded in this codebase's actual structure, not generic advice.

## Steps

1. **Update code graph and refresh context**: Run `buddhi generate` via `terminal-runner`
   so `.buddhi/graphs/tree-graph.db` and `tree-graph.json` match the current source tree.
   Then run `buddhi docs plan` so `.buddhi/docs-plan.json` stays current.
2. Read `.buddhi/docs/index.md` and query the code graph with Buddhi MCP tools
   (`buddhi_search`, `buddhi_read`, see the `okf-context` skill). You can also query
   `.buddhi/graphs/tree-graph.db` or `tree-graph.json` for the touched subsystems.
   Do not start from raw source.
3. Ask clarifying questions one at a time on purpose, constraints, and success
   criteria until the request is clear. For each question, propose a concrete answer
   grounded in step 2's lookup (for example, `"This touches the auth module via
   src/auth/session.py, so I assume session-based auth rather than JWT. Correct?"`).
   This lets the user answer with one word instead of starting from a blank page.
   If the codebase does not support a guess, ask openly instead of inventing one.
   Stop and wait for each answer before asking the next. Do not batch questions.
4. Classify which domains the request touches: frontend, backend, database, testing,
   security, deployment, or git. Dispatch **only** the specialist agents for those
   domains in parallel. Give each agent concrete context (file paths, OKF docs, and
   graph nodes) rather than asking it to explore on its own.
5. Each dispatched specialist returns a plan section grounded in real `file:line`
   references from the graph or docs, not generic checklist advice.
6. Combine the specialist sections into one implementation plan: ordered steps,
   target files, and a testing and verification section. Always include verification
   even if `testing-specialist` did not run, using the active specialists. If the
   request involves a nontrivial architecture or trade-off decision (see `system-design`),
   apply `system-design` before finalizing that section.
7. Write the final plan to `.buddhi/plans/{slug}.md` (lowercase, hyphen-separated,
   at most 30 characters, such as `.buddhi/plans/dark-mode.md`). Create `.buddhi/plans/`
   if it does not exist. This keeps plan artifacts out of the project root and next
   to `.buddhi/docs/` and `.buddhi/graphs/`. Present the plan and its file path, and
   wait for explicit approval before any implementation starts.
