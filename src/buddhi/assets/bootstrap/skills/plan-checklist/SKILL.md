---
name: plan-checklist
description: Quality checklist for Antigravity built-in /plan outputs covering goals, exact file paths, verification commands, risks, and rollback. Use during /plan before asking for approval.
version: 2.0.0
---

# Plan Quality Checklist

Use alongside Antigravity's built-in `/plan` mode.

- **Goal & Non-Goals**: State the target outcome and explicit exclusions in 1–2 bullets.
- **Grounded Steps**: Reference exact repository file paths and symbols verified with `buddhi_search` / `buddhi_read`.
- **Verification**: List concrete test, lint, typecheck, or smoke-test commands with pass criteria.
- **Risks & Rollback**: Call out breaking changes, migration behavior, and open assumptions explicitly.
- **Specialist Domains**: For cross-cutting changes, consult the relevant specialist agent playbook in `.agents/agents/`.
