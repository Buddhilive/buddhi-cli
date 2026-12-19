# Feature Specification: Phase 1 — Reference Audit & Workspace Configuration

**Feature Branch**: `016-phase-1-reference`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "implement Phase 1 (Reference Audit & Workspace Configuration) of `.buddhi/migration-guide.md`"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Clean-Room Reference Audit of `temp/deepcode` (Priority: P1)

As a BuddhiAI CLI 2.0 developer, I need a clean-room architectural audit document (`docs/deepcode-audit.md`) extracted from the read-only `temp/deepcode` reference repository so that Phases 2–4 have authoritative, self-contained specifications for IPC framing, `/goal` state transitions, headless JSON execution, and Tauri v2 sidecar lifecycle without any runtime, build, or import dependency on `temp/deepcode`.

**Why this priority**: Every subsequent migration phase (daemon protocol, `/goal` loop, `exec --json`, and desktop sidecar) depends on these clean-room contracts. Completing the audit first establishes the architectural blueprint and isolates `temp/deepcode` strictly as a read-only reference.

**Independent Test**: Can be verified independently by inspecting `docs/deepcode-audit.md` against all four required sections (IPC/Event Stream, `/goal` Loop & Verification States, Headless Worker `exec --json`, Tauri v2 Sidecar Lifecycle), confirming `git status` shows zero changes inside `temp/deepcode`, and running `buddhi scripts ste-lint docs/deepcode-audit.md`.

**Acceptance Scenarios**:

1. **Given** the read-only reference files under `temp/deepcode/`, **When** the reference audit is produced at `docs/deepcode-audit.md`, **Then** it documents clean-room specifications for JSON-RPC 2.0 framing, heartbeat/reconnect semantics, and streaming notification envelopes while explicitly omitting cloud provider auth/billing (`provider/login/*`) and telemetry methods.
2. **Given** `temp/deepcode/core/agent_runtime/goal_runtime.py`, `goal_verifier.py`, and `cli/tui/goal_controller.py`, **When** the `/goal` section is reviewed, **Then** it specifies the state machine (`pending -> running -> verify -> passed | retry | escalated`), verification gate transitions, and retry-cap guards.
3. **Given** `temp/deepcode/cli/exec_cli.py`, **When** the headless worker section is reviewed, **Then** it defines the machine-readable NDJSON/JSON summary output schema for `buddhi exec --json`.
4. **Given** `temp/deepcode/desktop/src-tauri/src/sidecar.rs` and `tauri.conf.json`, **When** the desktop sidecar section is reviewed, **Then** it documents process spawn, startup readiness probing, lifecycle events, and graceful shutdown sequence.
5. **Given** the completed audit, **When** searching `src/`, `web-ui/`, and `desktop/` for `temp/deepcode`, **Then** zero matches are found and no files inside `temp/deepcode` are modified or copied verbatim.

---

### User Story 2 - Python 2.0 Workspace Layout, Optional Extras & `.buddhi/.gitignore` Hygiene (Priority: P2)

As a Python contributor to `buddhi-cli`, I need the 2.0 package directories, optional dependency groups in `pyproject.toml`, and updated `.buddhi/.gitignore` rules configured so that Phases 2–4 modules can be developed cleanly without bloating the v1 base install or regressing existing tests, linting, or type checks.

**Why this priority**: Establishes the Python package structure, dependency boundaries, and runtime file hygiene required immediately before Phase 2 begins, while guaranteeing 100% backward compatibility for v1.1.0 users.

**Independent Test**: Can be verified independently by checking directory creation (`src/buddhi/core/`, `src/buddhi/daemon/`, `src/buddhi/tui/`, `tests/core/`, `tests/daemon/`, `tests/e2e/`), validating `pyproject.toml` extras and entrypoints, running unit tests for idempotent `.buddhi/.gitignore` updates in `src/buddhi/util/fsutil.py`, and running `uv run pytest`, `uv run ruff check .`, and `uv run mypy src/ tests/`.

**Acceptance Scenarios**:

1. **Given** the repository root, **When** Python 2.0 package scaffolding is applied, **Then** `src/buddhi/core/`, `src/buddhi/daemon/`, `src/buddhi/tui/`, `tests/core/`, `tests/daemon/`, and `tests/e2e/` exist as valid Python package/test directories.
2. **Given** `pyproject.toml`, **When** 2.0 dependencies are configured, **Then** `[project.optional-dependencies]` defines `core` (`sqlite-vec`, `pydantic>=2.0`), `daemon` (`fastapi`, `uvicorn`, `websockets`, `httpx`, `pydantic>=2.0`), `tui` (`textual`, `websockets`), and `all` (aggregating extras), while keeping `[project.dependencies]` lightweight and leaving `buddhi = "buddhi:main"` and `buddhi-mcp = "buddhi.mcp.server:main"` unchanged.
3. **Given** a newly initialized workspace or an existing workspace with a custom `.buddhi/.gitignore`, **When** `ensure_buddhi_dirs()` in `src/buddhi/util/fsutil.py` runs, **Then** missing 2.0 runtime entries (`core.db`, `core.db-wal`, `core.db-shm`, `daemon.pid`, `daemon.json`) are appended idempotently without overwriting or duplicating existing user lines.
4. **Given** this repository's `.buddhi/.gitignore`, **When** updated, **Then** it ignores `core.db`, `core.db-wal`, `core.db-shm`, `daemon.pid`, and `daemon.json` alongside existing `graphs/`, `docs/`, and `site/` rules.
5. **Given** all Python changes in Phase 1, **When** running the existing verification suite (`pytest`, `ruff check`, `mypy`), **Then** all tests and checks pass with zero regressions.

---

### User Story 3 - Angular 22 + `angular.lk` Web UI Shell (Priority: P3)

As a frontend contributor, I need `web-ui/` initialized with Angular 22, Angular Layout Kit (`angular.lk`), ESLint, Prettier, and Vitest as a minimal buildable and accessible shell so that Phase 4 can build the Dashboard, Explorer, and Task Trace views on a verified toolchain.

**Why this priority**: Decouples Angular 22 + `angular.lk` toolchain setup, formatting/linting, Vitest testing, and accessibility gate wiring from Phase 4 feature implementation.

**Independent Test**: Can be verified independently by running `npm run build`, `npm run lint`, and `npm test` (Vitest) inside `web-ui/`, and running `buddhi scripts verify-a11y web-ui --src src` with zero WCAG 2.2 AA violations.

**Acceptance Scenarios**:

1. **Given** the repository root, **When** `web-ui/` is initialized, **Then** it contains an Angular 22 project with `angular.lk` installed, ESLint and Prettier configured, and Vitest configured as the unit test runner.
2. **Given** the minimal `web-ui/` shell (no Phase 4 feature views), **When** `npm run build`, `npm run lint`, and `npm test` are executed in `web-ui/`, **Then** all three commands exit with code `0`.
3. **Given** the `web-ui/` source tree, **When** `buddhi scripts verify-a11y web-ui --src src` runs, **Then** it passes WCAG 2.2 AA static accessibility checks with zero blocking findings.

---

### User Story 4 - Tauri v2 Build-From-Source Desktop Shell (Priority: P4)

As a desktop contributor, I need `desktop/` initialized with Tauri v2 (`package.json`, `src-tauri/Cargo.toml`, `src-tauri/tauri.conf.json`, and minimal Rust entrypoint) wired to the `web-ui/` build output so that the desktop app compiles cleanly from source and is ready for Phase 4 sidecar integration.

**Why this priority**: Validates Rust/Tauri v2 compilation and `frontendDist` path wiring early, preventing toolchain surprises during Phase 4 multi-surface integration.

**Independent Test**: Can be verified independently by inspecting `desktop/src-tauri/tauri.conf.json` (`frontendDist` pointing to `../web-ui/dist/...`) and running `cargo check` in `desktop/src-tauri/`.

**Acceptance Scenarios**:

1. **Given** the repository root, **When** `desktop/` is initialized with Tauri v2, **Then** `desktop/package.json`, `desktop/src-tauri/Cargo.toml`, `desktop/src-tauri/tauri.conf.json`, and minimal `src/main.rs` / `src/lib.rs` exist and build from source with no prebuilt third-party binaries.
2. **Given** `desktop/src-tauri/tauri.conf.json`, **When** inspected, **Then** `frontendDist` points to the exact Angular 22 production output directory under `../web-ui/dist/...`.
3. **Given** the initialized `desktop/src-tauri/` crate, **When** `cargo check` runs, **Then** it exits with code `0` with zero errors.

---

### Edge Cases

- **Existing `.buddhi/.gitignore` with user customizations or duplicates**: Appending missing 2.0 entries in `fsutil.py` must preserve all existing user lines, handle missing trailing newlines cleanly, and avoid adding duplicate entries on repeated runs.
- **Offline / sandboxed Python test runs**: `uv run --no-sync pytest` must continue to work cleanly without requiring network access when base dependencies are already synced; optional extras must not break default `uv sync` or v1 CLI behavior.
- **Read-only `temp/deepcode` boundary**: No file in `src/`, `web-ui/`, `desktop/`, or `pyproject.toml` may import, reference, or copy source code from `temp/deepcode`.
- **Tauri `frontendDist` missing before `web-ui` build**: `cargo check` / `tauri` configuration must document and align with `web-ui`'s exact output directory (`dist/<project>/browser`) so builds do not fail on path mismatch.
- **Code graph indexing of new surfaces**: Running `buddhi generate` after adding `web-ui/` and `desktop/` must not break or bloat `.buddhi/graphs/tree-graph.db` (e.g., `node_modules/` and `target/` remain ignored via `.gitignore`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repository MUST include `docs/deepcode-audit.md` containing clean-room specifications for (a) JSON-RPC 2.0 IPC & WebSocket event streaming (omitting cloud auth/billing/telemetry), (b) `/goal` execution & verification state machine with retry-cap guards, (c) `exec --json` machine-readable output contract, and (d) Tauri v2 sidecar spawn, health probe, and graceful shutdown lifecycle.
- **FR-002**: `docs/deepcode-audit.md` MUST conform to ASD-STE100 structural clarity rules and pass `buddhi scripts ste-lint docs/deepcode-audit.md`.
- **FR-003**: The workspace MUST have zero runtime, build, or import dependencies on `temp/deepcode`, and zero modifications to files inside `temp/deepcode`.
- **FR-004**: The Python package layout MUST include `src/buddhi/core/`, `src/buddhi/daemon/`, `src/buddhi/tui/`, `tests/core/`, `tests/daemon/`, and `tests/e2e/`.
- **FR-005**: `pyproject.toml` MUST define `[project.optional-dependencies]` extras for `core` (`sqlite-vec`, `pydantic>=2.0`), `daemon` (`fastapi`, `uvicorn`, `websockets`, `httpx`, `pydantic>=2.0`), `tui` (`textual`, `websockets`), and `all`, while keeping `[project.dependencies]` focused on v1 core and preserving `buddhi` and `buddhi-mcp` console scripts.
- **FR-006**: `src/buddhi/util/fsutil.py` MUST update `ensure_buddhi_dirs()` (and its ignore rule constants) to idempotently ensure `core.db`, `core.db-wal`, `core.db-shm`, `daemon.pid`, and `daemon.json` are present in `.buddhi/.gitignore` for both newly created and existing workspaces without removing user-defined entries.
- **FR-007**: This repository's `.buddhi/.gitignore` MUST include `core.db`, `core.db-wal`, `core.db-shm`, `daemon.pid`, and `daemon.json` (and root `.gitignore` MUST keep `node_modules/`, `dist/`, and `desktop/src-tauri/target/` excluded from git).
- **FR-008**: `web-ui/` MUST be initialized as an Angular 22 application with `angular.lk` installed, ESLint and Prettier configured, and Vitest configured for unit tests, containing only a minimal buildable shell (feature screens deferred to Phase 4).
- **FR-009 (Accessibility — A11Y)**: The `web-ui/` shell MUST conform to WCAG 2.2 AA / EN 301 549 standards (semantic HTML landmarks, keyboard operability, accessible names, and compliant color contrast per the `a11y` skill) and pass `buddhi scripts verify-a11y web-ui --src src`. Before Phase 4 feature UI styling begins, project design tokens SHOULD be codified via `/design-md` into `DESIGN.md`.
- **FR-010**: `desktop/` MUST be initialized as a Tauri v2 build-from-source workspace (`desktop/package.json`, `desktop/src-tauri/Cargo.toml`, `desktop/src-tauri/tauri.conf.json`, `desktop/src-tauri/src/main.rs`, `desktop/src-tauri/src/lib.rs`) with `frontendDist` pointing to the `web-ui/` production output directory.
- **FR-011**: Existing v1.1.0 Python tests (`pytest`), lint (`ruff check .`), format check (`ruff format --check .`), and typecheck (`mypy src/ tests/`) MUST remain 100% green after Phase 1 changes.

### Key Entities

- **Reference Audit Document (`docs/deepcode-audit.md`)**: Clean-room specification capturing protocol schemas, state transitions, JSON output contracts, and sidecar lifecycle from `temp/deepcode` for downstream implementation phases.
- **Workspace Configuration Manifests**: `pyproject.toml` (Python extras and entrypoints), `web-ui/package.json` & `angular.json` (Angular 22 + `angular.lk` + Vitest/ESLint/Prettier), and `desktop/src-tauri/Cargo.toml` & `tauri.conf.json` (Tauri v2 build-from-source configuration).
- **Runtime Ignore Policy (`.buddhi/.gitignore` & `src/buddhi/util/fsutil.py`)**: Idempotent rule list preventing ephemeral SQLite WAL/SHM files and daemon PID/metadata files from polluting version control.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `docs/deepcode-audit.md` exists, covers all four required architectural areas (IPC, `/goal`, `exec --json`, sidecar lifecycle), and exits `0` on `buddhi scripts ste-lint docs/deepcode-audit.md`.
- **SC-002**: A recursive search for `temp/deepcode` across `src/`, `web-ui/`, and `desktop/` returns `0` matches.
- **SC-003**: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy src/ tests/` all pass with exit code `0` and zero regressions (including new unit tests for idempotent `.buddhi/.gitignore` handling).
- **SC-004**: `web-ui/` passes `npm run build`, `npm run lint`, `npm test` (Vitest), and `buddhi scripts verify-a11y web-ui --src src` with exit code `0`.
- **SC-005**: `desktop/src-tauri/` passes `cargo check` with exit code `0` and references the verified `web-ui/dist/...` output path in `tauri.conf.json`.

## Assumptions

- **Local Toolchains**: Confirmed installed in the development environment — `Python 3.10.11`, `uv 0.9.28`, `node v26.14.0`, `npm 11.21.3`, `rustc 1.97.1`, and `cargo 1.97.1`.
- **Read-Only Reference Present**: All 10 target reference files under `temp/deepcode/` are verified present locally for Phase 1.1 inspection.
- **Scope Boundary**: No Phase 2–4 business logic (`CoreDatabase`, `GoalRunner`, JSON-RPC daemon server, `buddhi-mcp` v2 tools, TUI panes, Angular feature views, or Rust `sidecar.rs` implementation) is implemented in Phase 1.
- **Design System**: `DESIGN.md` does not yet exist in the repository; Phase 1 ships a minimal accessible Angular shell and defers full visual tokens/theming to `/design-md` ahead of Phase 4.
