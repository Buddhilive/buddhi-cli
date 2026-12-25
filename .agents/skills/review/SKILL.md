---
name: review
description: Run a closeout pass on a substantive change. Sequence refactor-clean (shape) and code-review (diff) so both run in order. Use after implementing a slice or feature and before committing, or when the user asks to review everything. For a diff-only audit, use code-review directly.
version: 2.0.0
---

# Review

A finished change passes only after two passes succeed: **shape** and **diff**. Each pass uses its own skill. This skill sets the order, the loop between passes, and the final verdict.

## Workflow

1. **Scope.** Define the diff under review. Confirm that the change is substantive. Skip this pass for trivial edits.
2. **Shape — [refactor-clean](../refactor-clean/SKILL.md).** Run this pass first while structural changes are cheap, before auditing a diff that will move.
3. **Diff — [code-review](../code-review/SKILL.md).** Audit the settled shape. If a finding forces a structural change, return to step 2.
4. **Report.** Give one verdict across both passes. State what each pass found, what you changed, and what you left with reasons. The review finishes only when every pass is clean or resolved.

## Rules

- Read each pass skill before you run that pass. The rules live in those skills, not here.
- Order governs presentation, not disclosure. Report a finding when you see it, even if a later pass owns it.
- Loop instead of cascading. If a later fix reopens an earlier pass, return to that pass. Stop when a full pass adds nothing.
