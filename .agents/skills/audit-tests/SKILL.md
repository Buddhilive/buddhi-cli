---
name: audit-tests
description: Audit whether tests earn their maintenance cost and which suite owns each contract. Use when pruning redundant tests, investigating implementation coupling or test-only hooks, reviewing proposed coverage, or auditing a subsystem. Use write-tests to apply changes.
---

# Audit Tests

Audit **independent proof**: what bug would escape if this test vanished? The result maps contracts to surviving tests, with evidence for what to keep, repair, combine, or delete. Fewer tests is not the goal. Lower maintenance for equal or better confidence is the goal.

[write-tests](../write-tests/SKILL.md) owns how to write and falsify a test. This skill owns whether that test adds proof and where that proof belongs. [review](../review/SKILL.md) owns closing out changes.

## Workflow

1. **Bound the audit.** Read the repository and scoped instructions, then pick one production responsibility. Find its tests, fixtures, shared suites, and CI selection rules. Record the starting revision, local changes, and test results before editing. Separate existing failures from unrun tests.
2. **Trace the claim.** Read each candidate in full, including parameter rows, beside the production entry point and reached code. Inspect callers, sibling implementations, overlapping coverage, and history explaining why the test exists. Inspect dependency code or types when the claim depends on them. Record what the assertions actually detect.
3. **Record a disposition before editing.** Use the evidence record below. Report material findings as soon as you spot them. An audit-only request ends with this evidence and a proposed batch, with no deletions.
4. **Choose the surviving owner.** Look across records for whole redundant layers, not just weak assertions. Name the suite that will own each contract and every unique case it must absorb. Prefer a real path with controlled dependencies over replaying internal collaborators. Another layer earns coverage only for failures the chosen owner cannot expose.
5. **Change one coherent boundary.** When implementation is in scope, add unique cases to the surviving suite via [write-tests](../write-tests/SKILL.md) before deleting their old home. Extend existing cases and fixtures instead of cloning setup. Delete unneeded test hooks in the same batch after checking production consumers. Update test discovery and CI registration when moving suites.
6. **Prove preservation.** Compare deleted assertions against survivors to spot lost contracts or assertions that cannot fail. Falsify repaired or moved regression coverage using [write-tests](../write-tests/SKILL.md). Isolate temporary production edits, restore original bytes, and check that targeted proof passes. Report baseline failures separately, and investigate any new failures.
7. **Close the batch.** Run [review](../review/SKILL.md), then reconcile the evidence record with shipped changes. Report unresolved failures and unrun tests explicitly. A smaller green suite alone does not prove deleted coverage was redundant. The contract map and preservation evidence prove that.

## Evidence record

For each candidate, record its location, name, detectable failure, reason for existing, production consumers of supporting hooks, and decision:

- **Keep:** identify the independently protected contract. Moving a file does not change this decision.
- **Repair:** preserve the contract, and replace an assertion that is weak, misleading, or on the wrong boundary.
- **Combine:** identify the destination suite and the unique cases it must prove before deleting the original.
- **Delete:** identify stronger surviving proof, or show that no contract exists to protect.

Include supporting source or history evidence, unlocked cleanup, risk, and validation command. Keep missing evidence as an open question, not a deletion.

## False confidence

Use these as investigation prompts, not automatic deletion rules:

- **Circular evidence.** Expected output comes from the tested helper, or a fixture copies an inventory from production. Find an expectation independent of implementation.
- **Exercise without a claim.** Executing lines, copying identities, or listing exports can raise coverage without catching defects. Check whether execution enforces anything real.
- **The harness does the job.** A mock implements the promised behavior, or a persistence check reads a store the real path never writes. Sharing one fake across different dependency APIs hides their differences.
- **The wrong cause goes red.** A negative case hits another guard or never reaches the target branch. Check the failing condition, and check that every parameter row reaches its claim.
- **Declarations posing as behavior.** Source greps, import lists, capability flags, and internal call shapes can pass while the user path fails. Trace the promised behavior.
- **One proof repeated.** Private helper tests, per-provider replays of shared logic, and duplicate layers can protect one contract. Keep distinct transport and lifecycle risks, not copies of the same scenario.
- **Tests keeping code alive.** A helper or escape hatch exists only because tests call it. Move proof to the real entry point and delete the test-only mechanism.

## What earns retention

Behavior includes compatibility and operational contracts: API and SDK shape, wire bytes, prompts, defaults, configuration, migrations, storage, security, and platform behavior. Cross-language agreement, package contents, release rules, and architectural boundaries also belong here. A static assertion can be their cheapest independent proof. Observable ordering also belongs here.

Ask whether the test survives an internal rename while catching a broken external promise. Exact bytes often matter for a protocol, while private identifiers usually do not. Neither slowness nor resemblance to implementation justifies deletion. Avoid refactor-sensitive coverage when tests can exercise the real contract directly.

An existing failure may be a product defect. Reproduce and investigate it, and never delete a valid claim to make the audit green. Repair in-scope defects separately with a failing control and passing repair. Record unrelated defects as follow-ups and keep their coverage.

## Whole-subsystem sweeps

Scale accounting before scaling edits:

- Inventory every owned test, including shared suites and integration, QA, or live harnesses. Assign each test to one production responsibility, even when file prefixes disagree. Record baseline outcomes and test/support size.
- Give every declaration a disposition and evidence. A parameter table can share one record only when all rows deserve the same decision. Make a second pass to pick surviving suites and retired layers.
- Delegate read-only discovery by responsibility when agents are available, and keep edits to shared fixtures under one owner. Each batch must add no unexplained failures.
- Use an independent reviewer to compare deleted coverage with its new owners. Resolve every reported gap with restored proof or rejecting evidence, and show that each restored contract catches a deliberate defect.
- If the base advances, inspect new cases in files marked for deletion and carry their contracts forward. Follow repository integration rules, then rerun subsystem and integration tests on the new revision.

## Done

Hand off the contract map, decisions with reasons, production simplifications, retained tests, preservation gaps with resolutions, and run commands. For broad sweeps, include before/after size for production, tests, and support separately, plus remaining batches and integration state. Claim a complete subsystem audit only when the inventory has zero unexamined entries.
