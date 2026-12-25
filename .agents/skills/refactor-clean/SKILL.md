---
name: refactor-clean
description: Refactor cleanly instead of layering sediment. Use for renames, stale names, legacy leftovers, changed scope, duplicated concepts, local adapters, obsolete owners, or overloaded modules.
---

# Clean Refactoring

Replace the old shape with the simpler shape the codebase would want if designed today. Refactoring moves ownership until every concept has one clear home. That works both ways: merge N duplicated owners into one, or split one overloaded module into the owners it hid.

## Workflow

1. Sweep names in every touched path, even when no structural refactor applies. Ask whether each name matches the concept's current scope. Rename misleading files, symbols, imports, and exports right away, and update every consumer, test, doc, and instruction in the same pass.
2. Name the concept lacking one clear owner: duplicated across owners, or fused into one overloaded module. Identify what needs one owner: environment, pricing rule, geometry source, state machine, data contract, renderer phase, API shape, UI state, or test oracle.
3. Find every current owner and consumer. Treat wrappers, aliases, local constants, copied structs, migration comments, and `"temporary"` branches as sediment until proven otherwise.
4. Run a deletion pass before relaxing checks or making inputs optional. For each input, flag, guard, fallback, and adapter in the path, ask what required behavior breaks if you delete it. Trace writers, transport, readers, validators, and consumers against the authoritative owner. If deleting it preserves required behavior, delete the mechanism and its call-site, test, and doc residue.
5. Promote any remaining concept to its natural home. Pick the module that would own it from scratch, then point old call sites directly to that owner. Delete or collapse the stale path in the same pass.
6. Keep compatibility only for an identified consumer and concrete behavior that deletion would break. Old inputs that callers can safely ignore need no parser, validator, or adapter. If a bridge becomes necessary, keep it small and add a deletion condition.
7. Check behavior through consumers, including affected failure and retry paths. Search again for the deleted mechanism across code, tests, docs, and agent instructions. Finish only when every retained mechanism has a named consumer and preserved behavior.

## Rules

- **Every line is debt — the best mechanism is the one you do not write.**
  Before adding any guard, validator, convergence path, or cleanup path, check two gates:
  1. **Does the platform already do this?** Read the framework you are working around (its crons, retries, defaults, lifecycles). A hand-built janitor beside a component that already cleans itself is pure debt.
  2. **Does the failure it guards change any real outcome?** Trace the guarded condition to its consumer. If the consumer ignores order, or if only our own write path produces the data, delete the branch. Ask which caller can produce the bad state. If the answer is `"none"`, delete the branch.
  The bar is not `"is this correct?"` because defensive code is usually valid. The bar is `"what breaks, for whom, if this line disappears?"`
- **Measure the change, and treat a bad size-to-behavior ratio as a shape defect.** Count production code apart from tests and docs, and comments apart from logic:

  ```
  git diff --numstat <base> -- ':!specs' ':!*.test.*' ':!**/test-harness'
  ```

  Read the added lines, not just totals. **A small behavior change costing many lines signals a shape mismatch.** It points to a special case over a general case, a second owner, or a bridge wrapper. Rework the shape instead of committing a long explanation. Keep formatter churn in untouched files out of the commit. List new crons, columns, indexes, endpoints, dependencies, or flags separately.
- **Do not over-weight sunk cost.** `"It already works"` is not a reason to keep a bad shape. When behavior must survive, pin it with tests at the consumer surface and swap the architecture underneath.
- Prefer one shared primitive over N adapters. Use an adapter only at an external boundary or as a short-lived migration seam.
- **Split a module that owns too many concepts.** When one file accumulates unrelated responsibilities, divide it along ownership seams so the original thins to composition. Past ~1000 lines is a smell, not an automatic rule. A split succeeds when each new module owns a nameable responsibility and import pressure drops.
- **Know what already exists before writing something new.** Search the codebase for an existing shape, calculation, asset, state machine, or data contract first. Reuse it, merge near-duplicates, or extract a shared core before writing new code.
- Do not keep dev-only compatibility by default. Move unshipped scaffolding to the clean contract right away.
- **Zero lineage signaling: name things for what they are, never for where they came from.** Delete history in identifiers (`foo-v2`, `foo-new`, `foo-legacy`) and lineage comments (`"previously this was..."`, `"moved from X"`). Ask whether someone joining today would pick that name. Rename internal symbols across all consumers without hesitation, and keep external persisted keys only for identified consumers.
- **Prefer the idempotent contract over refusal.** When a caller retries an operation (`"Install X"` when X is already installed, deleting absent items, unsubscribing), return success if the end state already matches. Refuse only when a different item occupies the name and honoring the request would destroy it.
- **Constrain the model to what production actually writes.** Enforce write-path constraints instead of writing schemas that force every consumer to handle impossible states.
- Make ownership visible in stats, tests, or debug output when divergence caused the bug.
- **A check that re-derives a value the code computes will drift from it.** Export the owner's computed value and consume it directly instead of recomputing geometry or state independently.
- **A symmetric or featureless placeholder can hide an orientation or coordinate bug.** When you swap a placeholder for a real asymmetric asset, re-check orientation and framing.
- Update the spec or handoff with the new invariant, not a mechanical file list.
- If the refactor widens into unrelated behavior, slice it: land the shared contract first, then port consumers in reviewable passes.
