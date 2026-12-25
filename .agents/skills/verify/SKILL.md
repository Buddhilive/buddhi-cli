---
name: verify
description: Prove that changes work and satisfy acceptance criteria by running real build, lint, and test commands via terminal-runner. Use when validating changes with /verify.
version: 2.0.0
requires_agents: terminal-runner
requires_skills: code-navigation
optional_skills: compare-screenshots, screenshot-critique, refactor-clean, code-review, a11y, tokenwise, asd-ste100
artifact_outputs: verification-report
---

# /verify

$ARGUMENTS

Prove that changes work by running real verification commands and mapping results
to acceptance criteria or plan steps, rather than claiming success from static reading.

## Steps

1. **Identify changed scope**:
   Run `git diff` and `git status` via `terminal-runner` to list changed files, or use the
   explicit target in `$ARGUMENTS`.
2. **Detect project verification commands**:
   Check project manifest and build config files (`pyproject.toml`, `package.json`,
   `Cargo.toml`, `Makefile`, `AGENTS.md`) and query the code graph with `buddhi_search`
   and `buddhi_read` (see `code-navigation`). Never guess generic commands without
   verifying them in project configuration.
3. **Run verification via terminal-runner**:
   Run every verification command exclusively through `terminal-runner`. TokenWise
   (`tokenwise_hook.py`) compresses verbose output automatically; use
   `tokenwise_recall(id="<blob_id>", query="...")` only if a failure summary omits
   specific error lines.
4. **Visual and accessibility checks (for UI changes)**:
   - When the change touches UI, styling, or frontend templates:
     * Review against the `a11y` skill checklist and report contrast/keyboard/semantic evidence.
     * Run `/compare-screenshots` or `/screenshot-critique` when visual references exist.
5. **Code closeout verification**:
   - Run a consolidated `/review` pass (`refactor-clean` -> `code-review`) to keep the
     codebase free of legacy wrappers, dead references, and unused code.
6. **Analyze and report evidence**:
   - Map each execution outcome (command, exit code, condensed output, and TokenWise
     recall ID if truncated) to the relevant plan step or acceptance criterion.
   - Never claim a requirement passes without presenting real execution evidence.
