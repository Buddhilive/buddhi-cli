---
name: implement
description: Execute the tasks in tasks.md sequentially by user story. Respect dependencies and parallelism markers, update task progress, and ground changes in codebase OKF docs. Use when implementing tasks with /implement.
version: 1.3.0
requires_agents: frontend-specialist, backend-specialist, database-specialist, testing-specialist, security-specialist, deployment-specialist, git-specialist, terminal-runner
requires_skills: okf-context
optional_skills: refactor-clean, code-review, audit-choices, handoff-spec, a11y, rtk, design-md
artifact_outputs: implementation
---

# /implement

$ARGUMENTS

Implementation phase in the Spec-Driven Development (SDD) lifecycle. Executes tasks from
`.buddhi/specs/<branch>/spec-tasks.md` in phased order. Prioritizes user stories from MVP (P1)
onwards and keeps `tasks.md` progress current.

## Steps

1. **Verify prerequisites**: Run `buddhi sdd check --require-tasks --include-tasks --json` via
   `terminal-runner`. This verifies that `spec.md`, `plan.md`, and `tasks.md` all exist
   before proceeding. If any file is missing, stop and guide the user to run the missing
   skill (`/specify`, `/spec-plan`, or `/spec-tasks`).
2. **Load context**:
   - Read `tasks.md` for the execution plan and task IDs.
   - Read `plan.md` for architectural context, project structure, and file targets.
   - Read `spec.md` for user stories and acceptance criteria.
   - Consult `.buddhi/docs/` and query the code graph via Buddhi MCP tools (`buddhi_search`,
     `buddhi_read`, see the `okf-context` skill) for modified modules. If OKF docs are absent,
     proceed directly with existing source files.
3. **Phased execution**:
   Execute tasks phase by phase:
   - **Phase 1: Setup**: Run project and tooling setup commands via `terminal-runner` (or
     `buddhi scripts rtk run --`) to keep context lean.
   - **Phase 2: Foundational**: Implement core blocking items (schemas, models, base routes, configs).
     *Checkpoint*: Verify the foundation builds cleanly before proceeding to user stories.
   - **Phase 3+: User Story N (P1 MVP -> P2 -> P3...)**:
     - Implement story tasks in order (tests first if specified, then models, services, endpoints/UI).
     - Dispatch domain specialists (backend, frontend, database, etc.) for complex domain work.
     - For UI and frontend work, obey `.agents/rules/a11y.md` at all times. Use native HTML
       elements over ARIA recreation. Record non-derivable pattern choices between equal
       alternatives in `A11Y-DECISIONS.md`. Run `buddhi scripts verify-a11y` and
       `buddhi scripts contrast` after implementing frontend components.
     - Tasks marked `[P]` allow parallel implementation across distinct files.
     - *Checkpoint*: After finishing each story, test it independently to verify working state.
     - *Maintenance and Choices Checkpoint*:
       * Run `/refactor-clean` to remove temporary shims or dead wrappers.
       * If you decided something where the spec was silent, record it in
         `.buddhi/specs/<branch>/choices.md` using the `/audit-choices` format
         (`sound`, `unsound`, `needs-user`).
   - **Phase N: Polish**: Documentation, linting, formatting, cleanup, and A11Y static gate verification.
   - *Handoff Support*: If implementation must pause or move to another agent or session,
     run `/handoff-spec` to record active context in the spec folder.
4. **Update task progress**:
   After completing each task, edit `tasks.md` to mark the task complete (`- [x] TXXX`).
5. **Next step**: After all tasks in `tasks.md` finish, inform the user and suggest
   running `/verify` to run full acceptance verification against the specification.
