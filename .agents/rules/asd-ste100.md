---
name: asd-ste100
version: 1.0.0
priority: P1
trigger: always_on
---

# ASD-STE100 Controlled-Language Protocol

> Adapted from `danyuchn/asd-ste100-skill` (MIT License).

Apply ASD-STE100 structural clarity rules to text that AI agents or automated systems parse without human clarification. Consult `.agents/skills/asd-ste100/SKILL.md` when drafting or reviewing agent-facing prose.

## Scope & Modes

1. **Strict mode** — Use for procedures, error messages, tool descriptions, and inter-agent instructions:
   - Write active voice, simple tenses, and one instruction per sentence.
   - Keep sentences short (≤20 words for instructions, ≤25 words for descriptions).
   - Avoid semicolons, soft phrasal verbs (`spin up`, `reach out`, `dive into`, `kick off`), nominalizations (`perform an analysis of`), marketing adjectives (`seamless`, `robust`), and synonym rotation.
   - Preserve hedges and modality (`may`, `could`, `might`) — never turn uncertainty into a false fact.
2. **STE-flavored mode** — Use for skills, rules, READMEs, PR descriptions, and technical docs:
   - Enforce structural rules while keeping domain terms (`OKF`, `SDD`, `RTK`, `WCAG`, `A11Y`), code blocks, and quoted examples intact.
3. **Excluded** — Do not apply STE flattening to creative writing, marketing copy, or persuasive UI copy examples (such as `antislop-copywriting` or `marketing-pages` copy).

## Verification

Run `buddhi scripts ste-lint` via `terminal-runner` on modified skills, rules, agent prompts, or technical docs to catch structural violations before delivery.
