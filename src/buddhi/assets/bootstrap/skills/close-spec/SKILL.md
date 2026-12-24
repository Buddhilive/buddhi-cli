---
name: close-spec
description: "When a spec under .buddhi/.buddhi/specs/<branch>/<branch>/ ships, archive it to .buddhi/.buddhi/specs/<branch>/done/. Rewrite it from a build plan into a rationale record (why, principles, invariants) that points to the real code for mechanics. Use when implementation lands and the plan no longer matches what shipped, or when the user marks a feature finished. Pairs with [write-spec](../write-spec/SKILL.md) and [review](../review/SKILL.md)."
---

# Close Spec

A spec is a **build plan** while you build and a **rationale record**
after you ship. Closing converts the plan into a record. The plan listed
slices and predictions. The record holds the meaning the code cannot hold:
why this exists, what it must never break, and what failed. The code is
the single source of truth for *how*. The closed spec is the source of
truth for *why*, and a map into the code.

Do not summarize the implementation. Anyone can read the code. If a paragraph
restates what a function does, remove it and point to the function instead.

## Workflow

1. **Verify it shipped.** The feature works in-tree or on main, and its
   tests and screenshot gates pass. If unverified slices remain, finish
   or run [review](../review/SKILL.md) first.

2. **Diff plan against reality.** Read the spec's README and slices, then read
   what actually landed. Note every place the build diverged from the plan:
   dropped slices, renamed seams, changed mechanics, and broken assumptions.
   Divergences are the most valuable record, because a future reader would
   otherwise re-derive them.

3. **Move it.** Move `.buddhi/.buddhi/specs/<branch>/<branch>/` to
   `.buddhi/.buddhi/specs/<branch>/done/<feature>/` using `git mv`.
   For single-file specs, move `.buddhi/.buddhi/specs/<branch>/<branch>.md` to
   `.buddhi/.buddhi/specs/<branch>/done/<feature>.md`.

4. **Rewrite the README as a record**, not a plan. Keep:
   - **Overview and purpose** — what shipped and the problem it solves, in
     present tense (`"the economy settles monthly"`), not future (`"will add"`).
   - **The reason** — why it works this way instead of obvious alternatives.
     Document the constraints and trade-offs that forced the shape. The code
     cannot tell a reader this.
   - **Principles and invariants** — the rules the implementation must honor.
     State what must stay true and what silently breaks if violated.
   - **Pointers into the code** — greppable module, type, and function names,
     file paths, and tests that pin the behavior. Send the reader to the code
     for mechanics. Name the entry points so one grep finds them.
   - **Dead ends** — approaches tried and rejected, with reasons, so nobody
     re-walks them.
   - **Visual provenance** — any images uploaded as a baseline, comparison
     target, or look inspiration. These define the requirement. They show what
     `"done"` had to resemble and why the result took its shape. Keep them
     in-tree and reference them from the README. Name where each came from
     (a screenshot, a mood board, or a reference game) and what it drove.
     Without them, a reader sees the outcome without the standard.

   Remove slice-by-slice build order, `"next we will…"`, scaffolding
   instructions, per-slice checklists, and prose that re-narrates code.

5. **Collapse slices and preserve imagery.** The slices were the build ladder.
   Once shipped, they become sediment. Fold durable items (divergences, dead
   ends, and invariants) into the README, then remove `slices/`. Keep the
   baseline, comparison, and inspiration images that defined the target. Keep
   `visualizations/` or `assets/` that help a reader judge the result. Discard
   build instructions, never the picture that defined the target. Link each
   image into the README's visual-provenance section so the requirement source
   survives the close.

6. **Promote to OKF Memory and fix references.** Run
   `buddhi memory sdd-promote --branch <branch>` to extract verified
   architectural decisions and sound choices from `choices.md`, `spec.md`,
   and `A11Y-DECISIONS.md`. This writes durable OKF concept nodes under
   `.agents/memory/decisions/` and `.agents/memory/sdd/`. If the feature
   touched UI, keep `A11Y-DECISIONS.md` and `REPORT.md` alongside the closed
   spec in `.buddhi/specs/done/<feature>/`. Update links that pointed to the
   old path, and repoint memory relations to
   `.buddhi/specs/done/<feature>/spec.md`.

7. **Audit every statement, unbiased.** Spawn subagents that did not write
   the spec and lack this conversation. Have them inspect the final document
   claim by claim against the real code and tests. Fan out one agent per
   section, or split the claim list across agents, so no single biased pass
   approves it. Each agent returns a verdict per statement:
   - **Pointer** (a named module, type, function, file, or test) — does it
     exist and match what the spec says? Flag stale names and wrong paths.
   - **Invariant or principle** — does the code enforce it, or does the spec
     only assert it? Flag claims the code contradicts or lacks.
   - **Overview or reason** — does it match what shipped, use present tense,
     and omit `"will"`, `"next"`, or slice numbers?
   - **Visual provenance** — do the referenced baseline or inspiration images
     exist in-tree? Does the README name each source and what it drove? Flag
     a result shown with no standard.

   Treat unsupported, contradicted, or stale statements as defects. Fix the
   spec or the pointer and re-audit the changed claims. The spec stays open
   while any statement lacks verification.

## Smell Test

- Could a reader reconstruct this paragraph by reading the code? Remove it
  and leave a pointer.
- Does it say `"will"` or `"next"` or name a slice number? It is still a plan.
- Did a real decision diverge from the plan without a record? Add it.
- Did you match against a baseline or inspiration image? Keep it and state
  what it drove.

## Done

The spec lives under `.buddhi/.buddhi/specs/<branch>/done/`. It reads as
why-and-what-must-hold rather than how, names the code that implements it, and
preserves the baseline and inspiration imagery. Every statement survived an
unbiased audit against the code. A fresh reader learns the intent, invariants,
and visual standard without reading code, and finds mechanics via pointers.
