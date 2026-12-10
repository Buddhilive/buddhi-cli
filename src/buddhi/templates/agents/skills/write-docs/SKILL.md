---
name: write-docs
description: Write and edit project docs (README and markdown) as a glossary of principles, not a mirror of the code. Use when creating a README, trimming narrative text, or deduplicating overlapping docs.
---

# Write Docs

A doc is a **glossary**. It names the moving parts, states why each part exists, and records principles that a reader cannot learn by searching the code. The code is the source of truth for what exists now. A doc must never race the code. Before you write any line, ask: **can the reader learn this faster and more reliably from the code?** If yes, point to the code instead of copying it.

## Keep vs shed

Keep facts that a reader cannot search for in code:

- The WHY: why a component exists, why code is split, and the taxonomy that file names do not show.
- Non-obvious discoveries: platform quirks, hidden contracts between two files, and what breaks if a reader deletes something.
- Pointers to where items live, what kind of item lives there, and the rule for what belongs.

Delete facts that the code or git history already holds:

- Exact rosters: scene names, scenario tables, helper lists, class ids, file lists, and command/flag matrices.
- Narrative and changelog text: `"we renamed X"`, `"we deleted the old Y"`, or what a team tried and abandoned.
- Exact counts, tick values, current constants, and line numbers that restate the code.

## Point, do not transcribe

When you feel tempted to list specifics, name the folder or the single file that owns them. **Prefer a folder over a file, and a source-of-truth registry over a copied list.** Describe a helper module by the *kind* of helper it holds and the rule for what belongs there. One concrete example grounds a principle, while a full list is a smell. `"The matchups live in the table that defines them. The ids key off the class registry"` stays true after the next edit. Reproducing either table does not.

## One home per fact

Every fact has one canonical home, and every other doc links to it. Repetition across docs is a maintenance bug because copies drift and readers cannot tell which copy is current. A root doc gets a short summary plus links to sub-docs. When two docs explain the same fact, keep the hub and replace the duplicate with a link.

## Link the tree downward

Docs form a tree reachable from one root doc. The root doc links to each sub-doc, and a sub-doc links to module docs below it. Navigation flows **down** from the root so every doc is reachable from the top. A doc links up to its parent or across to a sibling **only to reuse a fact that already lives there**. For example, an app doc links to the hub deployment section instead of restating it. Do not add rote `"part of X"` back-links that carry no information.

## Edit pass

Apply `asd-ste100` (STE-flavored) rules when you edit technical docs. When you trim an existing doc, delete on sight: lists of code-discoverable items, changelog or narrative text, and any sentence that restates the code. Read the remaining text as a stranger with no history. Every line should state a principle, a why, or a pointer. If a link serves as well as a sentence, use the link. Run `buddhi scripts ste-lint` on edited technical docs and fix violations.
