---
description: "Task list for Phase 1 — Reference Audit & Workspace Configuration"
---

# Tasks: Phase 1 — Reference Audit & Workspace Configuration

**Input**: Design documents from `.buddhi/specs/016-phase-1-reference/`

**Prerequisites**: `plan.md` (required), `spec.md` (required for user stories)

**Organization**: Tasks are grouped by user story (`US1`–`US4`) so each slice can be implemented and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`, `US4`)
- Exact file paths are included in every task description

---

## Phase 1: Setup & Ignore Hygiene (Shared Infrastructure)

**Purpose**: Ensure multi-surface build artifacts and 2.0 runtime files stay out of git and `buddhi generate` scans before scaffolding new directories.

- [x] T001 [P] Update root `.gitignore` to append `node_modules/`, `.angular/`, `desktop/src-tauri/target/`, and `desktop/src-tauri/gen/` (preserving existing `dist/` and `temp/` rules)
- [x] T002 [P] Deduplicate `.buddhi/.gitignore` and add `core.db`, `core.db-wal`, `core.db-shm`, `daemon.pid`, and `daemon.json` alongside `graphs/`, `docs/`, and `site/`

**Checkpoint**: Root `.gitignore` and `.buddhi/.gitignore` protect git and code-graph discovery from multi-surface artifacts and 2.0 runtime files.

---

## Phase 2: User Story 1 — Clean-Room Reference Audit of `temp/deepcode` (Priority: P1) 🎯 MVP

**Goal**: Deliver `docs/deepcode-audit.md` as an ASD-STE100-compliant clean-room blueprint for IPC/WebSocket streaming, `/goal` verification states, `exec --json`, and Tauri v2 sidecar lifecycle with zero modifications or coupling to `temp/deepcode`.

**Independent Test**: Verify `docs/deepcode-audit.md` covers all 4 sections, run `uv run --no-sync buddhi scripts ste-lint docs/deepcode-audit.md` (exit `0`), confirm `git status --porcelain temp/deepcode` is empty, and confirm `0` matches for `temp/deepcode` in `src/`, `web-ui/`, `desktop/`, and `pyproject.toml`.

### Implementation for User Story 1

- [x] T003 [US1] Inspect the 10 read-only reference files under `temp/deepcode/` (`app_server/protocol/{methods,notifications,models}.py`, `app_server/websocket.py`, `core/agent_runtime/{goal_runtime,goal_verifier}.py`, `cli/tui/goal_controller.py`, `cli/exec_cli.py`, `desktop/src-tauri/src/sidecar.rs`, `desktop/src-tauri/tauri.conf.json`) without modifying any file
- [x] T004 [US1] Write `docs/deepcode-audit.md` in ASD-STE100 style covering: (a) JSON-RPC 2.0 IPC & WebSocket framing (explicitly omitting `provider/login/*`, `provider/logout`, `mcp/oauth/*`, dictation, and telemetry), (b) `/goal` state machine, `CompletionGate`, retry-cap guards, and CLI/TUI grammar, (c) `exec --json` NDJSON/summary output schema and exit codes, and (d) Tauri v2 sidecar lifecycle, `initialize` handshake, shutdown grace, and CSP contract

### Verification for User Story 1

- [x] T005 [US1] Run `uv run --no-sync buddhi scripts ste-lint docs/deepcode-audit.md` and fix any structural/STE violations until exit code is `0`
- [x] T006 [US1] Verify `git status --porcelain temp/deepcode` is empty (read-only boundary intact)

**Checkpoint**: User Story 1 (MVP) is complete and independently verified.

---

## Phase 3: User Story 2 — Python 2.0 Workspace Layout, Optional Extras & `fsutil.py` Hygiene (Priority: P2)

**Goal**: Scaffold `src/buddhi/{core,daemon,tui}/` and `tests/{core,daemon,e2e}/`, declare optional 2.0 dependency extras in `pyproject.toml`, and update `src/buddhi/util/fsutil.py` to idempotently append 2.0 runtime ignore rules.

**Independent Test**: Run `uv run --no-sync pytest`, `uv run --no-sync ruff check .`, `uv run --no-sync ruff format --check .`, `uv run --no-sync mypy src/ tests/`, and `uv build` (verifying wheel/sdist contain zero `web-ui/`, `desktop/`, or `temp/` entries).

### Implementation for User Story 2

- [x] T007 [P] [US2] Create docstring-only package stubs in `src/buddhi/core/__init__.py`, `src/buddhi/daemon/__init__.py`, and `src/buddhi/tui/__init__.py`
- [x] T008 [P] [US2] Update `pyproject.toml` `[project.optional-dependencies]` to add `core = ["sqlite-vec", "pydantic>=2.0"]`, `daemon = ["fastapi", "uvicorn", "websockets", "httpx", "pydantic>=2.0"]`, `tui = ["textual", "websockets"]`, and `all = ["buddhi-ai[mcp,core,daemon,tui]"]`, keeping `[project.dependencies]` and `[project.scripts]` (`buddhi`, `buddhi-mcp`) unchanged
- [x] T009 [US2] Update `src/buddhi/util/fsutil.py` to define `BUDDHI_RUNTIME_GITIGNORE_RULES`, `BUDDHI_GITIGNORE_RULES`, and `GITIGNORE_CONTENT`; update `ensure_buddhi_dirs()` to write `GITIGNORE_CONTENT` on new workspaces and call `_append_missing_lines(gitignore_path, BUDDHI_RUNTIME_GITIGNORE_RULES)` on existing ones; harden `_append_missing_lines()` so non-empty files use `existing.rstrip("\r\n") + "\n" + "\n".join(added) + "\n"`

### Tests for User Story 2

- [x] T010 [P] [US2] Update `tests/test_fsutil.py` (L21–36) to assert all 7 rules on new `.buddhi/.gitignore`, assert preservation of custom lines plus appended 2.0 runtime rules on existing files, and add `test_ensure_buddhi_dirs_appends_missing_runtime_rules_idempotently` (covering missing trailing newline, partial pre-existing rules, and repeated calls with zero duplicates)
- [x] T011 [P] [US2] Update `tests/test_cli_generate.py` (L22–24) so `test_generate_end_to_end` checks all 7 required `.buddhi/.gitignore` rules instead of exact `"graphs/\nsite/\n"`
- [x] T012 [P] [US2] Add base-import and scaffold smoke tests in `tests/core/test_core_package.py`, `tests/daemon/test_daemon_package.py`, and `tests/e2e/test_phase1_scaffold.py` (no `__init__.py` in those test dirs, matching `tests/rtk/` and `tests/skills/`)

### Verification for User Story 2

- [x] T013 [US2] Run `uv run --no-sync pytest`, `uv run --no-sync ruff check .`, `uv run --no-sync ruff format --check .`, and `uv run --no-sync mypy src/ tests/` via `terminal-runner` (all exit `0`)
- [x] T014 [US2] Run `uv build` and inspect generated wheel and sdist archive members to confirm zero `web-ui/`, `desktop/`, or `temp/` entries

**Checkpoint**: User Stories 1 and 2 are complete and independently verified.

---

## Phase 4: User Story 3 — Angular 22 + `angular.lk` Web UI Shell (Priority: P3)

**Goal**: Initialize a minimal, buildable, accessible Angular 22 shell in `web-ui/` with `angular.lk`, ESLint flat config (`templateAccessibility`), Prettier, Vitest (`ng test --no-watch`), and WCAG 2.2 AA governance artifacts.

**Independent Test**: Run `npm --prefix web-ui run build`, `npm --prefix web-ui run lint`, `npm --prefix web-ui test`, and `uv run --no-sync buddhi scripts verify-a11y web-ui --src src` (all exit `0`).

### Implementation for User Story 3

- [x] T015 [US3] Initialize Angular 22 project in `web-ui/` via `npx @angular/cli@22 new web-ui --directory web-ui --routing --style=css --standalone --skip-git --package-manager=npm --test-runner=vitest` and verify `web-ui/angular.json` emits `dist/web-ui/browser`
- [x] T016 [US3] Initialize Angular Layout Kit (`angular.lk`) in `web-ui/` via `npx @buddhilive/cli init` (Tailwind CSS v4, `web-ui/components.json`, `web-ui/.postcssrc.json`, `@buddhilive/cli` recorded in `web-ui/package.json` `devDependencies`)
- [x] T017 [US3] Install and configure ESLint v9 flat config + Prettier in `web-ui/` (`npx ng add @angular-eslint/schematics --skip-confirmation`, `prettier`, `eslint-config-prettier`, `web-ui/eslint.config.js` with `templateAccessibility`, `web-ui/.prettierrc`, `web-ui/.prettierignore`); set `web-ui/package.json` scripts `"build": "ng build"`, `"lint": "ng lint && prettier --check \"src/**/*.{ts,html,css}\""`, and `"test": "ng test --no-watch"`
- [x] T018 [US3] Update minimal accessible root shell in `web-ui/src/index.html` (`<html lang="en">`, `<title>BuddhiAI CLI 2.0</title>`), `web-ui/src/styles.css` (contrast-verified tokens `#111827`, `#4b5563`, `#1d4ed8` on `#ffffff` and forced-colors-safe `:focus-visible`), and `web-ui/src/app/app.component.{ts,html,css}` (`OnPush`, skip link to `#main-content`, `<header>`, `<nav aria-label="Primary">`, `<main id="main-content">` with single `<h1>`, `<footer>`)
- [x] T019 [US3] Update `web-ui/src/app/app.component.spec.ts` (Vitest) to verify root mount, skip link target `#main-content`, `<nav aria-label="Primary">`, `<main id="main-content">`, and single `<h1>`

### Accessibility Governance & Verification for User Story 3

- [x] T020 [US3] Run contrast check `uv run --no-sync buddhi scripts contrast --bg "#ffffff" --fg "#111827" "#4b5563" "#1d4ed8" --profile standard` and record exact measured ratios (`17.74:1`, `7.56:1`, `6.70:1`)
- [x] T021 [US3] After final `web-ui/src/` edits, author `web-ui/A11Y-DECISIONS.md` and `web-ui/REPORT.md` (Standard version `2.5.0`, `Compliance Status: CONDITIONAL`, §3 naming `guide-navigation`, §4 contrast table matching `web-ui/src/styles.css`)
- [x] T022 [US3] Run `npm --prefix web-ui run build`, `npm --prefix web-ui run lint`, `npm --prefix web-ui test`, and `uv run --no-sync buddhi scripts verify-a11y web-ui --src src` via `terminal-runner` (all exit `0`)

**Checkpoint**: User Story 3 is complete; `web-ui/dist/web-ui/browser/` exists for Phase 5 Desktop wiring.

---

## Phase 5: User Story 4 — Tauri v2 Build-From-Source Desktop Shell (Priority: P4)

**Goal**: Initialize `desktop/` as a Tauri v2 build-from-source wrapper targeting `../../web-ui/dist/web-ui/browser` and compiling cleanly with `cargo check` (no `sidecar.rs` yet; deferred to Phase 4 of migration).

**Independent Test**: Confirm `desktop/src-tauri/tauri.conf.json` points `build.frontendDist` to `../../web-ui/dist/web-ui/browser` and run `cargo check --manifest-path desktop/src-tauri/Cargo.toml` (exit `0`).

### Implementation for User Story 4

- [x] T023 [P] [US4] Create `desktop/package.json` (`"private": true`, `@tauri-apps/cli@^2`, scripts `tauri`, `check`, `dev`, `build`)
- [x] T024 [P] [US4] Create `desktop/src-tauri/Cargo.toml` (`buddhi-desktop`, `edition = "2021"`, `buddhi_desktop_lib`, `tauri = "2"`, `tauri-build = "2"`), `desktop/src-tauri/build.rs`, `desktop/src-tauri/src/lib.rs`, `desktop/src-tauri/src/main.rs`, `desktop/src-tauri/capabilities/default.json` (`core:default` for `main`), and minimal `desktop/src-tauri/icons/` (`icon.ico`, `32x32.png`) if required by `tauri-build`
- [x] T025 [US4] Create `desktop/src-tauri/tauri.conf.json` with `productName: "BuddhiAI"`, `version: "2.0.0-alpha.0"`, `identifier: "com.buddhilive.buddhi"`, `build.frontendDist: "../../web-ui/dist/web-ui/browser"`, `build.devUrl: "http://localhost:4200"`, `build.beforeBuildCommand: "npm --prefix ../web-ui run build"`, single `main` window (`1280x800`), and `bundle.active: false`

### Verification for User Story 4

- [x] T026 [US4] Run `cargo check --manifest-path desktop/src-tauri/Cargo.toml` via `terminal-runner` (after T022 builds `web-ui/dist/web-ui/browser/`) and confirm exit code `0`

**Checkpoint**: All four user stories are implemented and independently verified.

---

## Phase 6: Polish & Cross-Cutting Verification

**Purpose**: Final cross-surface hygiene, zero-coupling verification, and fresh-context A11Y check before closeout.

- [x] T027 [P] Confirm zero references to `temp/deepcode` across `src/`, `web-ui/`, `desktop/`, and `pyproject.toml` (excluding `node_modules/`, `target/`, `dist/`) and verify `git status --porcelain temp/deepcode` is empty
- [x] T028 [P] Re-run `uv run --no-sync buddhi generate` to confirm root `.gitignore` excludes `node_modules/`, `.angular/`, `desktop/src-tauri/target/`, and `desktop/src-tauri/gen/` from `.buddhi/graphs/tree-graph.db`
- [x] T029 Dispatch an unprimed verification check confirming `buddhi scripts verify-a11y web-ui --src src` passes with `fresh-context` independence and record results in `web-ui/REPORT.md` if needed

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup & Ignore Hygiene)**: No dependencies — starts immediately.
- **Phase 2 (`US1` — Reference Audit)**: Independent of code changes; can start immediately after/with Phase 1.
- **Phase 3 (`US2` — Python Workspace & Extras)**: Depends on Phase 1 (`.buddhi/.gitignore` consistency).
- **Phase 4 (`US3` — Angular 22 Shell)**: Depends on Phase 1 (root `.gitignore` for `node_modules/` and `.angular/`). Produces `web-ui/dist/web-ui/browser/`.
- **Phase 5 (`US4` — Tauri v2 Shell)**: File creation (`T023`–`T025`) can run in parallel with Phase 4; `T026` (`cargo check`) depends on `T022` (`web-ui` build).
- **Phase 6 (Polish & Cross-Cutting)**: Depends on Phases 2–5 completion.

### Parallel Opportunities

- `T001` and `T002` (Phase 1) run in parallel.
- `T007`, `T008`, `T010`, `T011`, `T012` (Phase 3) touch distinct files.
- `T023` and `T024` (Phase 5) run in parallel.
- `T027` and `T028` (Phase 6) run in parallel.

---

## Implementation Strategy

1. **MVP First**: Complete Phase 1 + Phase 2 (`US1`: `docs/deepcode-audit.md`) and validate with `buddhi scripts ste-lint`.
2. **Python Substrate**: Complete Phase 3 (`US2`) and validate with `pytest`, `ruff`, `mypy`, and `uv build`.
3. **Web UI Shell**: Complete Phase 4 (`US3`) and validate with `build`, `lint`, `test`, and `verify-a11y`.
4. **Desktop Shell**: Complete Phase 5 (`US4`) and validate with `cargo check`.
5. **Final Gate**: Run Phase 6 cross-cutting checks, then proceed to `/verify` and `/close-spec`.
