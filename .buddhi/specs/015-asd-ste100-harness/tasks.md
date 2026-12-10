# Tasks: ASD-STE100 Harness Integration, Rewrite, and `buddhi update`

**Input**: Design documents from `.buddhi/specs/015-asd-ste100-harness/`
**Prerequisites**: `plan.md` (required), `spec.md` (required)

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story identifier (`US1`, `US2`, `US3`, `US4`)

---

## Phase 1: Setup

- [x] T001 Verify baseline test and lint health (`uv run pytest`, `uv run ruff check .`, `uv run mypy src/ tests/`)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core deterministic `ste-lint` engine and CLI wiring required by all subsequent stories.

- [x] T002 Port `ste-lint.py` into `src/buddhi/scripts/ste_lint.py` as a stdlib-only module with typed dataclasses/functions (`lint_text`, `lint_paths`, `selftest`) supporting `--json`, `--baseline`, `--disable`, `--selftest`, and exit codes `0`/`1`/`2`
- [x] T003 Wire `@scripts_app.command(name="ste-lint")` in `src/buddhi/commands/scripts.py`

**Checkpoint**: `buddhi scripts ste-lint --selftest` runs and exits `0`.

---

## Phase 3: User Story 1 - Port `asd-ste100` Skill, Rule, and `buddhi scripts ste-lint` (Priority: P1) 🎯 MVP

**Goal**: Provide the `asd-ste100` skill, `asd-ste100.md` rule, and `buddhi scripts ste-lint` command, scaffolded by `buddhi init`.

**Independent Test**: Run `uv run pytest tests/test_scripts_ste_lint.py tests/test_cli_init_asd_ste100.py` and `buddhi scripts ste-lint --selftest`.

### Tests for User Story 1

- [x] T004 [P] [US1] Create unit and CLI tests in `tests/test_scripts_ste_lint.py` covering `--selftest`, `--json`, `--baseline`, `--disable`, protected modality, stdin/file args, and exit codes `0`/`1`/`2`
- [x] T005 [P] [US1] Create scaffolding and idempotency tests in `tests/test_cli_init_asd_ste100.py` verifying `buddhi init` creates `.agents/skills/asd-ste100/` and `.agents/rules/asd-ste100.md` without overwriting existing files

### Implementation for User Story 1

- [x] T006 [P] [US1] Add ported skill files in `src/buddhi/templates/agents/skills/asd-ste100/SKILL.md`, `references/writing-rules.md`, and `examples/before-after.md` (with MIT attribution to `danyuchn/asd-ste100-skill`)
- [x] T007 [P] [US1] Add `src/buddhi/templates/agents/rules/asd-ste100.md` (`priority: P1`, `trigger: always_on`) defining Strict vs STE-flavored vs excluded copy scopes
- [x] T008 [US1] Run US1 checkpoint tests (`uv run pytest tests/test_scripts_ste_lint.py tests/test_cli_init_asd_ste100.py`)

**Checkpoint**: User Story 1 is independently functional and verified.

---

## Phase 4: User Story 2 - Rewrite Harness Templates & Dogfood `.agents/` in STE-Flavored Mode (Priority: P2)

**Goal**: Rewrite all feasible bundled rules, agent definitions, and skills in `src/buddhi/templates/agents/` and mirror to `.agents/` in STE-flavored mode.

**Independent Test**: Run `buddhi scripts ste-lint` across `src/buddhi/templates/agents/` and `.agents/` plus `uv run pytest tests/test_cli_init*.py`.

- [x] T009 [P] [US2] Rewrite all 6 existing rules in `src/buddhi/templates/agents/rules/` (`a11y.md`, `antislop.md`, `autoharness.md`, `harness-core.md`, `okf-docs.md`, `rtk.md`) in STE-flavored mode
- [x] T010 [P] [US2] Rewrite all 10 agent definitions in `src/buddhi/templates/agents/agents/` in STE-flavored mode
- [x] T011 [P] [US2] Rewrite SDD and core workflow skills in `src/buddhi/templates/agents/skills/` (`specify`, `spec-plan`, `spec-tasks`, `implement`, `verify`, `close-spec`, `handoff-spec`, `quick-plan`, `ask`, `debug`, `okf-context`, `status`, `system-design`) in STE-flavored mode
- [x] T012 [P] [US2] Rewrite remaining quality, review, docs, and utility skills in `src/buddhi/templates/agents/skills/` in STE-flavored mode while preserving YAML frontmatter, code blocks, CLI syntax, and quoted negative/copywriting examples
- [x] T013 [US2] Sync updated `src/buddhi/templates/agents/` (`skills/`, `rules/`, `agents/`) into `.agents/` while preserving `.agents/memory/` and `AGENTS.md`
- [x] T014 [US2] Run `buddhi scripts ste-lint` on `src/buddhi/templates/agents/` and `.agents/` and resolve violations (or document intentional example baselines)
- [x] T015 [US2] Run `uv run pytest tests/test_cli_init.py tests/test_cli_init_a11y.py tests/test_cli_init_expanded_skills.py tests/test_cli_init_asd_ste100.py`

**Checkpoint**: User Story 2 is independently functional and verified.

---

## Phase 5: User Story 3 - Combine `asd-ste100` with Existing Harness Workflows (Priority: P3)

**Goal**: Wire `asd-ste100` and `buddhi scripts ste-lint` into `/write-skills`, `/write-docs`, `/code-review`, `/review`, and `/verify`.

**Independent Test**: Inspect all 5 updated workflow skills and verify they pass `buddhi scripts ste-lint` and reference `asd-ste100` / `buddhi scripts ste-lint`.

- [x] T016 [P] [US3] Integrate `asd-ste100` and `buddhi scripts ste-lint` into `write-skills/SKILL.md` (`## Edit Pass`) in `src/buddhi/templates/agents/skills/` and `.agents/skills/`
- [x] T017 [P] [US3] Integrate `asd-ste100` and `buddhi scripts ste-lint` into `write-docs/SKILL.md` (`## Edit pass`) in `src/buddhi/templates/agents/skills/` and `.agents/skills/`
- [x] T018 [P] [US3] Integrate `asd-ste100` and `buddhi scripts ste-lint` into `code-review/SKILL.md` (`## 4.` and `## Your task`) in `src/buddhi/templates/agents/skills/` and `.agents/skills/`
- [x] T019 [P] [US3] Integrate `asd-ste100` and `buddhi scripts ste-lint` into `review/SKILL.md` (`## Workflow` step 4) in `src/buddhi/templates/agents/skills/` and `.agents/skills/`
- [x] T020 [P] [US3] Integrate `asd-ste100` (`optional_skills` and `## Steps` step 6) into `verify/SKILL.md` in `src/buddhi/templates/agents/skills/` and `.agents/skills/`
- [x] T021 [US3] Run `buddhi scripts ste-lint` on all 5 updated workflow skills to confirm zero hard violations

**Checkpoint**: User Story 3 is independently functional and verified.

---

## Phase 6: User Story 4 - Safe `buddhi update` Command (Priority: P4)

**Goal**: Provide `buddhi update` to safely overwrite Buddhi-managed skills, rules, and agents with preview + warning + confirmation while preserving `.agents/memory/`, `AGENTS.md`, `mcp_config.json`, and user-authored custom files.

**Independent Test**: Run `uv run pytest tests/test_cli_update.py tests/test_cli_init.py`.

### Tests for User Story 4

- [x] T022 [P] [US4] Create `tests/test_cli_update.py` testing uninitialized directory error, preview list, decline confirmation (zero writes), confirm / `--yes` overwrite of Buddhi-managed files, preservation of `.agents/memory/`, `AGENTS.md`, `mcp_config.json`, custom user files, and symlink-escape rejection

### Implementation for User Story 4

- [x] T023 [US4] Add `ManagedUpdatePlan`, `compute_managed_update_plan`, and `apply_managed_update` (with path-traversal and symlink-escape guards) in `src/buddhi/util/fsutil.py`
- [x] T024 [US4] Create `src/buddhi/commands/update.py` (`buddhi update` with preview, warning, `typer.confirm` / `--yes` / `-y`) and register `app.command(name="update")(update)` in `src/buddhi/cli.py`
- [x] T025 [US4] Run `uv run pytest tests/test_cli_update.py tests/test_cli_init.py` to verify `buddhi update` and `buddhi init` idempotency

**Checkpoint**: User Story 4 is independently functional and verified.

---

## Phase 7: Polish & Cross-Cutting Verification

- [x] T026 [P] Update `src/buddhi/templates/agents/skills/README.md` and `.agents/skills/README.md` with `asd-ste100`
- [x] T027 Run full verification suite (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/ tests/`)
- [x] T028 Run `buddhi generate` to refresh `.buddhi/graphs/`

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational)** → **Phase 3 (US1 MVP)** → **Phase 4 (US2)** → **Phase 5 (US3)** → **Phase 6 (US4)** → **Phase 7 (Polish)**
- Note: **Phase 6 (US4)** depends only on Phase 1–2 (and `src/buddhi/templates/agents/`), so it can also be implemented independently of US2/US3 if desired.
- Within each phase, tasks marked `[P]` touch distinct files and can run in parallel.
