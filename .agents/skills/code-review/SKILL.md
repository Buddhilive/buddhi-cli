---
name: code-review
description: Review changed code for naming, stale references, unnecessary complexity, and comment quality. Use after completing implementation work, before committing, or when the user asks to review or audit code.
allowed-tools: Read Grep Glob Bash
---

# Code Review

Review the diff or specified files against these principles.

## 1. Names must reflect current reality

- Variable and function names must describe what they are now, not what they used to be.
- If the underlying mechanism changed (for example, FUSE to NFS), update all related names.
- Ask whether a new reader would be confused by the name.

## 2. No stale references

- After refactoring, search for references to the old approach: dead detection logic, abandoned feature flags, and comments mentioning deleted code.
- If you tried something and reverted it, delete all traces. The codebase must read as if the current approach was always the plan.

## 3. Simplify detection and guard logic

- A gate such as `"can this feature run"` must check the one condition that matters.
- Do not chain fallback checks (`binary exists OR source exists OR toolchain exists`) when one check covers the condition.

## 4. Comments document WHY, not WHAT HAPPENED

- **Keep:** non-obvious technical discoveries, platform quirks, and `"if you remove this, X breaks because Y"` notes.
  - Good: `// com.apple.provenance causes SIGKILL when spawned as child process`
  - Good: `// umount while server is alive panics the macOS NFS client`
  - Good: `// NFS client uses cookie verifier to decide if cached readdir is valid`
- **Delete:** narrative of what a team tried, abandoned, or renamed.
  - Bad: `// We changed this from cp to cat to work around the provenance issue`
  - Bad: `// Wrapper added because FUSE-T was zero-padding (see commit abc123)`
  - Bad: `// Previously this was called fuseAvailable but we renamed it`
- **Delete:** comments that restate what the code does without adding reasoning.
- **Flag ambiguous prose** in comments, docs, and tool descriptions (long sentences, semicolons, phrasal verbs, or vague wording).
- Often you need no comment at all.

## 5. Separate install-time from runtime

- Install scripts set up prerequisites such as toolchains and system dependencies.
- Runtime commands handle compilation, caching, and binary management.
- Do not mix these roles. If an install script compiles binaries that runtime also compiles, fix that split.

## 6. No intermediary artifacts

- After iterating through approaches, delete logic that existed only as a stepping stone.
- If you added a workaround for approach A and switched to approach B, delete the workaround.
- The code must read as if written from scratch by someone who knew the right answer.

## 7. Tighten guarantees after changes

- When a change guarantees a state (a variable stays set, a file always exists, a function always returns), audit downstream guards. Check code that still handles the old optional state.
- Delete redundant null checks, fallback defaults, and `if (x)` guards on values that can no longer be null.
- Prefer `const` over `let` when reassignment is no longer needed.
- **Never suppress a signal.** Avoid `_` prefixes on unused parameters, `// @ts-ignore`, `eslint-disable`, and `as any`. Delete unused parameters across every caller, fix mismatched types, and rerun the checker until zero errors remain.

## 8. When changes tangle, start clean

- If a file went through three or more rounds of conflicting edits, run `git restore` and apply only the needed changes.
- Starting clean is faster and less error-prone than surgical fixes on a tangled file.

## 9. Tests must assert actual values, not just collection sizes

- When testing deduplication, normalization, or idempotent operations, assert on the **stored value**, not only `toHaveLength(1)`.
- Length alone does not prove the logic worked because a broken normalizer could drop one input or store unnormalized forms.
- Add a value in format A, then add it again in format B. Assert that count equals 1 and the stored value matches the normalized form.
- Bad: `expect(data.phones).toHaveLength(1)`
- Good: `expect(data.phones).toHaveLength(1); expect(data.phones[0]).toBe('+12125551234')`

## 10. No thin wrappers or re-export-only modules

- If a module only forwards another package's functions or types, delete it and import the original package directly.
- Do not keep local compatibility shims for scaffold code or unshipped branch work. Replace the scaffold outright.
- Avoid re-export barrels (`export * from ...`) unless they define a public boundary with project-specific semantics.
- Use the upstream API name directly instead of inventing local aliases such as `discoverAll()` for `loadSkills()`.

## 11. Extract only around real ownership boundaries

- Do not split files solely to reduce line count. A new file must own a coherent responsibility.
- Extract modules when they group related policy, state transitions, resource handling, or domain behavior.
- Do not move one-off helper functions into a new file if callers still need all internal details to use them.
- A good split reduces import pressure in the original file because dependencies move with their owner.
- If extraction increases indirection without clarifying ownership, keep the code local.

## 12. Decouple tests from implementation — drive the system end-to-end

The best test suite stays decoupled from internal implementation. Exercise the backend by driving the frontend, and exercise a module through the same entry point a user uses. Tests that poke internals freeze internals, while tests on the public surface let you refactor underneath.

- **Prefer the outermost entry point that gives a fast, deterministic signal.** CLI binary > top-level exported function > internal helper > private method.
- **Test behavior, not structure.** Assert on observable outcomes such as exit codes, stdout, rendered output, files on disk, HTTP responses, and persisted rows. Do not assert on internal call order or intermediate shapes.
- **A passing test must mean a real user gets the right result.** Do not stub the unit under test, bypass the router/parser, or hand-build internal events that production builds from raw input.
- **Harnesses must wire the system the way production wires it.** Pass equivalents for optional inputs that production always sets, such as status streams, config, and environment variables.
- **Coupled tests are a refactor tax.** If renaming an internal function breaks dozens of tests without changing user-visible behavior, rewrite those tests against the outer surface and delete the brittle tests.
- **Default to end-to-end or system-level regression tests.** Use unit tests only for complex business logic where fast feedback speeds development.

## 13. A failing check can be a toolchain defect, not a code defect

Before adding a cast, pinning a value, or changing code for a checker, isolate the cause. Check whether the failure is a code defect or a toolchain artifact. Patching code to satisfy a broken tool masks the real problem.

- **Reproduce under the exact toolchain that reports the failure**, using the CI or deploy version and config rather than only a local version.
- **If the same source passes under the pinned tool, the code needs no change.** Fix the toolchain version or config instead of patching the code. When output is ambiguous, force the tool to print the computed value, type, or error.
- **Keep local and CI toolchains identical.** Version drift turns every green local check into unreliable evidence.

## 14. Identity comes from auth, never from the caller

- Resolve acting identity (org id, tenant id, workspace id, user id, actor) from the authenticated request, never from caller-supplied arguments.
- Accept a caller-supplied actor only on trusted internal calls when a valid internal key is present. Otherwise derive identity from auth and reject the supplied id.
- To scope to a child inside the authed scope, take the child id and check that it belongs to the auth-derived parent.

## 15. Public API actions are thin auth + dispatch, not inlined business logic

- A public route authenticates, checks input, derives identity, and dispatches to a model function or internal action. Keep that wrapper thin as the auth and runtime boundary.
- Do not inline third-party SDK, analytics, or email logic into the public boundary. Move that logic behind the dispatch.
- In Convex, do not add `'use node'` to a file holding many actions just to satisfy one action. Split auth+dispatch (default runtime) from `services/<thing>.ts` (`'use node'`).

## 16. Public endpoints ship at minimum scope

- One route handles one item per request. Do not add `/batch` variants, pagination, or filter params before a concrete second caller needs them.
- Inline small schemas in the route instead of hoisting a 4-line schema into `schemas.ts` before reuse exists. Skip body-size caps unless body size has no upper bound.

## 17. Reuse existing types — derive, don't redeclare

- If a type exists upstream (schema validator, protocol package, generated client, SDK), use it directly instead of redeclaring its shape inline.
- Derive variants with `Pick`, `Omit`, `Partial`, `Parameters`, `ReturnType`, `Extract`, or `Exclude`, or with `Infer<typeof V>`, `FunctionArgs<typeof api.x.y>`, and `z.input`/`z.output`.
- Bad: `type UserSummary = { id: string; name: string; email: string }` next to `User`. Good: `Pick<User, 'id' | 'name' | 'email'>`.

## 18. Filter at the index, never `take()` + post-filter

- When a list query returns a sub-bucket of a table (active vs archived, `status === X`), the **index** must filter. Do not call `.take(N)` on an unfiltered query and `.filter()` in JS.
- `.take(N)` reads the first N rows in index order. If those rows belong to the other bucket, post-filtering returns zero even when hundreds of matching rows exist later.
- Put the discriminator in an index and use `.withIndex(..., q => q.eq(...))` or `q.gt(field, 0)`. Apply the same rule to `.first()`, `.unique()`, and existence probes.

## 19. Never `.collect()` — bound the read with `.take(N)`

- Convex `.collect()` reads every matching row with no upper bound. Growing per-tenant tables eventually pull thousands of rows on one reactive tick and degrade client reactivity.
- Replace `.collect()` with `.take(N)` where N sets a safety ceiling above today's working set (100 or 1000). Apply the same rule to `.withIndex(...).filter(...).collect()`.
- If you genuinely need every row (a migration, admin dump, or one-shot maintenance), document why in a comment. Run it from a cancellable mutation or action, never a reactive `query`.

## 20. Don't remap rows just to rename or default fields

- Object-literal `.map()` calls that copy every field to rename two fields or default `undefined` to `false` add noise and drop new columns silently. Return the row directly, or use `Pick`, `Omit`, or destructure-and-rest.
- Strip storage-only fields (`_id`, `_creationTime`, internal ids) once with destructure-rest: `return rows.map(({ _id, _creationTime, ...row }) => row)`.

## 21. Internal APIs carry no version or compat machinery

- When we own both producer and consumer, do not add `protocolVersion` fields, version negotiation, capability flags, or `"older caller"` branches. Deploying is the version.
- Handle skew by asymmetric field parsing: parse **requests strictly** (reject unknown fields) and parse **responses/events tolerantly** (ignore unknown fields).
- Flag smells such as unused version literals, `if (payload.v >= 2)` branches for internal callers, or strict response parsers. External APIs that we cannot redeploy version at the route (`/v1/`), not per field.

## 22. Things that must agree need one owner

- When two declarations must stay consistent but can change independently, they drift. Give the shared decision one home and derive each site from it.
- Where near-twins legitimately differ, document the difference in code so a reader can separate intent from drift.

## 23. Don't hoist a single-use value into a named const unless it earns the name

- A module-scope `const` referenced once adds indirection because the reader must jump to its declaration. Inline it at the call site with a short comment explaining why.
- Keep a single-use named `const` only when at least one condition holds:
  - Operators or readers tune it often (timeouts, limits, thresholds, retry budgets).
  - It sits in a cluster of related constants (`*_TIMEOUT_MS`, limit tables, enum members).
  - It carries an export, a type reference, or co-location with data it parameterizes.
- Bad: `const STOP_SESSION_CONNECT_TIMEOUT_MS = 5_000` used in one `runAction({ connectTimeoutMs: STOP_SESSION_CONNECT_TIMEOUT_MS })`.
- Good: `connectTimeoutMs: 5_000, // 5s: a cold sandbox must not hang on the 60s default connect` at the call site.

## 24. Batch loops isolate per-item failures — one bad item never starves the rest

- Every loop over independent work items (sweep, cron batch, queue drain, fanout) must catch errors per item and continue. Collect failures into a `failed` list or log.
- In transactional contexts (such as a database mutation advancing a cursor), an uncaught throw rolls back cursor progress so the same page reruns forever. Catch at item boundaries whose writes are idempotent.
- Exit early only for provably batch-wide failures (the shared downstream is unreachable). Exclude completed items from the selection query so healthy items do not re-queue behind a failing item.
- Accepted patterns: per-item `try`/`catch` adding to `failed`, `Promise.allSettled` keyed by item, or catch-record-continue followed by rethrowing the first error after the pass.
- Bad: `for (const ws of candidates) { await archive(ws); await mark(ws) }` inside an hourly cron.
- Good: wrap the per-item body in `try`/`catch` and push `{ workspaceId, error }` onto a `failed` array.

## 25. Renaming what users see means sweeping what tests see

- User-facing copy, accessible names, routes, and `data-*` attributes anchor external test layers (live-staging harnesses, journey suites, monitors). A rename that passes local gates can break those suites later.
- When a change renames visible copy or restructures a surface, search the whole repo (including test-harness and e2e packages) for old strings and selectors. Update every anchor in the same diff.
- Prefer an owned `data-*` attribute over display text for journey test anchors so copy can change without breaking tests.

## 26. Leave the code better than you found it — a tidy diff is not worth an untidy repo

- **Never revert an incidental improvement to keep your diff focused.** If the formatter, linter, or codemod cleans untouched files, commit those fixes too.
- **Delete dead code in the pass that finds it.** Delete dead columns, arguments, functions, exports, and test-only targets along with comments defending them.
- **Fix false comments in place.** A wrong comment actively misleads future readers.
- **Fix latent bugs your change exposes.** Making a rare path run every time exposes ordering bugs and unreachable cleanup that now belong to your change.
- **Check before deleting or rewriting.** Search for consumers and run tests before deleting code you believe is dead.
- **Keep scope bounded.** Do not smuggle unrelated behavior changes or opportunistic module rewrites into a feature commit.

## Your task

Review: $ARGUMENTS

If you give no arguments, review `git diff --staged` or `git diff` (unstaged changes).

Run `buddhi scripts ste-lint` on changed docs, skills, and prompts.

For each issue found, cite the file and line number. Group findings by category. End with a clean or not-clean verdict.
