# Feature Specification: ASD-STE100 Harness Integration, Rewrite, and `buddhi update`

**Feature Branch**: `015-asd-ste100-harness`

**Created**: 2026-12-10

**Status**: Draft

**Input**: User description: "Analyze the ASD-STE100 skill created for Claude Code in https://github.com/danyuchn/asd-ste100-skill, analyze the feasibility of writing all skills, rules, and instructions in the buddhi-cli Antigravity harness using ASD-STE100, update what is feasible, port the Claude Code skill and linter into buddhi-cli and buddhi init combined with existing workflows, and add a `buddhi update` command."

---

## Feasibility Analysis: ASD-STE100 in `buddhi-cli`

### What ASD-STE100 and `danyuchn/asd-ste100-skill` Provide
- **Standard**: ASD-STE100 Issue 9 (Jan 2025) defines 53 writing rules across 9 sections and a ~900-word approved dictionary (one meaning, one part of speech per word).
- **Copyright & Scope Split**: Because ASD-STE100 prohibits redistributing the ~900-word dictionary without authorization, `danyuchn/asd-ste100-skill` separates:
  1. **Structural rules** (self-contained, verifiable): active voice, no phrasal verbs, one instruction per sentence, sentence length caps (≤20 words for procedures, ≤25 words for descriptions), no semicolons, ≤3-word noun clusters, no ellipsis, preserve modality/hedges (`may`, `could`, `might`), ≤6 sentences per paragraph, and vertical lists for sequences.
  2. **Lexical rules** (advisory without the official dictionary): one word per meaning, one part of speech per word, verb over nominalized noun, and project-specific technical terms.
- **Two Modes**: **Strict** (procedures, error messages, tool descriptions, inter-agent instructions) and **STE-flavored** (READMEs, PR descriptions, explanatory prose—enforces structural rules while treating lexical rules as advisory).
- **Deterministic Linter (`ste-lint.py`)**: Stdlib-only Python linter checking semicolons, soft phrasal verbs, marketing adjectives, nominalizations, passive voice (advisory), present-perfect/compound tenses (advisory), sentence length (≤25 words), synonym rotation, and Markdown list dangling conjunctions, while deliberately preserving hedges/modality. Supports `--json`, `--baseline N`, `--disable`, and `--selftest`.

### Feasibility Assessment for `buddhi-cli` Harness
The `buddhi-cli` Antigravity harness (`src/buddhi/templates/agents/`) contains **6 rules**, **10 agent definitions**, and **49 skills**.

| Harness Area | Feasibility | Approach & Constraints |
|---|---|---|
| **Rules** (`.agents/rules/*.md`) | **High** | Rewrite in **STE-flavored** mode. Rules are machine-parsed directives; active voice, short sentences, and consistent verbs directly reduce agent misparsing. |
| **Agent Definitions** (`.agents/agents/*.md`) | **High** | Rewrite in **STE-flavored** mode. Preserve role names, tool names, and technical terms (`OKF`, `SDD`, `RTK`, `WCAG`). |
| **Operational & SDD Skills** (e.g., `specify`, `spec-plan`, `implement`, `verify`, `debug`, `okf-context`, `rtk`) | **High** | Rewrite instructions and steps in **STE-flavored** mode. Preserve YAML frontmatter, CLI commands, file paths, and code blocks. |
| **Pattern/Anti-Pattern & Copy Skills** (`antislop`, `antislop-copywriting`, `marketing-pages`, `write-docs`) | **Partial** | Rewrite the **agent instructions** in **STE-flavored** mode, but **preserve** quoted anti-patterns (e.g., forbidden buzzwords) and persuasive/editorial copy examples, where flat literal STE prose would defeat the skill's purpose. |
| **Certified ASD-STE100 Lexical Compliance** | **Not Feasible** | Without ASD's proprietary ~900-word dictionary, strict lexical verification is impossible; lexical rules are applied as consistency/plain-word guidance only. |

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Port `asd-ste100` Skill, Rule, and `buddhi scripts ste-lint` (Priority: P1)

A developer initializes a project with `buddhi init` and receives the ported `asd-ste100` skill, its supporting references/examples, the `asd-ste100` rule, and the deterministic `buddhi scripts ste-lint` CLI command so agents and CI can disambiguate and lint agent-facing English text.

**Why this priority**: Provides the foundational skill, rule, and deterministic linter that all subsequent harness rewrites and workflow integrations depend on.

**Independent Test**: Run `buddhi init` on a clean directory and run `buddhi scripts ste-lint --selftest` plus `buddhi scripts ste-lint --json` on sample compliant and non-compliant Markdown files.

**Acceptance Scenarios**:

1. **Given** a clean project directory, **When** the user runs `buddhi init`, **Then** `.agents/skills/asd-ste100/SKILL.md`, `references/writing-rules.md`, `examples/before-after.md`, and `.agents/rules/asd-ste100.md` are scaffolded without overwriting existing custom files.
2. **Given** text containing a semicolon, a soft phrasal verb (`spin up`), or a marketing adjective (`seamless`), **When** `buddhi scripts ste-lint` runs on it, **Then** it exits with code `1` and reports the exact rule violations (and valid JSON when `--json` is passed).
3. **Given** text containing protected modality (`The request may have failed.`), **When** `buddhi scripts ste-lint --selftest` or file linting runs, **Then** modality is not flagged as a violation.
4. **Given** `--baseline N` or `--disable rule1,rule2`, **When** `buddhi scripts ste-lint` runs on legacy files with `<= N` hard violations, **Then** it exits with code `0`.

---

### User Story 2 - Rewrite Harness Templates & Dogfood `.agents/` in STE-Flavored Mode (Priority: P2)

A `buddhi-cli` maintainer or user runs agents with `buddhi-cli`'s bundled rules, agent prompts, and skills written in clear, unambiguous **STE-flavored** English, and `buddhi-cli` itself dogfoods the updated harness in `.agents/`.

**Why this priority**: Applies ASD-STE100 directly to all harness instructions so agents misparse fewer rules, steps, and constraints, while keeping `src/buddhi/templates/agents/` and `.agents/` in sync.

**Independent Test**: Run `buddhi scripts ste-lint` across `src/buddhi/templates/agents/` and `.agents/` and verify all rewritten files pass structural checks (with explicit, documented `--baseline` or exclusions only where quoted negative examples exist).

**Acceptance Scenarios**:

1. **Given** all 6 bundled rules, 10 agent definitions, and 49 skills in `src/buddhi/templates/agents/`, **When** rewritten in STE-flavored mode, **Then** YAML frontmatter, CLI commands, file paths, code blocks, and quoted copywriting/anti-slop examples remain intact and valid.
2. **Given** the updated templates in `src/buddhi/templates/agents/`, **When** compared with `buddhi-cli`'s own `.agents/` directory, **Then** both contain the STE-flavored rules, agents, and skills.
3. **Given** the existing test suite (`uv run pytest`), **When** run after the template rewrite, **Then** all harness scaffolding and skill registry tests pass.

---

### User Story 3 - Combine `asd-ste100` with Existing Harness Workflows (Priority: P3)

An agent executing `/write-skills`, `/write-docs`, `/code-review`, `/review`, or `/verify` automatically applies `asd-ste100` clarity checks and `buddhi scripts ste-lint` to agent-facing instructions, error messages, and technical documentation, while skipping creative or marketing copy.

**Why this priority**: Embeds STE discipline into the daily authoring and review lifecycle so newly written skills, docs, and prompts stay unambiguous over time.

**Independent Test**: Inspect `/write-skills`, `/write-docs`, `/code-review`, `/review`, and `/verify` skill definitions and execute a skill/doc authoring or review flow to confirm `asd-ste100` and `buddhi scripts ste-lint` are invoked appropriately.

**Acceptance Scenarios**:

1. **Given** an agent running `/write-skills` or `/write-docs`, **When** drafting or revising a skill or technical doc, **Then** it consults `asd-ste100` (STE-flavored for docs, Strict for procedural steps) and validates with `buddhi scripts ste-lint`.
2. **Given** an agent running `/code-review`, `/review`, or `/verify` on changes that include agent prompts, tool descriptions, error strings, or `.agents/` files, **When** checking quality, **Then** it runs `buddhi scripts ste-lint` via `terminal-runner` and flags structural ambiguity.
3. **Given** creative or marketing copy (e.g., landing pages under `/marketing-pages` or copywriting examples), **When** `asd-ste100` rules are evaluated, **Then** the skill explicitly excludes persuasive/creative prose from STE flattening.

---

### User Story 4 - Safe `buddhi update` Command for Existing Projects (Priority: P4)

A user with an existing `buddhi-cli` initialized repository wants to upgrade their Buddhi-managed skills, rules, and agents (such as receiving the new STE-rewritten templates) without losing their project memory or custom `AGENTS.md`.

**Why this priority**: Because `buddhi init` is strictly idempotent and never overwrites existing files, users need an explicit, safe upgrade path (`buddhi update`) that warns before overwriting managed harness files and protects user data.

**Independent Test**: Run `buddhi update` in a fixture repo containing outdated Buddhi-managed files, custom user skills/rules, `.agents/memory/`, and `AGENTS.md`, and verify the preview, confirmation prompt, selective overwrite, and preservation guarantees.

**Acceptance Scenarios**:

1. **Given** an initialized repo with existing `.agents/` files, **When** the user runs `buddhi update`, **Then** the command lists the exact Buddhi-managed skills, rules, and agents that will be overwritten, displays a warning, and prompts for user confirmation before modifying any file.
2. **Given** the user declines confirmation, **When** `buddhi update` exits, **Then** zero files are modified on disk.
3. **Given** the user confirms (or passes `--yes` / `-y`), **When** `buddhi update` runs, **Then** it overwrites only Buddhi-managed skills, rules, agents, and hooks/templates shipped by `buddhi-cli`, while **never** modifying `.agents/memory/`, `AGENTS.md`, or user-created custom skills/rules/agents not present in `buddhi-cli`'s template bundle.
4. **Given** `buddhi init` is run on an existing repo, **When** files already exist under `.agents/`, **Then** `buddhi init` remains strictly idempotent and overwrites nothing.

---

### Edge Cases

- What happens when `buddhi update` is run in a directory that has never been initialized with `buddhi init`? It should error clearly and instruct the user to run `buddhi init` first.
- What happens when a Buddhi-managed skill file contains quoted negative examples (e.g., `antislop` quoting `"seamless"` or `asd-ste100` quoting `"spin up"`)? `ste-lint` must not treat examples inside code fences or inline code as prose violations, and skills with intentional prose examples may document a `--baseline` or targeted rule exclusion.
- How does `buddhi scripts ste-lint` handle empty input, missing files, or invalid `--baseline` / `--disable` flags? It exits with code `2` on usage/read errors and prints a clear diagnostic message.
- What happens if `.agents/memory/MEMORY.md` or `AGENTS.md` has been heavily customized by the user? `buddhi update` must never touch `AGENTS.md` or anything under `.agents/memory/`.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST bundle the ported `asd-ste100` skill (`SKILL.md`, `references/writing-rules.md`, `examples/before-after.md`) under `src/buddhi/templates/agents/skills/asd-ste100/` and scaffold it during `buddhi init`.
- **FR-002**: System MUST provide a `buddhi scripts ste-lint` CLI subcommand implementing the deterministic structural STE linter (`--json`, `--baseline N`, `--disable`, `--selftest`, stdin and file arguments, exit `0` on pass, `1` on hard violations exceeding baseline, `2` on usage errors).
- **FR-003**: System MUST bundle `.agents/rules/asd-ste100.md` defining when agents apply `asd-ste100` (Strict for procedures/error messages/tool descriptions/inter-agent instructions; STE-flavored for technical docs/skills/rules; excluded for creative/marketing copy).
- **FR-004**: System MUST rewrite all feasible rules, agent definitions, and skills in `src/buddhi/templates/agents/` and `.agents/` using **STE-flavored** mode while preserving YAML frontmatter, code blocks, CLI syntax, domain identifiers, and quoted negative/copywriting examples.
- **FR-005**: System MUST integrate `asd-ste100` and `buddhi scripts ste-lint` into `/write-skills`, `/write-docs`, `/code-review`, `/review`, and `/verify` workflows.
- **FR-006**: `buddhi init` MUST remain strictly idempotent and never overwrite existing files under `.agents/`.
- **FR-007**: System MUST provide a `buddhi update` command that inspects the target workspace, lists all Buddhi-managed skills, rules, and agents to be replaced, prints a warning, and requires explicit user confirmation (with an optional `--yes` / `-y` flag for non-interactive use).
- **FR-008**: `buddhi update` MUST preserve `.agents/memory/`, `AGENTS.md`, and any user-authored skills, rules, or agents that are not part of `buddhi-cli`'s bundled templates.
- **FR-009**: System MUST preserve attribution and MIT license compliance for content adapted from `danyuchn/asd-ste100-skill`, and MUST NOT bundle ASD's copyrighted ~900-word dictionary.

### Key Entities

- **STE Lint Finding**: A structured violation record (`file`, `line`, `rule`, `severity` [`advisory-free` | `advisory`], `message`, `excerpt`) emitted by `buddhi scripts ste-lint`.
- **Managed Harness Manifest**: The set of template relative paths under `src/buddhi/templates/agents/` (excluding `memory/` and `AGENTS.md`) eligible for `buddhi update` replacement.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `buddhi scripts ste-lint --selftest` passes with exit code `0`.
- **SC-002**: 100% of bundled rules (including `asd-ste100.md`), 100% of bundled agent definitions (10/10), and all feasible bundled skills in `src/buddhi/templates/agents/` and `.agents/` are rewritten in STE-flavored mode and pass `buddhi scripts ste-lint` (or documented baseline for files with intentional prose examples).
- **SC-003**: `buddhi init` scaffolds `.agents/skills/asd-ste100/` and `.agents/rules/asd-ste100.md` on a clean repo and leaves existing files untouched on rerun.
- **SC-004**: `buddhi update` accurately previews replaced files, aborts cleanly when declined, overwrites only Buddhi-managed harness files when confirmed, and preserves `.agents/memory/`, `AGENTS.md`, and custom user files in automated tests.
- **SC-005**: `uv run pytest`, `uv run ruff check .`, and `uv run mypy src/ tests/` pass with zero regressions.

---

## Assumptions

- ASD-STE100 Issue 9's ~900-word dictionary remains excluded due to ASD copyright terms; lexical rules operate as consistency and plain-word guidance.
- `buddhi update` operates on `.agents/` relative to the target path (defaulting to `.`), matching `buddhi init`.
- Existing `buddhi scripts` subcommand conventions (Typer CLI, `--json` output, `terminal-runner` invocation) apply to `buddhi scripts ste-lint`.
