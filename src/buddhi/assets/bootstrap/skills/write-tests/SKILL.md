---
name: write-tests
description: Write tests that pin real behavior instead of implementation details, config values, or lucky samples. Use when adding tests, writing regression tests, fixing brittle or flaky tests, reviewing test diffs, or when refactors break tests without changing behavior.
---

# Write Tests

A good test fails **only** when real behavior breaks, and passes through every refactor or config change that preserves behavior. Bad tests fail the opposite way: red on harmless changes, green while the real path breaks. Every rule below serves that goal.

Default to end-to-end or system-level tests for regression coverage. Use a unit test only for complex business logic where fast feedback speeds development.

To decide whether coverage adds independent proof or which tests to delete, use [audit-tests](../audit-tests/SKILL.md).

## Workflow: tracer bullets, not a batch

1. **Write ONE test at a time.** Assert first, watch it fail on unfixed code, make the code pass, learn, then write the next test. Never write a batch upfront against imagined behavior. Each green cycle guides the next assertion.
2. **Iterate on the fastest focused runner** (one file, one test name), and run the full suite only as a final gate. Check the exit code, not just output, because an empty run and a green run look alike. On failures, read every red test before fixing one.
3. **Before finishing**, prove the test can fail (below) and walk the review checklist.

## What to assert

- **Observable behavior through the outermost practical entry point**: return values, exit codes, persisted rows, HTTP responses, and rendered output. Never assert which internal functions ran or how code computes a value. Use an isolated unit test only for complex logic where fast feedback speeds development.
- **Nothing the compiler already guarantees.** Do not write tests that only re-assert type signatures or rejected argument types. Spend the budget on business rules, arithmetic, branching, ordering, edge cases, and side effects.
- **Actual values, not collection sizes.** On dedup, normalize, or idempotent paths, `length == 1` passes even when normalization fails. Assert that the stored value equals the expected canonical form.
- **Keep system scenarios small.** Use the minimum data and mechanisms needed to prove end-to-end behavior.
- **The design contract, not current behavior.** When a test fails, resist re-measuring and pinning the current output. Write assertions from the stated contract, and update assertions only when the contract itself changes.
- **Deterministic claims tight, stochastic claims as distributions.** Pin invariants with exact thresholds. Assert noisy or tuning-dependent claims (`"A usually beats B"`, `"load balances evenly"`) over multiple runs or seeds as a band. If you must assert a noisy differential, widen the margin and add a `chaos-marginal` comment.

## Seams and mocks

- **Do not couple tests to config — mock the seam.** Tests keyed to live config values break on legitimate config edits. Never hide coupling with `skipIf` conditionals. Pass fixed inputs, or stub the lookup to return fixed values.
- **A test sets the bounds it depends on.** Teams retune unit stats, ranges, prices, and timings often. Boundary tests must define their own fake numbers and probe both sides. Other tests should run far from bounds with minimal setup.
- **Do not over-mock — every mock is a frozen assumption.** Mock at system edges (network, clock, filesystem, third-party SDK, config lookup), never internal collaborators. Never make `"was called with"` the primary assertion when an observable outcome exists. If you must mock three internal modules to test one function, test one layer up.
- **Harnesses must wire the system the way production does.** If a bug appeared only against a real environment, the harness skipped a production input. Fix the harness too.

## Control variables and probes

- **One variable per comparison.** Pin everything else (seed, counts, configuration) across both arms, and disable unrelated mechanisms. When a comparison test breaks, check for leaked mechanisms before editing code under test.
- **Check, do not assume.** Never guess which path fired or where failures originate. Write a throwaway probe that prints public state, keep it out of commits, and delete it once answered (or promote it into a real test).

## Tests run on someone's live machine

A suite that grabs the desktop is a suite people stop running. Use the least intrusive form:

- **Never take focus.** Avoid app activation, `makeKeyAndOrderFront`, pointer moves, simulated clicks, and audio playback. Build the window, drive its model, and assert on the rendered view. Capture offscreen window images instead of screen photos.
- **Write nowhere the user keeps personal state.** Point every test at a scratch home, scratch preferences, and scratch install paths. Never change real config, library files, login items, or installed apps.
- **Batch anything unavoidably visible.** If a test genuinely needs a real launch, run all observations in one launch and note that in evidence.
- **Leave nothing running.** Stop every process, window, and server, and delete every temporary file, including on failure.

## Prove the test can fail

A test you never saw fail is decoration. Falsify any regression test once, especially one written after a fix. Revert or break production code, check that it fails for the expected reason, restore, and check that it passes. Check that the revert actually applied so `"red"` does not silently test fixed code.

## When a test goes red after a change

Triage in order of likelihood before editing:

1. The test encodes **deleted semantics** from an old implementation. Re-spec it to the contract claim.
2. The experiment **lost control of a variable** and a new mechanism leaked in. Pin the variable.
3. The **margin was chaos-tight**. Widen it with a comment.
4. The code is **actually wrong**. Probe state and find the mechanism.

Never tune constants to make one test pass without rerunning neighbors. If two consecutive tweaks break different tests, stop tuning and find the underlying mechanism.

## Review checklist

Walk this list on any test diff, fix issues in the same pass, and rerun the suite:

1. Does an assertion restate a type guarantee? -> delete it.
2. Would it break on a config edit with no logic change, or use `skipIf` on config? -> mock the seam.
3. Do assertions mostly check mocked-internal `"called with"`? -> test one layer up against observable output.
4. Does it pin a single sample of a stochastic outcome? -> assert a distribution.
5. Does it assert a count without the value on a dedup or normalize path? -> add the value assertion.
6. Do production callers still call the function under test? -> if only tests call it, delete both function and test.
7. Can it fail for the right reason? -> falsify once to check.
8. Does it take focus, move the pointer, play sound, or write personal config or app files? -> drive the model, use scratch paths, and capture offscreen.
