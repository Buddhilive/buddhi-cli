---
name: asd-ste100
description: "Use when an agent or system must parse English text without a human to resolve ambiguity. Applies to tool descriptions, error messages, inter-agent instructions, system prompts, and status reports. Triggers: disambiguate, STE100 rewrite, apply Simplified Technical English, plain-language rewrite, controlled-language rewrite. Not for creative or marketing copy."
metadata:
  version: 0.4.1
  source: "Adapted from danyuchn/asd-ste100-skill (MIT License)"
---

# Simplified Technical English (ASD-STE100)

ASD-STE100 is a controlled-language standard from the aerospace and defense industry (ASD, the AeroSpace and Defense Industries Association of Europe). It stops maintenance technicians from misreading English instructions. The standard removes two sources of misreading: words with multiple meanings, and sentences with multiple structures.

This skill adapts that discipline for an **AI agent or downstream system** that parses English strings. It applies to error messages, tool descriptions, inter-agent instructions, status reports, and harness rules.

## When to Use This Skill

- An agent output (explanation, instruction, log message, or tool description) reads as dense, jargon-heavy, or ambiguous.
- Another agent, a translation pipeline, or a non-native English reader will read the text, and misreading has a real cost.
- You write a prompt, system message, skill, rule, or tool description and want to remove ambiguity before a model reads it.
- You want a **before/after** comparison that shows each rule violation and how the rewrite fixes it. Ask for it, because the default output is the rewritten text alone.

This skill is not for creative or marketing copy. STE is flat and literal. Do not apply it to text where voice, nuance, or persuasion is the goal.

## Two Modes

Pick a mode before you rewrite. If the user does not specify a mode, infer it from the text type. Keep the choice internal unless the user asks for the rule table.

- **Strict**: Procedures, error messages, tool and function descriptions, inter-agent instructions, safety text. Apply every rule below, including length limits and one-word-one-meaning discipline.
- **STE-flavored**: READMEs, PR descriptions, changelogs, harness rules, skills, and explanatory prose. Apply the structural rules in full and treat the lexical rules as advisory. Keep sentence length limits, active voice, simple tenses, no phrasal verbs, no semicolons, no nominalizations, and no marketing adjectives. Preserve necessary domain terms.

## Source and Scope

This skill encodes the rule categories of ASD-STE100 Issue 9 (Jan 2025): 53 writing rules across 9 sections. See `references/writing-rules.md` for the full rule summary and citations.

It does **not** reproduce ASD's ~900-word approved dictionary verbatim due to ASD copyright terms. Instead, it applies the underlying principle: pick the plainest, most common word and use it the same way every time. For certified aerospace/defense compliance, obtain the official standard from [asd-ste100.org](https://www.asd-ste100.org/STE_downloads.html).

## Core Rewrite Rules

### Structural rules — apply these

| Rule | Do | Don't |
|---|---|---|
| Active voice | `"The agent deletes the file."` | `"The file is deleted (by the agent)."` — unless the actor is unknown or irrelevant |
| No phrasal verbs (Rule 9.3) | `"Remove the panel."` / `"Start the job."` | `"Take off the panel."` / `"Spin up the job."` |
| One instruction per sentence | `"Open the file. Read line 3."` | `"Open the file and read line 3, then check if it matches."` |
| Sentence length | ≤20 words for instructions/procedures, ≤25 words for descriptions | Long compound or subordinate-clause sentences |
| No semicolons (Rule 8.1) | Split into separate sentences | Any semicolon (`;`) at all |
| Noun clusters | ≤3 words stacked as a noun phrase (`"fuel pump valve"`) | 4+ word noun stacks (`"high pressure fuel pump inlet valve assembly"`) |
| No ellipsis | Keep the subject, verb, and article explicit | Drop words to save space |
| Keep modality | `"The request **may have** failed."` stays `"may have"` | Promote a hedge to a fact (`"The request failed."`) |
| Paragraph limits | One topic per paragraph, ≤6 sentences | Multi-topic paragraphs |
| Lists for sequences | Use a numbered or bulleted list for 3+ steps or conditions | Bury a sequence inside one prose sentence |

### Lexical rules — direction of travel only

| Rule | Do | Don't |
|---|---|---|
| One word, one meaning | Pick one verb for one action and reuse it every time (always `check`, not `check`/`verify`/`confirm`) | Rotate synonyms for the same action across one document |
| One part of speech per word | `"Apply oil to the valve"` (`oil` = noun) | `"Oil the valve"` (`oil` = verb) |
| Verb, not noun (Rule 3.7) | `"Analyze the log."` | `"Perform an analysis of the log."` |
| Domain terms | Keep necessary technical nouns/verbs, and define them once if uncommon | Use undefined jargon |

### Simple tenses — apply with one exception

STE permits infinitive, imperative, simple present, simple past, simple future, and past participle as adjective. Exclude present perfect and other compound forms (`"we received the report"`, not `"we have received the report"`).

**Exception**: Where the compound form carries current relevance or modality that the simple form cannot express (e.g., `"The job has completed"` or `"may have failed"`), keep it and flag the departure.

## Scan Checklist

Scan for these six mechanical habits before rewriting:

1. **Synonym rotation** — multiple names for one concept (`user` / `customer` / `client`). Pick one and reuse it.
2. **Hedge stacking** — filler qualifiers (`it is important to note that this may potentially help`). State the claim or remove filler.
3. **Nominalization** — actions frozen into nouns (`perform an analysis of`). Use the verb (`analyze`).
4. **Marketing adjectives** — unmeasured claims (`seamless`, `robust`, `powerful`, `cutting-edge`, `effortless`, `blazing-fast`). Remove or replace with measurements.
5. **Run-on sentences** — multiple ideas joined by semicolons or dashes. Use one idea per sentence.
6. **Soft phrasal verbs** — `spin up`, `reach out`, `dive into`, `kick off`, `circle back`, `touch base`. Use single plain verbs (`start`, `contact`, `read`, `begin`).

## Process

1. Pick the mode (**Strict** or **STE-flavored**).
2. Read the input text once for meaning before changing any word.
3. Run a deterministic first pass with `references/writing-rules.md` (via `terminal-runner`, using `--json`, `--baseline N`, or `--disable rule1,rule2` as needed).
4. Rewrite each flagged sentence while preserving every fact, condition, scope qualifier, and hedge/modality. Never add facts not stated in the source.
5. Output the rewritten text alone by default (plus `Kept as-is:` on one line if you keep a longer phrase for precision). Output a before/after rule table only when the user asks for reasoning.
6. If the input already complies, state that it complies without forcing changes.

## Additional Resources

- `references/writing-rules.md` — summary of the 9 rule sections and dictionary structure with citations.
- `examples/before-after.md` — worked examples for rule illustrations and agent outputs.
- `references/writing-rules.md` — deterministic stdlib-only linter (`--json`, `--baseline`, `--disable`, `--selftest`).
