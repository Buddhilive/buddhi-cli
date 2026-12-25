---
name: eli5
description: "Explain a technical spec or proposed change in plain language: what problem it solves, how the solution works, and every schema change."
disable-model-invocation: true
---

# ELI5

Turn the referenced spec or change into an accurate mental model for a technical reader who does not live in the code. Use plain language with full precision: simplify the telling, never the claims.

## The Register

Other skills point here when a reader who did not live the work must read their output. The reader understands pseudocode and precise claims, but knows no code, diff, transcript, or session labels. Writing ELI5 means:

- Walk one concrete scenario end to end (trigger, current behavior, proposed change or unbuilt alternative) instead of describing abstract properties.
- Define every term of art at first use. Never lean on labels the spec, code, or session invented.
- Use small concrete examples instead of replacing precise claims with analogies.
- Use pseudocode when explaining control flow, ordering, or timing. Five lines of pseudocode reveal gates and edge cases that prose hides. Write pseudocode at the decision level (conditions and order, not function signatures). If your prose uses `"only when"`, `"before"`, `"unless"`, or `"as soon as"`, add pseudocode.
- Check standalone clarity: the text must stand alone without the diff, spec, or transcript.

## Workflow

1. Read the full referenced artifact, and inspect current owners when the spec alone cannot show behavior. If the prompt names no artifact, explain the current change (working tree or branch diff). Separate existing behavior from proposed behavior.
2. Explain the problem through its user or operational consequence, including why the current design produces it.
3. Explain the solution as one simple before/after data flow. Introduce each component by responsibility, not by filename or internal symbol.
4. List schema and durable-contract changes exhaustively: added, changed, deleted, reset, and deliberately unchanged. Include cursor or wire-format cutovers that affect stored data or readers. State explicitly when no schema changes occur.

## Output

Use these headings in order:

1. `Problem`
2. `Solution`
3. `Schema changes`

End with one short sentence stating what users notice after the change.

## Rules

- Lead with behavior and boundaries. Mention implementation names only when they clarify ownership or a contract.
- Separate canonical records from derived indexes, caches, summaries, and presentation groups.
- Call out destructive resets, migration steps, compatibility behavior, eventual consistency, and intentional data loss directly.
- Include operational schema changes even when they are not user-visible.
