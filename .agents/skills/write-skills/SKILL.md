---
name: write-skills
description: Create or revise agent skills. Use when adding a skill, renaming a skill, simplifying a skill, improving triggers, or organizing references, scripts, and assets.
---

# Write Skills

A skill is not documentation. It acts as compressed operational memory for an agent that already knows how to code and reason. Its goal is **predictability**: the agent follows the same *process* on every run. Include only context that changes what the agent will do.

## First Principles

1. **Trigger from the description.** The frontmatter `description` is the only part read before the skill loads. State what the skill does and the concrete situations that trigger it. Do not hide trigger rules in the body.

2. **Spend tokens like they are scarce.** Assume the agent is good at general reasoning. State the direction and let the model handle implementation details. A wrapper skill can be two sentences: name the capability to use and the skill to follow. Add mechanics only when a real failure requires them.

3. **Write procedures, not essays.** Prefer imperative rules, decision points, and small examples. A good skill changes behavior on the next turn instead of explaining a topic. Match the procedure to the shape of the task. If the task is a staged walk or an interview, make the workflow that shape and put techniques inside each step.

4. **Use progressive disclosure.** Keep the main skill file short. Move long schemas, examples, provider docs, or variant guidance into linked `references/` files. Load each reference only when its pointer fires. Put repeatable fragile operations in `scripts/`, and put reusable output material in `assets/`.

5. **Validate by use.** A skill succeeds when a fresh agent applies it correctly on a realistic task. Test it blind and on the weakest model that will run it. After editing, read it with no conversation history and delete anything that does not change action.

6. **Examples document the PROBLEM, not the solution.** An example earns its tokens when it teaches the agent to recognize a recurring problem: the smell, the symptom, and how you spotted it. Code changes, so baked-in solutions rot. State the failure mode and its signal, and let the agent derive the fix against current code. `"A directional question gated on a centroid distance read wrong from every bearing"` teaches, whereas `"so we keyed it on FRONT_ARC"` rots.

## Leading Words

A **leading word** is a compact concept in the model's pretraining that guides behavior during execution (for example, *fog of war*, *tracer bullets*, *red*, *tight*). One word recruits existing priors and anchors behavior in minimal tokens.

- It anchors **execution** in the body and **invocation** in the description. When that word also appears in user prompts, docs, and code, the skill triggers more reliably.
- Replace restatements with a leading word. `"fast, deterministic, low-overhead"` becomes a *tight* loop.
- Replace weak leading words (`be thorough`) with stronger ones (*relentless*), not with more sentences.

## Invocation

Choose how the skill loads. Each choice carries a different token cost.

- **Model-invoked** (default): include a `description` so the agent or other skills can load it automatically. The description stays in the context window on every turn, so write clear trigger phrasing.
- **User-invoked**: set `disable-model-invocation: true`. Only the user typing the skill name can load it. This saves context tokens, but the user must remember it exists. Keep `description` as a short human-facing line.

Use model-invocation only when the agent or another skill must load the skill unprompted. When user-invoked skills grow too numerous to remember, add a **router skill** that names each skill and when to use it.

## Description

The description states what the skill does and lists the distinct situations (**branches**) that trigger it.

- Place the leading word near the front because invocation matching happens here.
- Keep one trigger per branch. Delete synonyms that rename the same branch.
- Cut background that the body already states. Keep triggers and any `"when another skill needs..."` reach clause.

## Information Hierarchy

A skill mixes **steps** and **reference**. Rank each item by how immediately the agent needs it:

1. **In-skill step**: an ordered action in `SKILL.md`. End each step with a checkable **completion criterion**. Where completeness matters, make the criterion exhaustive (`"every modified model accounted for"`, not `"produce a change list"`).
2. **In-skill reference**: a definition or rule consulted on demand. A flat peer-set of rules is acceptable.
3. **External reference**: content moved out of `SKILL.md` into a linked file, loaded only when its pointer fires.

Keep a concept's definition, rules, and caveats under one heading (**co-location**) so reading one part brings its neighbors.

## When to Split

Each split adds a cost, so split only when it earns that cost:

- **By invocation**: split a model-invoked skill when a distinct leading word should trigger it alone, or when another skill must reach it.
- **By sequence**: split a run of steps when upcoming steps tempt the agent to rush the current step. Hiding later steps forces full attention on the active step. The tell is **stage compression**: several steps land in one message, or the agent reports a later step done without opening it. A `"when you enter a step, read its file"` pointer works reliably even on weaker models.

## Failure Modes

Diagnose a misbehaving skill against these patterns:

- **Premature completion**: ending a step early. Tighten the completion criterion first. Split to hide later steps only when the criterion stays fuzzy and the agent rushes. If the skill ends in a handover artifact, name that artifact as the only skill-level done condition.
- **Embargo**: withholding an early finding to obey a later step's order. State the escape valve explicitly: order governs presentation, never disclosure.
- **Lucky pass**: a test run passes only because the user volunteered critical input unprompted. Add an explicit probe step instead of relying on luck.
- **Duplication**: the same rule in two places. Keep a **single source of truth**.
- **Sediment**: stale layers left behind because adding feels safe. Delete obsolete rules.
- **War story**: a lesson written as a play-by-play with function names and old constants. State the principle and the smell, and let the codebase hold the mechanics.
- **Implementation index**: pointers to today's file paths, line numbers, or internal functions in a judgment skill. Keep durable principles and acceptance criteria in the skill, and tell the agent to inspect current code.
- **Sprawl**: too long even when every line is live. Move reference content behind pointers, or split by branch or sequence.
- **No-op**: a sentence the model already obeys by default. Test each sentence in isolation and delete any sentence that fails the test.

## Shape

Use this structure unless a strong reason requires another layout:

```markdown
---
name: short-verb-phrase
description: What this does. Use when ...
---

# Skill Title

One short paragraph defining the job.

## Workflow

1. Do the first load-bearing thing.
2. Make the key decision.
3. Produce or check the artifact.

## Rules

- Keep the constraints that prevent common mistakes.
- Link only the references that should be loaded conditionally.
```

## Edit Pass

When you create or revise a skill:

- Prefer **action + plural noun** in lowercase hyphen-case: `audit-tests`, `write-skills`, `compare-screenshots`. Keep the folder name and frontmatter `name` identical. Use an exception when pluralizing distorts the meaning.
- Make the description specific enough to trigger without reading the body.
- Delete any `"when to use"` section from the body.
- Delete stale history, attribution, placeholders, and setup notes.
- Delete file paths, line numbers, current constants, and implementation knobs unless the skill is explicitly a code-navigation runbook. Prefer durable principles plus an instruction to inspect current code.
- Prefer one strong rule over several overlapping bullets.
- Refactor restatements into a leading word where one fits.
- Keep examples short and realistic.
- Add no README, changelog, or extra docs unless the skill instructs the agent when to read them.
- Run manual frontmatter/style check on edited `SKILL.md` and `references/` files alongside the skill validator.

## Done

The skill finishes when its metadata triggers correctly, its body reads in one pass, and a fresh agent follows it without asking why it exists.
