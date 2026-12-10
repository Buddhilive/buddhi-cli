---
name: spec-plan
description: Build an architectural implementation plan in Spec-Driven Development (SDD). Set up plan.md, ground design in OKF docs and code graph, dispatch specialist agents, and combine findings into a technical plan. Use with /spec-plan.
version: 2.2.0
requires_agents: frontend-specialist, backend-specialist, database-specialist, testing-specialist, security-specialist, deployment-specialist, git-specialist, terminal-runner
requires_skills: okf-context, system-design
optional_skills: a11y, agents-md, design-md
artifact_outputs: implementation-plan
---

# /spec-plan

$ARGUMENTS

Architecture and technical planning phase of Spec-Driven Development (SDD). Combines
specialist agent findings and codebase context into `.buddhi/specs/<branch>/plan.md`.
Do not write code in this skill. Only produce the plan.

## Steps

1. **Create plan**: Run `buddhi sdd setup-plan --json` via `terminal-runner`.
   This verifies `spec.md` exists and copies `plan-template.md` to `.buddhi/specs/<branch>/plan.md`
   if missing. Parse `FEATURE_SPEC`, `IMPL_PLAN`, `SPECS_DIR`, and `BRANCH` from the output.
2. **Read specification and prior research**:
   - Read `spec.md` for all user stories, priorities (`P1`, `P2`...), functional requirements, and success criteria.
   - If available, read `.buddhi/specs/<branch>/research.md` (from `/auto-research` or `/explore-unknowns`) to ground decisions in empirical baselines.
3. **Refresh codebase context and query memory**:
   - Run `buddhi docs plan` via `terminal-runner` so `.buddhi/docs-plan.json` reflects the current source tree.
   - Read `.buddhi/docs/index.md` and use Buddhi MCP tools (`buddhi_search`, `buddhi_read`, see the `okf-context` skill).
   - Query project memory via `buddhi_memory(action="search", active_files=...)` or `buddhi memory search` for conventions, decisions, and SDD rationales. Verify that no relevant memory concepts carry a stale flag.
4. **Clarify technical ambiguities**: Ask clarifying questions one at a time on tech stack,
   dependencies, storage, performance goals, or constraints. Propose answers grounded
   in step 3's context. Stop and wait for each answer before asking the next.
5. **Dispatch specialist agents and evaluate perspectives**:
   - Classify which domains the feature touches (frontend, backend, database, testing, security, deployment, git).
   - Dispatch **only** the relevant specialist agents in parallel with concrete context (file paths, OKF docs, graph nodes).
   - When the feature touches UI or frontend, instruct `frontend-specialist` to review accessibility. Have it verify `A11Y-DECISIONS.md`, read `.agents/skills/a11y/references/guide-*.md` for component patterns, and define static gate and contrast requirements.
   - Evaluate trade-offs across three architectural lenses:
     * *Fewest-slices*: What is the minimal change that delivers end-to-end value?
     * *Risk-first*: What are the volatile technical risks (data consistency, perf, security) to de-risk early?
     * *Seam-quality*: Are boundaries clean and decoupled with zero leaked internals or temporary shims?
6. **Combine into implementation plan**:
   - Fill each section of `plan.md`: **Summary**, **Technical Context**, `` `AGENTS.md & DESIGN.md Compliance Check` ``, **Project Structure** (concrete file paths), and **Complexity Tracking**.
   - In the compliance gate, verify build and test commands and project constraints. If `AGENTS.md` is missing, run `/agents-md`. If UI or frontend surfaces change, verify `DESIGN.md` tokens and contrast or run `/design-md`.
   - For UI features, include an Accessibility Strategy section. Detail keyboard operability, contrast floors (using `buddhi scripts contrast`), and governance files (`REPORT.md`, `A11Y-DECISIONS.md`).
   - If the request involves a nontrivial architecture or trade-off decision (new service boundary, storage choice, sync-vs-async, new pattern), apply `system-design` to evaluate alternatives first.
7. **Write plan**: Write the completed plan to `IMPL_PLAN` (`.buddhi/specs/<branch>/plan.md`).
8. **Next step**: Present the plan to the user and prompt them to run `/spec-tasks` to split the
   plan into actionable, testable tasks.
