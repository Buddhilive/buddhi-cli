# Implementation Plan: ASD-STE100 Harness Integration, Rewrite, and `buddhi update`

**Branch**: `015-asd-ste100-harness` | **Date**: 2026-12-10 | **Spec**: [spec.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/015-asd-ste100-harness/spec.md)

**Input**: Feature specification from `.buddhi/specs/015-asd-ste100-harness/spec.md`

---

## Summary

Port `danyuchn/asd-ste100-skill` into `buddhi-cli` as a bundled skill (`asd-ste100`), rule (`asd-ste100.md`), and deterministic CLI linter (`buddhi scripts ste-lint`); rewrite all feasible `buddhi-cli` harness templates (`src/buddhi/templates/agents/`: rules, agents, skills) and dogfood `.agents/` in **STE-flavored** mode; integrate STE checks into `/write-skills`, `/write-docs`, `/code-review`, `/review`, and `/verify`; and add a safe `buddhi update` command that previews and selectively overwrites Buddhi-managed harness files while preserving `.agents/memory/`, `AGENTS.md`, and user-authored custom files.

---

## Technical Context

**Language/Version**: Python >= 3.10  
**Primary Dependencies**: Existing `buddhi-cli` stack (`typer`, `rich`, stdlib only for `ste_lint.py`) — zero new external dependencies  
**Storage**: Local filesystem (`.agents/`, `src/buddhi/templates/agents/`)  
**Testing**: `uv run pytest` (`typer.testing.CliRunner` + unit tests with `tmp_path`)  
**Target Platform**: Cross-platform (Windows, macOS, Linux)  
**Project Type**: CLI / Agent Harness Generator  
**Performance Goals**: `buddhi scripts ste-lint` completes in < 1s on typical Markdown/skill trees; `buddhi update` previews and updates in < 1s  
**Constraints**:
- No reproduction of ASD-STE100's copyrighted ~900-word dictionary (structural rules + advisory lexical principles only).
- `buddhi init` must remain strictly idempotent (never overwrite existing files).
- `buddhi update` must never overwrite `.agents/memory/`, `AGENTS.md`, or non-Buddhi custom files, and must guard against path traversal and symlink escapes.
- Preserve YAML frontmatter, code blocks, CLI syntax, domain identifiers (`OKF`, `SDD`, `RTK`, `WCAG`, `A11Y`), and quoted negative/copywriting examples.  
**Scale/Scope**: 1 new CLI command (`buddhi update`), 1 new `buddhi scripts ste-lint` subcommand, 1 new skill + 1 new rule, 5 workflow skill integrations, and STE-flavored rewrites across 6 rules, 10 agents, and 49 skills (in both `src/buddhi/templates/agents/` and `.agents/`).

---

## AGENTS.md Compliance Check

*GATE: Passed.*

- [x] Project build & test commands adhered to (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/ tests/`)
- [x] Architectural constraints respected (thin Typer CLI wrappers in `src/buddhi/commands/`, pure logic in `src/buddhi/scripts/` and `src/buddhi/util/`, idempotent `buddhi init`)
- [x] No unapproved external dependencies introduced (stdlib-only `ste_lint.py`)
- [x] UI/DESIGN.md check: N/A (CLI/harness feature; no UI or frontend surfaces touched)

---

## Architectural Lenses & Key Design Decisions

### 1. Fewest-Slices & Seam Quality
- **Linter Seam (`src/buddhi/scripts/ste_lint.py` + `src/buddhi/commands/scripts.py`)**:
  - Keep `ste_lint.py` pure stdlib Python with typed `@dataclass` findings and `lint_paths()` / `lint_text()` / `selftest()` functions, mirroring `contrast.py` and `check_file_size.py`.
  - Expose `@scripts_app.command(name="ste-lint")` in `src/buddhi/commands/scripts.py` supporting `[FILES...]`, `--json`, `--baseline`, `--disable`, and `--selftest`, returning exit codes `0` (pass), `1` (hard violations > baseline), `2` (usage/IO error).
- **Skill & Rule Seam (`src/buddhi/templates/agents/`)**:
  - Add `skills/asd-ste100/SKILL.md`, `skills/asd-ste100/references/writing-rules.md`, and `skills/asd-ste100/examples/before-after.md` (with MIT attribution to `danyuchn/asd-ste100-skill`).
  - Add `rules/asd-ste100.md` (`priority: P1`, `trigger: always_on`) instructing agents to apply Strict mode for procedures/error messages/tool descriptions/inter-agent instructions, STE-flavored mode for technical docs/skills/rules, and to skip creative/marketing copy.
- **Update Seam (`src/buddhi/util/fsutil.py` + `src/buddhi/commands/update.py` + `src/buddhi/cli.py`)**:
  - Add `compute_managed_update_plan(template_dir, dest_dir)` and `apply_managed_update(plan)` in `fsutil.py` rather than duplicating `sync_template_tree`.
  - **Managed manifest scope**: Include `skills/`, `rules/`, `agents/`, `hooks/`, `templates/`, and `hooks.json` from `buddhi.templates.agents` (skipping `__pycache__`, `.pyc`/`.pyo`, `__init__.py`, `memory/`, and `mcp_config.json` which holds project-specific `--root` args; never touching root `AGENTS.md`).
  - **Dry-run / preview + confirmation**: `buddhi update` displays two lists (`Will overwrite` vs `Will create`), prints a clear warning, and prompts via `typer.confirm(..., default=False)` unless `--yes` / `-y` is passed. Declining exits `0` with zero writes.

### 2. Risk-First Mitigations
- **Path Traversal & Symlink Safety (`buddhi update`)**:
  - Reject any relative path with `is_absolute()` or `".."` in `parts`.
  - Ignore symlinks in `src_dir`.
  - Before creating directories or copying to `dest_path`, walk every intermediate path component from `dest_dir` to `dest_path` and refuse if any existing component `is_symlink()`, and verify `dest_path.resolve().is_relative_to(dest_dir.resolve())`.
- **Quoted Anti-Patterns & Code Blocks in Rewritten Skills**:
  - `ste-lint` ignores fenced code blocks and inline backticks, but skills like `antislop` and `asd-ste100` quote forbidden prose words inline.
  - Rewrite all prose instructions in **STE-flavored** mode; wrap quoted negative examples in inline backticks where appropriate, and document any intentional `--baseline` for example-heavy skills.
- **Template vs `.agents/` Drift**:
  - Update `src/buddhi/templates/agents/` first, then sync `.agents/` from it (preserving `.agents/memory/` and `AGENTS.md`) and verify with a parity test or `buddhi scripts ste-lint`.

### 3. Workflow Integration Targets
- `write-skills/SKILL.md` (`## Edit Pass`): Consult `asd-ste100` and run `buddhi scripts ste-lint` on edited `SKILL.md` / `references/`.
- `write-docs/SKILL.md` (`## Edit pass`): Apply `asd-ste100` (STE-flavored) and run `buddhi scripts ste-lint` on technical docs.
- `code-review/SKILL.md` (`## 4.` and `## Your task`): Flag ambiguous prose/comments/tool descriptions and run `buddhi scripts ste-lint` on changed docs/skills/prompts.
- `review/SKILL.md` (`## Workflow` step 4): Validate touched docs with `buddhi scripts ste-lint`.
- `verify/SKILL.md` (`optional_skills` + `## Steps` step 6): Run `buddhi scripts ste-lint` via `terminal-runner` when skills, rules, agents, or technical docs changed.

---

## Project Structure

### Documentation (this feature)

```text
.buddhi/specs/015-asd-ste100-harness/
├── spec.md              # Feature specification (/specify)
├── plan.md              # This file (/spec-plan)
└── tasks.md             # Task breakdown (/spec-tasks - next)
```

### Source Code & Tests (repository root)

```text
src/buddhi/
├── cli.py                                      # Register `update` command
├── commands/
│   ├── scripts.py                              # Add `@scripts_app.command("ste-lint")`
│   └── update.py                               # New `buddhi update` command
├── scripts/
│   └── ste_lint.py                             # Ported stdlib-only STE-100 structural linter
├── util/
│   └── fsutil.py                               # `compute_managed_update_plan` & `apply_managed_update`
└── templates/agents/
    ├── rules/
    │   ├── asd-ste100.md                       # New STE-100 rule
    │   └── *.md                                # 6 existing rules rewritten (STE-flavored)
    ├── agents/
    │   └── *.md                                # 10 agents rewritten (STE-flavored)
    └── skills/
        ├── asd-ste100/
        │   ├── SKILL.md
        │   ├── references/writing-rules.md
        │   └── examples/before-after.md
        └── <49 existing skills>/               # Rewritten (STE-flavored) + 5 workflow integrations

.agents/                                        # Dogfooded mirror of updated templates (preserving memory/ & AGENTS.md)

tests/
├── test_scripts_ste_lint.py                    # Unit + CLI tests for `buddhi scripts ste-lint`
├── test_cli_init_asd_ste100.py                 # `buddhi init` scaffolding & idempotency tests
└── test_cli_update.py                          # `buddhi update` preview, confirm, decline, & preservation tests
```

---

## Complexity Tracking

No `AGENTS.md` compliance violations or extra architectural complexity introduced.
