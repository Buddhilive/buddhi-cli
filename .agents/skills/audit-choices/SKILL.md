---
name: audit-choices
description: Audit the choices an implementing agent made, not its diff. This pure decision audit traces session history into a choices ledger, changes no code, and never blocks an unsupervised run. Use when reviewing AI decisions before merging, integrating a subagent pass, or checking a point fix.
---

# Audit Choices

Given a clear decision, an agent implements it faithfully. Wherever the task leaves gaps, the agent decides silently, and the diff hides that choice. Reviewing thousands of changed lines does not scale, and it checks execution instead of design. Audit the **choices**: list every decision the implementer made alone, judge each choice, and record the verdicts.

This audit focuses on architecture rather than bugs. Working code can still rest on unapproved decisions: a data shape, storage location, dependency, API contract, or memory-speed tradeoff. Future work inherits every one of those decisions, so the user must know they own them.

This audit changes no code and can run at any time. **Trace back** every step this session took and every step each subagent took. Collect every decision not stated in the original spec or prompt. Acting on the verdicts belongs to the caller: the implementing workflow mid-run, or the user after reading the report.

Two ways in, same audit:

- **Called by a workflow** (per pass or per slice): audit that pass, append entries to the ledger, and return. The workflow presents the ledger when it hands back.
- **Called directly by the user**: audit the whole change (session, branch, or named change) and present the report immediately. Recommend edits, but change nothing.

## Workflow

1. **Elicit and trace back.** When an implementer finishes, ask: `"While working on this, which choices did you make that you're not confident of? List all."` Treat the self-report as a start, because agents under-report. Trace session steps, subagent reports, diffs, and commits to collect every unprompted decision. Sweep architectural categories: data shapes, storage and naming schemes, API contracts and error behavior, dependencies, concurrency tradeoffs, scope interpretations, and patterns future code will copy. Choices that the plan delegated explicitly are discretion, not audit items.
2. **Triage each choice on evidence.** Ask whether the plan forced it or the agent invented it. Judge invented choices strictly: is this the general solution, or a fix shaped to one failing case? Assign a verdict per choice: **sound**, **unsound**, or **needs-user**. Add a **confidence** level showing how sure you are that the user would make the same call. Reserve `needs-user` for user-only calls (taste, product direction, external cost), and attach a reversible provisional call so an unsupervised run never stalls.
3. **State the replacement decision, not a patch.** For each unsound choice, state the decision to redo the work from: the general property that must hold. Do not sketch an edit to layer on top. A patch over a bad decision preserves the bad decision.
4. **Bank every choice in the ledger** (below). Promote load-bearing sound choices into the plan handoff so later passes treat them as givens.
5. **Present the ledger grouped by verdict, ranked by confidence.** Each verdict group maps to an action: `needs-user` (decide, with provisional calls), `unsound` (redo, with replacement decisions), and `sound` (acknowledge). Rank choices inside each group by confidence, least confident first. For long ledgers, open with the two or three least-confident choices overall. Compress only trivial discretion (internal naming, cosmetic calls) into a one-line count.

   **Write every entry ELI5 by default.** Write each entry in the [eli5](../eli5/SKILL.md) register: a concrete scenario walked end to end (trigger, current behavior, unbuilt alternative). Define every term of art at first use. Add pseudocode when the choice governs control flow, ordering, or timing. `"A gated ask is dropped, not deferred"` is a headline, not an entry. The ledger must stand alone without the diff, spec, or transcript.

## The Choices Ledger

Keep a dedicated file beside the plan: `choices.md` (`.buddhi/.buddhi/specs/<branch>/<branch>/choices.md` when a spec owns the work). Write one entry per audited choice:

- **When**: pass or commit where it landed.
- **The choice**: a one-line headline, followed by the ELI5 scenario (trigger, current behavior, unbuilt alternative) with terms defined in place.
- **The gap**: what the plan left unspecified that forced the choice.
- **The reach**: what future work this decision constrains or enables.
- **Verdict**: `sound`, `unsound`, or `needs-user`, with a one-line reason. Include the replacement decision for `unsound`, or the reversible provisional call for `needs-user`.
- **Confidence**: `low`, `medium`, or `high` (ranks the report, ascending).

Rules of the ledger:

- Banked means settled: treat a choice already in the ledger or plan as a given for later passes. Never re-list or re-decide it.
- Use the ledger as a plan-quality signal. If entries cluster in one slice, reslice or refine that part of the spec.
- **ELI5 survives every rewrite.** The headline plus walked scenario with defined terms is the *storage* format, not polish. When consolidating or merging entries at closeout, keep the full scenario and define every invented term (`"the retry envelope"`, `"the evidence seam"`) in place.

## Rules

- **`"It works"` is not a verdict on the choice.** Watch for coincidental fixes: a resized buffer, bumped timeout, or special case that covers one failing input while the root cause stays dormant. Ask what property guarantees the fix in general. If the answer is `"this case passes,"` mark the choice `unsound`.
- Declared success is the point of maximum risk. Never skip the audit because the result looks clean.
- Treat an empty list on nontrivial work as a red flag. Probe what the task left unspecified.
- Change no code, tests, or build state during the audit. Read anything, run existing tests, or write transient probes for evidence, then delete every probe before handback.

## Done

The audit finishes when every invented choice has a ledger entry with a verdict and every `unsound` entry names the replacement decision. Every `needs-user` entry must include a reversible provisional call. Present the ledger (grouped by verdict, least-confident-first, ELI5-readable) with the tree untouched.
