---
name: verify
description: Prove that changes work and satisfy acceptance criteria by running real build, lint, and test commands via terminal-runner. Map evidence to SDD user stories when available. Use when validating changes with /verify.
version: 1.3.0
requires_agents: terminal-runner
requires_skills: okf-context
optional_skills: compare-screenshots, screenshot-critique, refactor-clean, code-review, write-docs, a11y, rtk, asd-ste100
artifact_outputs: verification-report
---

# /verify

$ARGUMENTS

Prove that changes work by running real verification commands and mapping results
to acceptance criteria, rather than claiming success from static reading.

## Steps

1. **Inspect feature context (SDD convergence)**:
   Run `buddhi sdd check --paths-only --json` via `terminal-runner`.
   - If `FEATURE_SPEC` and `TASKS` exist for the current branch, use **SDD Convergence Mode**.
     Read `spec.md` to extract each user story's acceptance scenarios (Given/When/Then) and
     success criteria (`SC-001`...).
   - If no feature context is active, use **Generic Verification Mode**.
2. **Identify changed scope**:
   Run `git diff` and `git status` via `terminal-runner` to list changed files, or use the
   explicit target in `$ARGUMENTS`.
3. **Detect project verification commands**:
   Inspect `.buddhi/docs/` and query the code graph via Buddhi MCP tools (`buddhi_search`,
   `buddhi_read`, see `okf-context`). Also read the project manifest and build config
   files to find the exact build, lint, typecheck, and test commands. Never guess generic
   commands without verifying them in project configuration.
4. **Run verification via terminal-runner**:
   Run every verification command exclusively through `terminal-runner`. Prefix commands
   with `buddhi scripts rtk run --` to keep context lean while preserving all errors
   and saving raw logs under `.buddhi/rtk/raw/` on failure.
5. **Visual and accessibility verification gates (for UI/Visual changes)**:
   - When the feature touches UI, visual styling, or frontend templates:
     * Run `buddhi scripts verify-a11y` (or MCP `verify_a11y`) via `terminal-runner` for the
       static gate (anti-patterns, contrast evidence, freshness, artifact integrity). Verify
       that `REPORT.md` contains fresh execution records and passes the gate.
     * Run `buddhi scripts contrast` or MCP `check_contrast` to verify all measured pairs
       against WCAG floors.
     * Run `/compare-screenshots` (using `buddhi scripts visual-parity-diff`) to measure
       pixel, edge, and scene metrics against the reference design.
     * Run `/screenshot-critique` using a fresh, unprimed subagent to inspect the UI, and
       verify the report with `buddhi scripts receipts`.
6. **Code closeout verification**:
   - Run a consolidated `/review` pass (`refactor-clean` -> `code-review` -> `write-docs`)
     to keep the codebase free of legacy wrappers, dead references, and stale docs.
   - When skills, rules, agents, or technical docs are in the changed scope, run
     `buddhi scripts ste-lint` via `terminal-runner` to verify STE compliance.
7. **Analyze and report evidence**:
   - Map each execution outcome (command, exit code, filtered output, and raw log path on
     failure) to the relevant acceptance criteria in `spec.md`.
   - Never claim a requirement passes without presenting real execution evidence.
