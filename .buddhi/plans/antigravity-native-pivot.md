# Plan: Drop SDD, serve Antigravity "Plan" and "Grill-me" via the capability graph

## Goal
- Remove all Spec-Driven Development (SDD) code, skills, templates, CLI.
- Keep Buddhi as an MCP server that supplies *supporting* capabilities (skills, rules, agent playbooks) to Antigravity's built-in `/plan` and `/grill-me`, retrieved dynamically.

## Confirmed decisions
1. (Confirmed) `review` and `verify` are not SDD-specific → **keep, but move into the graph DB** (no longer pinned on disk).
2. (Confirmed) Migrator deletes legacy SDD skills/templates in old repos **only if the file hash matches the bundled copy**; modified files are left in place with a warning.

## Assumptions
- Native slash commands (`/plan`, `/grill-me`) are owned by Antigravity; Buddhi must NOT ship same-named skills. It only injects context via MCP.
- No on-disk skills remain in `.agents/skills/` after `buddhi init`; only the tiny rule, hooks, `mcp_config.json`, `memory/`.
- Existing `.buddhi/specs/` content in user repos is left untouched (never deleted).

## Domain classification
- Backend/MCP, database/catalog, testing, git. No frontend/deploy/security-scope change → dispatch skipped (specialists also fail to launch in this env; plan grounded in direct grep of the repo).

## Steps

### 1. Remove SDD code
- Delete `src/buddhi/sdd/` and `src/buddhi/cli/cmd_sdd.py`; drop `sdd_app` registration in [app.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/cli/app.py#L11-L23).
- Delete bootstrap skills `specify, spec-plan, spec-tasks, implement, close-spec, handoff-spec` and templates `spec/plan/tasks/checklist/agents-template.md` from `src/buddhi/assets/bootstrap/`.
- Move `review`, `verify` out of `bootstrap/skills/` into catalog sources (step 3).
- Remove `.buddhi/specs/001-*` from this repo (or archive); remove `SDD` wording from `AGENTS.md` and `pyproject.toml` package-data.

### 2. Replace the SDD allowlist and phase model
- [config.py#L25](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/core/config.py#L25): remove `SDD_SKILLS`; add `LEGACY_SDD_SKILLS` (the 8 names) used only by the migrator to **purge** them from old repos' `.agents/skills/` (DB-commit-first, symlink-safe, `--dry-run` preserved).
- [migrate.py#L176](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/capabilities/migrate.py#L176): the SDD skip becomes "delete legacy SDD skills, do not import them"; all other skills still migrate to the graph. Custom user skills keep current preservation rules.
- New phase vocabulary in [session.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/capabilities/session.py) / [gating.py](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/capabilities/gating.py): `plan`, `grill`, `build`, `verify`, `review`, free-form still accepted but normalized. Update tool docstring of `buddhi_set_state` and `models.py` enum (line 14).

### 3. Re-author the catalog (`assets/catalog/manifest.json`, built via build script)
- Drop SDD nodes/edges (`sdd-lifecycle` workflow, 8 SDD skills).
- Add graph workflows: `plan-support` and `grill-me-support`.
- New supportive skills (small, token-lean, `required_phases` gated):
  - **plan phase**: `okf-context`/codebase-grounding, `system-design`, `explore-unknowns`, plan-quality checklist (steps, files, verification, risks), `write-tests` strategy, `refactor-clean`.
  - **grill phase**: `grill-interview-prompts` (question taxonomy: purpose, constraints, failure modes, one-question-at-a-time with proposed answer), `explore-unknowns`, `system-design` trade-off probes.
  - **build/verify/review**: `verify`, `review`, `code-review`, `write-tests`.
- Edges: `plan-support` → `requires_skill` {system-design, okf-context, plan checklist}; `grill-me-support` → {explore-unknowns, grill prompts}; rules (`harness-core`, `antislop`, `a11y`) via `applies_rule` gated on file globs.
- Remove `quick-plan`/`spec-plan` dependence on specialist subagents in node text (they break in this env); reference built-in Plan mode instead.

### 4. Retrieval + MCP surface
- Keep the 8-tool surface. Add hint text to `buddhi_discover_capabilities` description: "call at start of /plan or /grill-me with phase=plan|grill".
- Add alias map so Antigravity-supplied command names (`plan`, `grill-me`) set phase automatically via `buddhi_set_state`.
- Update `buddhi://index` resource to list phase → workflow entry points.

### 5. `buddhi init` / bootstrap
- [cmd_init.py#L22-L30](file:///C:/DevDojo/Buddhi/buddhi-cli/src/buddhi/cli/cmd_init.py#L22-L30): rewrite generated `.agents/rules/buddhi-mcp.md` — instruct: on `/plan` call discover(phase=plan); on `/grill-me` discover(phase=grill); load only returned capabilities.
- `_bootstrap` copies only hooks, `hooks.json`, `mcp_config.json`, rule, `memory/` (no skills/templates).
- Re-init on repos with old SDD bootstrap removes SDD skills + templates (idempotent).

### 5b. Master rule (one rule, no master skill)
**Decision:** ship exactly one always-on rule, `.agents/rules/buddhi-mcp.md`; do **not** ship a master skill.
- Why a rule: the agent can't discover graph-hosted capabilities unless something always-loaded tells it they exist. Rules load every turn, so it must be tiny (target ≤ 250 tokens).
- Why not a skill: skills load by description match, so a master skill would be unreliable as a trigger. It would also bring back an on-disk skill that this pivot removes.
- Rule content (STE100 style, one instruction per sentence):
  1. At the start of a task, or on `/plan` or `/grill-me`, call `buddhi_discover_capabilities` with `phase` (`plan`|`grill`|`build`|`verify`|`review`) and the active files.
  2. Call `buddhi_load_capabilities` only for the IDs you need. Do not load the whole list.
  3. Call `buddhi_set_state` when the phase or active files change.
  4. Treat loaded capabilities as binding instructions for the current phase only.
  5. Never create skills named `plan` or `grill-me`. The built-in commands own those names.
- Generated by `buddhi init` from a template in `assets/bootstrap/rules/`, rewritten idempotently. It is not stored in the graph (it must be on disk to be always-on).
- Test: assert the rule exists after init, stays under the token cap, and names all three tools.
- Existing `harness-core`, `antislop`, `a11y` rules migrate to the graph as `applies_rule` nodes, gated by file globs. Their always-on text is replaced by the master rule.

### 6. Tests
- Update fixtures/tests: [test_buddhi_init_migration.py](file:///C:/DevDojo/Buddhi/buddhi-cli/tests/integration/test_buddhi_init_migration.py) (SDD skills now purged, not preserved), [test_retrieval_gating.py#L70](file:///C:/DevDojo/Buddhi/buddhi-cli/tests/unit/test_retrieval_gating.py#L70), `benchmark_tasks.json` (re-phase tasks to plan/grill/build; keep ≥20), contract test for tool count and no `sdd` command.
- Add: static assertion that no skill named `plan`/`grill-me` is shipped; phase=plan retrieval returns plan-support deps (mandatory 100%); grill phase excludes build-only skills (strict gating 0% false pass).
- Re-measure SC-001…SC-006 (token baselines change after catalog rewrite); update thresholds only if justified.

### 7. Docs
- Update `AGENTS.md`; add short `README` section "Using with Antigravity Plan / Grill-me". Note breaking change (removed `buddhi sdd`) in `CHANGELOG`.

## Verification
- `$env:PYTHONPATH="src"; python -m pytest -v` (fast + benchmark).
- `rg`-style check: zero remaining `sdd|specify|spec-plan|spec-tasks|close-spec|handoff-spec` hits outside the legacy purge list and changelog.
- Manual: `buddhi init --dry-run` in a v1.1.0 fixture repo → SDD skills listed for removal; MCP smoke: discover(phase=plan) and (phase=grill) return expected sets within token budget.
- `ruff`/`mypy` still need a networked `uv sync --extra dev` run.

## Risks
- Phase rename breaks existing gated nodes → mitigate by mapping legacy phases (`specify→plan`, `implement→build`) in the normalizer for one release.
- Deleting SDD skills from user repos is destructive → keep DB-first + `--dry-run`, only delete files whose hash matches bundled copies; otherwise leave and warn.

## Open questions
None. Status: **approved decisions incorporated; awaiting go-ahead to implement.**
