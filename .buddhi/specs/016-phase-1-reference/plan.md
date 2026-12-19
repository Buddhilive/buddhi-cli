# Implementation Plan: Phase 1 — Reference Audit & Workspace Configuration

**Branch**: `016-phase-1-reference` (current git branch `v2`) | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `.buddhi/specs/016-phase-1-reference/spec.md`

## Summary

Implement Phase 1 of the BuddhiAI CLI 2.0 migration by delivering four clean, independently verifiable slices with zero runtime, build, or import coupling to `temp/deepcode`:

1. **Clean-Room Reference Audit (`docs/deepcode-audit.md`)**: Extract IPC/WebSocket framing, `/goal` verification state machine, `exec --json` output contracts, and Tauri v2 sidecar lifecycle from the 10 verified read-only reference files in `temp/deepcode`, formatted to pass ASD-STE100 (`buddhi scripts ste-lint`).
2. **Python 2.0 Workspace, Optional Extras & Ignore Hygiene**: Scaffold `src/buddhi/{core,daemon,tui}/` and `tests/{core,daemon,e2e}/`, add optional extras (`core`, `daemon`, `tui`, `all`) to `pyproject.toml`, and update `src/buddhi/util/fsutil.py` (plus `.buddhi/.gitignore` and root `.gitignore`) to idempotently ignore 2.0 runtime and multi-surface build artifacts.
3. **Angular 22 + `angular.lk` Web UI Shell (`web-ui/`)**: Initialize a minimal, accessible Angular 22 application with Angular Layout Kit (`@buddhilive/cli`), ESLint flat config (`templateAccessibility`), Prettier, Vitest (`ng test --no-watch`), and WCAG 2.2 AA governance (`REPORT.md`, `A11Y-DECISIONS.md`) passing `buddhi scripts verify-a11y`.
4. **Tauri v2 Build-From-Source Desktop Shell (`desktop/`)**: Initialize `desktop/` (`package.json`, `src-tauri/`) with `frontendDist` targeting `../../web-ui/dist/web-ui/browser`, passing `cargo check` from source.

## Technical Context

**Language/Version**: Python `>= 3.10` (verified `3.10.11`), TypeScript `6.0.x` / Node `v26.14.0` / npm `11.21.3`, Rust `1.97.1` / Cargo `1.97.1`

**Primary Dependencies**:
- **Python (v1 base unchanged)**: `typer`, `tree-sitter` (10 grammars), `igraph`, `rich`, `pelican`, `pathspec`, `pyyaml`, `markdown`
- **Python 2.0 optional extras (`pyproject.toml`)**:
  - `core`: `sqlite-vec`, `pydantic>=2.0`
  - `daemon`: `fastapi`, `uvicorn`, `websockets`, `httpx`, `pydantic>=2.0`
  - `tui`: `textual`, `websockets`
  - `all`: `buddhi-ai[mcp,core,daemon,tui]`
- **Web UI (`web-ui/`)**: Angular 22 (`@angular/cli@22`, `@angular/build`), Angular Layout Kit (`@buddhilive/cli`, Tailwind CSS v4), `@angular-eslint/schematics`, `prettier`, `eslint-config-prettier`, Vitest (`@angular/build:unit-test`)
- **Desktop (`desktop/`)**: Tauri v2 (`tauri = "2"`, `tauri-build = "2"`, `@tauri-apps/cli@^2`)

**Storage**: N/A in Phase 1 (runtime ignore rules prepared for Phase 2 `.buddhi/core.db`, `core.db-wal`, `core.db-shm`, `daemon.pid`, `daemon.json`)

**Testing**: `pytest` + `ruff` + `mypy` (Python), Vitest via `ng test --no-watch` + ESLint + Prettier + `buddhi scripts verify-a11y` (Web UI), `cargo check` (Desktop), `buddhi scripts ste-lint` (Audit docs)

**Target Platform**: Cross-platform local developer workstation (verified on Windows 11 with `uv 0.9.28`, Node `26.14.0`, Rust `1.97.1`)

**Project Type**: Multi-surface monorepo (Python CLI/core package + Angular 22 SPA + Tauri v2 desktop wrapper)

**Performance Goals**: Zero regression to v1 CLI startup or `buddhi generate` scan time (excluding `node_modules/`, `.angular/`, `dist/`, `desktop/src-tauri/target/`, `desktop/src-tauri/gen/` via root `.gitignore`)

**Constraints**:
- Zero runtime, build, or import dependencies on `temp/deepcode`; zero modifications inside `temp/deepcode`
- Offline/sandboxed Python tests (`uv run --no-sync pytest`) must pass without optional extras installed
- `uv build` wheel/sdist must not bundle `web-ui/`, `desktop/`, or `temp/`
- WCAG 2.2 AA (`Standard`) compliance for `web-ui/`

**Scale/Scope**: Phase 1 scaffolding and reference audit only — zero Phase 2–4 runtime business logic (`CoreDatabase`, `GoalRunner`, JSON-RPC server, `buddhi-mcp` v2 tools, TUI panes, Angular feature views, or Rust `sidecar.rs`)

## AGENTS.md & DESIGN.md Compliance Check

*GATE: Verified against `AGENTS.md`, `.agents/rules/`, and `.agents/memory/MEMORY.md` (6 active memory concepts, 0 stale flags).*

- [x] **Project build & test commands adhered to**: `uv run --no-sync pytest`, `uv run --no-sync ruff check .`, `uv run --no-sync ruff format --check .`, `uv run --no-sync mypy src/ tests/`, `uv build`, `buddhi scripts ste-lint`, `buddhi scripts verify-a11y`
- [x] **Architectural constraints respected**: Python core preserved under `src/buddhi/`, `uv_build` isolation verified, `temp/deepcode` strictly read-only, all verification commands routed through `terminal-runner`
- [x] **No unapproved external dependencies introduced**: All dependencies match user-confirmed Phase 1 decisions (`sqlite-vec`, `pydantic>=2.0`, `fastapi`, `uvicorn`, `websockets`, `httpx`, `textual` as optional extras; Angular 22 + `angular.lk` + ESLint/Prettier/Vitest; Tauri v2)
- [x] **DESIGN.md & A11Y.md alignment**: `DESIGN.md` does not yet exist in the repository; Phase 1 ships a minimal accessible Angular shell with contrast-verified base tokens (`#111827`, `#4b5563`, `#1d4ed8` on `#ffffff`) and versioned `web-ui/REPORT.md` + `web-ui/A11Y-DECISIONS.md`. Run `/design-md` ahead of Phase 4 feature UI styling to codify the full design token system.

## Architectural Trade-Off Evaluation

- **Fewest-slices**: Each of the four user stories (`P1` audit, `P2` Python workspace/extras/ignore hygiene, `P3` Angular 22 shell, `P4` Tauri v2 shell) is a minimal, independently testable slice with no premature Phase 2–4 abstractions.
- **Risk-first**: Four concrete failure modes are de-risked directly in Phase 1:
  1. *Tauri `frontendDist` path resolution*: `tauri.conf.json` lives in `desktop/src-tauri/`, so `build.frontendDist` resolves relative to `desktop/src-tauri/` and must be **`../../web-ui/dist/web-ui/browser`** (not `../web-ui/dist/...`). `npm --prefix web-ui run build` must run before `cargo check` so `tauri-build` finds the dist directory, and minimal Windows icons + `capabilities/default.json` prevent `tauri-build` compilation errors.
  2. *`verify-a11y` artifact & freshness rules*: `src/buddhi/scripts/verify_a11y/artifacts.py` fails with `ERROR [artifacts]` if `web-ui/REPORT.md` is missing or older than `web-ui/src/`. Author `REPORT.md` and `A11Y-DECISIONS.md` after final `web-ui/src/` edits and include `guide-navigation` plus measured contrast pairs.
  3. *Hidden `.buddhi/.gitignore` test regressions*: Both `tests/test_fsutil.py` (L21–36) and `tests/test_cli_generate.py` (L22–24) currently assert exact equality `"graphs/\nsite/\n"`. Both must be updated alongside `fsutil.py`.
  4. *Code graph walker `.gitignore` scope*: `src/buddhi/discovery/walker.py` loads only root `.gitignore` (not nested `.gitignore`). Adding `node_modules/`, `.angular/`, `desktop/src-tauri/target/`, and `desktop/src-tauri/gen/` to root `.gitignore` protects both git and `buddhi generate`.
- **Seam-quality**:
  - `temp/deepcode` is isolated behind a clean-room prose specification (`docs/deepcode-audit.md`) with zero code imports or path references.
  - `src/buddhi/{core,daemon,tui}/` ship empty package `__init__.py` files so base imports never require optional extras.
  - `uv_build` (`module-name = "buddhi"`) packages only `src/buddhi/` into wheels and excludes `web-ui/`, `desktop/`, and `temp/`.

## Component Design Details

### 1. Clean-Room Reference Audit (`docs/deepcode-audit.md`)
Inspect the 10 verified files under `temp/deepcode/` read-only and author `docs/deepcode-audit.md` in ASD-STE100 style (active voice, short sentences, no semicolons, passing `buddhi scripts ste-lint docs/deepcode-audit.md`):
1. **JSON-RPC 2.0 IPC & Event Stream**: `Request`/`Response`/`Notification` envelopes; retained local namespaces (`initialize`, `shutdown`, workspace, `thread/*`, `turn/*`, `thread/goal/*`, `approval/respond`, `event/replay`, files/git/terminal/tests, skills/hooks/mcp/diagnostics); explicit exclusion of cloud auth/billing (`provider/login/*`, `provider/logout`, `mcp/oauth/*`), dictation, and telemetry; WebSocket text-only framing (`1003` on binary), `30s`/`2s` heartbeat, `32`-client cap, bounded `FrameQueue` (`1024` frames / `8 MiB` outbox, `32` frames / `4 MiB` incoming, `1013` backpressure disconnect + `event/replay` recovery), normal (`8`) vs slow (`4`) executors, `SERVICE_DRAINING` (`-32000`) allowlist, close codes (`1000`/`1001`/`1008`/`1013`), and streaming notifications (`thread.updated`, `item.delta`, `server.warning`, `terminal.output`, `terminal.exit`, `skills.changed`, `mcp.changed`, `settings.changed`).
2. **`/goal` Loop & Verification States**: State machine (`pending -> running -> verify -> passed | retry | escalated`, plus `paused`/`reopen`/`cleared`); turn-scoped `GoalRuntimeContext` with `settle()`, held claims (`MAX_HELD_CLAIMS=3`), `MIN_TURNS_BEFORE_BLOCKED=3`; cheapest-first `CompletionGate` (`RuleBasedVerifier` -> command checks -> reviewer) returning `GoalVerdict`; fail-closed exceptions and `VerificationUnavailable -> blocked`; retry-cap guards (`verdict.impossible`, `max_rejections=3` stalled `progress_marker`, `MAX_TOTAL_REJECTIONS=10`, `expected_objective` staleness check); `/goal` and `/goal checks` CLI/TUI grammar.
3. **Headless Worker (`exec --json`)**: `--json` NDJSON stdout / stderr separation, `--json-result` terminal summary object (`{type: "result", status, stopReason, finalText, sessionId, turnId, model, effort, workspace, exitCode}`), `--detach` payload, exit codes (`0`/`1`/`130`), and non-TTY auto-deny approval behavior.
4. **Tauri v2 Sidecar Lifecycle**: Phases (`stopped -> starting -> ready -> stopping -> stopped | crashed`) with `AtomicU64` generation guard; piped stdio (`MAX_MESSAGE_BYTES = 1 MiB`), reader threads, `BridgeError`; `initialize` readiness handshake (`STARTUP_TIMEOUT=45s`, `REQUEST_TIMEOUT=30s`, `RESPONSE_MARGIN=5s`); graceful `shutdown` RPC (`3s` timeout, `35s` exit grace, `force_kill()` fallback, `SIDECAR_STOPPED`); build-from-source `tauri.conf.json` + strict CSP contract.

### 2. Python 2.0 Workspace, Extras & `fsutil.py` Ignore Policy
- **Packages**: Add docstring-only `__init__.py` in `src/buddhi/core/`, `src/buddhi/daemon/`, `src/buddhi/tui/`.
- **Test Directories**: Create `tests/core/`, `tests/daemon/`, `tests/e2e/` (omitting `__init__.py` to match existing `tests/rtk/` and `tests/skills/` convention and avoid `pytest`/`mypy` duplicate-module issues) with lightweight import/scaffold smoke tests (`test_core_package.py`, `test_daemon_package.py`, `test_phase1_scaffold.py`).
- **`pyproject.toml`**: Keep `[project.dependencies]` and `[project.scripts]` (`buddhi`, `buddhi-mcp`) unchanged; expand `[project.optional-dependencies]` with `core`, `daemon`, `tui`, and `all`.
- **`src/buddhi/util/fsutil.py`**:
  - Define `BUDDHI_RUNTIME_GITIGNORE_RULES = ("core.db", "core.db-wal", "core.db-shm", "daemon.pid", "daemon.json")`, `BUDDHI_GITIGNORE_RULES = ("graphs/", "site/", *BUDDHI_RUNTIME_GITIGNORE_RULES)`, and `GITIGNORE_CONTENT = "\n".join(BUDDHI_GITIGNORE_RULES) + "\n"`.
  - In `ensure_buddhi_dirs(root: Path)`: write `GITIGNORE_CONTENT` if `.buddhi/.gitignore` does not exist; otherwise call `_append_missing_lines(gitignore_path, BUDDHI_RUNTIME_GITIGNORE_RULES)` so existing user lines (and intentionally removed `graphs/`/`site/` entries) are respected while missing 2.0 runtime entries are appended idempotently.
  - Harden `_append_missing_lines()` so non-empty existing content uses `existing.rstrip("\r\n") + "\n" + "\n".join(added) + "\n"` (preserving leading comments/blank lines while handling missing trailing newlines).
- **Tests**: Update `tests/test_fsutil.py` (L21–36) + add idempotency and missing-trailing-newline tests; update `tests/test_cli_generate.py` (L22–24) to check all 7 `.buddhi/.gitignore` rules.
- **Repo `.gitignore` & `.buddhi/.gitignore`**:
  - Append `node_modules/`, `.angular/`, `desktop/src-tauri/target/`, `desktop/src-tauri/gen/` to root `.gitignore` (`dist/` and `temp/` already present).
  - Deduplicate `.buddhi/.gitignore` and include `graphs/`, `docs/`, `site/`, `core.db`, `core.db-wal`, `core.db-shm`, `daemon.pid`, `daemon.json`.

### 3. Web UI Shell (`web-ui/` — Angular 22 + `angular.lk`)
- Initialize with `npx @angular/cli@22 new web-ui --directory web-ui --routing --style=css --standalone --skip-git --package-manager=npm --test-runner=vitest`.
- Configure `angular.json` `@angular/build:application` with `"outputPath": "dist/web-ui"` (producing `web-ui/dist/web-ui/browser`) and `@angular/build:unit-test` (Vitest).
- Initialize `angular.lk` via `npx @buddhilive/cli init` (Tailwind CSS v4 + `components.json` + `@buddhilive/cli` in `devDependencies`).
- Add `@angular-eslint/schematics`, `prettier`, and `eslint-config-prettier` with ESLint v9 flat config (`eslint.config.js`) including `templateAccessibility` for `**/*.html`.
- `web-ui/package.json` scripts:
  - `"build": "ng build"`
  - `"lint": "ng lint && prettier --check \"src/**/*.{ts,html,css}\""`
  - `"test": "ng test --no-watch"`
- Minimal standalone `AppComponent` (`OnPush`) rendering semantic shell landmarks (`<a href="#main-content" class="skip-link">`, `<header>`, `<nav aria-label="Primary">`, `<main id="main-content">` with single `<h1>`, `<footer>`) and Vitest spec (`app.component.spec.ts`) asserting landmarks, skip link, and heading hierarchy.

### 4. Accessibility Strategy (WCAG 2.2 AA — Standard Profile)
- **Compliance Profile**: Standard (AA) — WCAG 2.2 AA / EN 301 549 (`>= 4.5:1` normal text, `>= 3.0:1` UI/focus ring, `>= 2px` `:focus-visible` outline, `>= 24x24px` target size).
- **Applied Reference Guides (`.agents/skills/a11y/references/`)**:
  - `guide-navigation.md`: `<html lang="en">`, descriptive `<title>BuddhiAI CLI 2.0</title>`, skip link revealed on `:focus-visible`, landmark elements (`<header>`, `<nav aria-label="Primary">`, `<main id="main-content">`, `<footer>`), single `<h1>`, no skipped heading levels.
  - `guide-framework-mapping.md`: Native semantic HTML (`<a>`, `<button>`), no redundant ARIA roles (`aria-soup`), Angular `[attr.aria-*]` bindings.
  - `guide-visual-perception.md`: Contrast-verified base palette in `web-ui/src/styles.css` (verified with `buddhi scripts contrast --bg "#ffffff" --fg "#111827" "#4b5563" "#1d4ed8" --profile standard`):
    - Primary text `#111827` on `#ffffff`: **`17.74:1`** (PASS)
    - Secondary text `#4b5563` on `#ffffff`: **`7.56:1`** (PASS)
    - Focus ring / accent `#1d4ed8` on `#ffffff`: **`6.70:1`** (PASS)
    - Forced-colors-safe `:focus-visible` (`outline: 2px solid #1d4ed8; outline-offset: 2px;`).
- **Governance & Static Gate**:
  - Author `web-ui/A11Y-DECISIONS.md` and `web-ui/REPORT.md` (Standard version `2.5.0`, `Compliance Status: CONDITIONAL`, §3 naming `guide-navigation`, §4 contrast table matching exact hex tokens in `src/styles.css`) **after** final `web-ui/src/` edits so `verify-a11y` freshness checks pass.
  - Run `uv run --no-sync buddhi scripts verify-a11y web-ui --src src` (must exit `0` with `0` errors) and replicate in an unprimed subagent during `/verify` for `fresh-context` evidence.

### 5. Desktop Shell (`desktop/` — Tauri v2 Build-From-Source)
- `desktop/package.json`: `"private": true`, `@tauri-apps/cli` (`^2`), scripts for `tauri`, `check` (`cargo check --manifest-path src-tauri/Cargo.toml`), `dev`, `build`.
- `desktop/src-tauri/Cargo.toml`: `buddhi-desktop` crate (`edition = "2021"`), `tauri = "2"`, `tauri-build = "2"`.
- `desktop/src-tauri/tauri.conf.json`:
  - `productName: "BuddhiAI"`, `version: "2.0.0-alpha.0"`, `identifier: "com.buddhilive.buddhi"`
  - `build.frontendDist: "../../web-ui/dist/web-ui/browser"`, `build.devUrl: "http://localhost:4200"`, `build.beforeBuildCommand: "npm --prefix ../web-ui run build"`
  - Single `main` window (`1280x800`), `bundle.active: false` (or minimal generated `icons/icon.ico` + `icons/32x32.png` so Windows resource compilation passes cleanly).
- `desktop/src-tauri/capabilities/default.json`: `core:default` permission for `main`.
- `desktop/src-tauri/build.rs`, `src/main.rs`, `src/lib.rs`: Minimal Tauri v2 entrypoint (`sidecar.rs` deferred to Phase 4).

## Project Structure

### Documentation (this feature)

```text
.buddhi/specs/016-phase-1-reference/
├── spec.md              # Feature specification (/specify output)
├── plan.md              # This file (/spec-plan output)
└── tasks.md             # Implementation tasks (/spec-tasks output — next step)
```

### Source Code (repository root)

```text
buddhi-cli/
├── .gitignore                                 # Add node_modules/, .angular/, desktop/src-tauri/{target,gen}/
├── .buddhi/
│   └── .gitignore                             # Deduplicate + add core.db, core.db-wal, core.db-shm, daemon.pid, daemon.json
├── pyproject.toml                             # Add optional extras: core, daemon, tui, all
├── docs/
│   └── deepcode-audit.md                      # Clean-room audit of temp/deepcode (ASD-STE100 compliant)
├── src/buddhi/
│   ├── core/__init__.py                       # Phase 2 package scaffold
│   ├── daemon/__init__.py                     # Phase 3 package scaffold
│   ├── tui/__init__.py                        # Phase 4 package scaffold
│   └── util/fsutil.py                         # Idempotent 2.0 .buddhi/.gitignore appending
├── tests/
│   ├── test_fsutil.py                         # Updated + new idempotency & newline edge-case tests
│   ├── test_cli_generate.py                   # Updated .buddhi/.gitignore assertion
│   ├── core/test_core_package.py              # Base-import smoke test
│   ├── daemon/test_daemon_package.py          # Base-import smoke test (daemon + tui)
│   └── e2e/test_phase1_scaffold.py            # pyproject.toml extras & script preservation smoke test
├── web-ui/                                    # Angular 22 + angular.lk minimal accessible shell
│   ├── angular.json
│   ├── package.json
│   ├── tsconfig.json
│   ├── eslint.config.js
│   ├── .prettierrc
│   ├── .prettierignore
│   ├── components.json
│   ├── .postcssrc.json
│   ├── REPORT.md
│   ├── A11Y-DECISIONS.md
│   └── src/
│       ├── index.html
│       ├── main.ts
│       ├── styles.css
│       └── app/
│           ├── app.config.ts
│           ├── app.routes.ts
│           ├── app.component.{ts,html,css,spec.ts}
└── desktop/                                   # Tauri v2 build-from-source shell
    ├── package.json
    └── src-tauri/
        ├── Cargo.toml
        ├── build.rs
        ├── tauri.conf.json
        ├── capabilities/default.json
        ├── icons/                             # Minimal Windows/PNG icons for tauri-build
        └── src/
            ├── main.rs
            └── lib.rs
```

**Structure Decision**: Multi-surface monorepo keeping the existing Python `src/buddhi/` package intact at the root (`uv_build` isolates wheels to `src/buddhi/`), while adding sibling `web-ui/` (Angular 22) and `desktop/` (Tauri v2) directories matching `.buddhi/migration-guide.md` Section 2.

## Verification Matrix

| Gate | Command | Pass Criterion |
| --- | --- | --- |
| Python Tests | `uv run --no-sync pytest` | Exit `0`, 0 failures |
| Python Lint | `uv run --no-sync ruff check .` | Exit `0`, 0 diagnostics |
| Python Format | `uv run --no-sync ruff format --check .` | Exit `0`, 0 unformatted files |
| Python Types | `uv run --no-sync mypy src/ tests/` | Exit `0`, 0 errors |
| Wheel Isolation | `uv build` + archive listing | Exit `0`; wheel/sdist contain zero `web-ui/`, `desktop/`, or `temp/` entries |
| Audit STE Lint | `uv run --no-sync buddhi scripts ste-lint docs/deepcode-audit.md` | Exit `0`, 0 violations |
| Web UI Build | `npm --prefix web-ui run build` | Exit `0`, produces `web-ui/dist/web-ui/browser` |
| Web UI Lint | `npm --prefix web-ui run lint` | Exit `0`, ESLint + Prettier pass |
| Web UI Tests | `npm --prefix web-ui test` | Exit `0`, Vitest passes non-interactively |
| Web UI A11Y | `uv run --no-sync buddhi scripts verify-a11y web-ui --src src` | Exit `0`, 0 WCAG 2.2 AA errors |
| Desktop Rust | `cargo check --manifest-path desktop/src-tauri/Cargo.toml` | Exit `0`, 0 errors (run after `web-ui` build) |
| Zero Coupling | `git status -- temp/deepcode` + recursive search for `temp/deepcode` across `src/`, `web-ui/`, `desktop/`, `pyproject.toml` | Clean git status + `0` matches |

## Complexity Tracking

| Addition | Why Needed | Simpler Alternative Rejected Because |
| --- | --- | --- |
| Three-surface layout (`src/buddhi/`, `web-ui/`, `desktop/`) | BuddhiAI CLI 2.0 delivers CLI/TUI, Angular 22 Web UI, and Tauri v2 Desktop over one local daemon | Single Python-only package cannot host Angular 22 SPA or build-from-source Tauri v2 binary |
| Optional extras (`core`, `daemon`, `tui`, `all`) in `pyproject.toml` | Keeps v1.1.0 base CLI lightweight and offline-testable while declaring 2.0 dependencies | Adding `sqlite-vec`, `fastapi`, `textual` to core dependencies bloats v1 installs and risks Windows wheel friction |
