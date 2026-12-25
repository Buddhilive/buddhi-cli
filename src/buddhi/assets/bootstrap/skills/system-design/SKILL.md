---
name: system-design
description: Use as a framework for nontrivial architecture and trade-off decisions, grounding the choice in this codebase's actual constraints rather than textbook patterns.
when_to_use: "When a request involves a nontrivial structural decision — a new service/module boundary, a storage choice, sync-vs-async, introducing a new dependency or architectural pattern. Not for routine CRUD additions or simple code changes that don't involve a real structural choice."
allowed-tools: Read, Glob, Grep
version: 1.0.0
---

# Ground architecture decisions in real constraints

Nontrivial structural decisions — a new service boundary, a storage choice,
sync-vs-async, or a new dependency or pattern — deserve more than guesswork.
Start minimal: add complexity only when an actual, stated constraint requires
it, not for a hypothetical future need. This is the same discipline buddhi
expects of generated code. This skill applies it to the decision itself.

## How to use it

1. Pull the real constraints. Read `.agents/memory/` and query the code graph
   (see `okf-context`) for the touched subsystem. Inspect its current
   boundaries and dependencies instead of assuming generic constraints.
2. List 2-3 real alternatives grounded in what this codebase already does or
   depends on. Do not list generic textbook options unrelated to the stack.
3. State the trade-offs of each alternative explicitly: what it gains and what
   it costs. Do not pick one silently or present it as the only option.
4. After deciding, record the choice with `/remember` in
   `.agents/memory/tech-decisions.md`. This preserves the reasoning past this
   conversation so future specialists do not re-litigate it from scratch.

This skill is for the decision itself, not an invitation to redesign working
code. Most requests do not need it. Use it only when a request turns on a real
structural choice. Proceed without it for routine CRUD or simple, contained
code changes.
