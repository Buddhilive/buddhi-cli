---
name: grill-interview-prompts
description: Structured question taxonomy for Antigravity's built-in /grill-me mode covering purpose, constraints, failure modes, and scope with proposed defaults.
version: 2.0.0
---

# Grill-me Interview Prompts

Use alongside Antigravity's built-in `/grill-me` mode.

Ask focused questions on the decision frontier and always pair each question with a concrete proposed default grounded in the codebase.

- **Purpose**: What exact outcome defines done?
- **Constraints**: Which files, APIs, schemas, or compatibility guarantees must stay intact?
- **Failure Modes**: What breaks on bad input, partial failure, missing tools, or re-run?
- **Scope**: What should we explicitly remove, keep, or leave out?
