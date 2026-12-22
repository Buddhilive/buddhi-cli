# Feature Specification: Buddhi Agentic Platform (DeepCode Migration with LiteRT-LM, Angular 22, and Textual)

**Feature Branch**: `001-adapt-deepcode-agentic`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Analyze the `buddhi-cli` code base and adapt DeepCode project (`temp/deepcode`) as a fresh migration and implementation: core agentic service invokable as TUI, Desktop app (build from source), Web, etc.; local AI powered by LiteRT-LM CLI wrapped service (e.g., Gemma 4 E4B); Angular 22 WebUI with `angular.lk` using the same UI layout and color theme as `buddhi-ai`; Textual TUI using a matching color theme; replace all `deepcode` commands with `buddhi`; refer to `.agents` folder for skills, rules, and agent assets."

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Local AI Runtime & Core `buddhi` Agentic Service (Priority: P1)

A developer installs `buddhi-cli` on a local machine and runs `buddhi init`, `buddhi serve`, or `buddhi exec "<task>"`. The `buddhi` core service manages a local LiteRT-LM CLI model runtime (such as Gemma 4 E4B via `litert-lm serve` / `litert-lm run`), exposes a local JSON-RPC 2.0 daemon over loopback HTTP/WebSocket and stdio, loads project and user skills, rules, hooks, agents, and MCP configurations from `.agents/`, and executes coding tasks with sandboxed tool permissions and approval gates.

**Why this priority**: This is the foundational, frontend-neutral MVP slice. Every client surface (CLI, TUI, WebUI, Desktop) and every autonomous feature depends on the local LiteRT-LM runtime, the core agentic daemon, and `.agents/` discovery.

**Independent Test**: Start the daemon (`buddhi serve`), verify health and local LiteRT-LM model readiness via `buddhi doctor`, and run `buddhi exec "Summarize this repository" --json-result` in a workspace containing `.agents/skills/` and `.agents/rules/`. Verify exit code `0`, valid JSON result output, and zero external cloud API calls.

**Acceptance Scenarios**:

1. **Given** a machine with `litert-lm` installed and a workspace with `.agents/rules/` and `.agents/skills/`, **When** the user runs `buddhi init` and `buddhi doctor`, **Then** `buddhi` initializes `~/.buddhi` configuration, detects `litert-lm` availability, lists configured local models (defaulting to Gemma 4 E4B), and reports discovered `.agents/` assets.
2. **Given** the `buddhi` daemon is stopped, **When** the user runs `buddhi exec "<prompt>" --json`, **Then** `buddhi` ensures the local LiteRT-LM service is running, streams NDJSON events to stdout, applies `.agents/` rules and skills to the agent context, and exits with code `0` and a terminal result object on completion.
3. **Given** a workspace contains untrusted `.agents/hooks.json` definitions, **When** the agent starts a turn, **Then** `buddhi` enforces digest-based trust verification before executing any hook command and blocks untrusted hooks until approved.
4. **Given** a non-TTY headless run (`buddhi exec`) requests a mutating tool approval, **When** no interactive approval policy allows it, **Then** the service auto-denies the approval, writes an actionable message to stderr, and returns a non-zero exit code.

---

### User Story 2 - Textual TUI Surface with `buddhi-ai` Color Theme (Priority: P2)

A developer runs `buddhi` (or `buddhi tui` / `buddhi chat`) in a terminal to interact with the local coding agent. The terminal renders a full-screen Textual application styled with the `buddhi-ai` light and dark color palette (burnt orange primary accent, cool slate/indigo dark surfaces, crisp neutral light surfaces), streaming token output, syntax-highlighted code blocks, `@file` context expansion, slash commands, inline tool approval dialogs, and session switching.

**Why this priority**: The TUI is the primary daily developer interface for a CLI coding agent and validates real-time streaming, approvals, and session persistence against the P1 daemon without requiring browser or desktop builds.

**Independent Test**: Launch `buddhi tui` against a running P1 daemon, submit a coding prompt with an `@file` reference, approve a file-edit tool call inside the TUI, toggle light/dark theme, and resume the thread in a second TUI session.

**Acceptance Scenarios**:

1. **Given** a running `buddhi` daemon, **When** the user launches `buddhi` or `buddhi tui`, **Then** the Textual interface connects over local RPC/WebSocket, renders the `buddhi-ai`-aligned color theme, and displays active workspace, model status, and thread history.
2. **Given** an active TUI conversation, **When** the agent streams a response containing markdown, code blocks, and a tool approval request, **Then** the TUI renders tokens incrementally without blocking input and presents a keyboard-operable approval prompt (allow once, allow for session, deny).
3. **Given** the user switches between dark and light theme modes in the TUI, **When** the theme changes, **Then** all panels, borders, focus indicators, and primary accents update to match the corresponding `buddhi-ai` palette tokens with legible contrast.

---

### User Story 3 - Angular 22 + `angular.lk` WebUI Surface (Priority: P3)

A developer runs `buddhi web` to open the local browser workspace. The daemon issues a one-time session ticket, serves the compiled Angular 22 + `angular.lk` WebUI over loopback HTTP, and establishes an authenticated WebSocket RPC connection. The WebUI mirrors `buddhi-ai`'s `LkSidebarProvider` shell, typography (`Geist`, `Geist Mono`, `Source Serif 4`), and Tailwind v4 OKLCH light/dark theme tokens while exposing DeepCode's full coding-agent workbench: Chat/Threads, History, Models (LiteRT-LM lifecycle), Customizations (`.agents/` skills, rules, hooks, MCP servers, plugins), Approvals, Workspace/Diff/Terminal Inspector, Settings, Usage, and System Info.

**Why this priority**: The WebUI delivers the rich visual workbench and serves as the shared frontend bundle embedded by the Desktop app (P4).

**Independent Test**: Run `buddhi web`, open the loopback URL with the issued ticket, switch between Chat, Models, Customizations, Inspector, and Settings views, run a live agent turn with approval, and verify keyboard navigation and WCAG 2.2 AA contrast in both light and dark modes.

**Acceptance Scenarios**:

1. **Given** a running `buddhi` daemon, **When** the user runs `buddhi web`, **Then** `buddhi` issues a one-time auth ticket, opens `http://127.0.0.1:<port>/#ticket=<token>`, exchanges it for a local session, and connects to the daemon over WebSocket.
2. **Given** the WebUI is open, **When** the user inspects the layout and theme, **Then** it uses the `buddhi-ai` collapsible sidebar shell (`LkSidebarProvider` / `LkSidebarInset`), `angular.lk` components, OKLCH light/dark tokens (`--primary: oklch(0.6397 0.1720 36.4421)`), and theme switcher (`light` | `dark` | `system`).
3. **Given** the user opens Customizations and Models views, **When** they inspect or toggle `.agents/` skills, rules, hooks, MCP servers, or pull/start a LiteRT-LM model (e.g., Gemma 4 E4B), **Then** the daemon persists changes, emits live `skills.changed` / `mcp.changed` / `settings.changed` notifications, and updates connected clients without reload.
4. **Given** an active coding thread, **When** the agent edits files or runs terminal commands, **Then** the WebUI displays live diffs, terminal output streams, and inline approval controls in the workspace inspector.

---

### User Story 4 - Build-From-Source Tauri v2 Desktop App (Priority: P4)

A developer builds and launches the native desktop app (`buddhi desktop` or local Tauri build from source). The Tauri v2 shell embeds the Angular 22 WebUI (`frontendDist`), attaches to an existing healthy local `buddhi` daemon or spawns a managed sidecar daemon, monitors sidecar health with generation-guarded crash recovery, enforces strict local-only Content Security Policy (CSP), and shuts the sidecar down gracefully on window close.

**Why this priority**: Desktop wraps the already-verified P3 WebUI and P1 daemon into a self-contained native application built strictly from source with zero prebuilt third-party binaries.

**Independent Test**: Build the Angular 22 WebUI and Tauri v2 desktop binary from source, launch `buddhi desktop` with no daemon running, verify automatic daemon startup and readiness handshake within `45s`, execute a chat turn, close the window, and confirm clean daemon shutdown.

**Acceptance Scenarios**:

1. **Given** no `buddhi` daemon is running, **When** the user launches the Desktop app, **Then** the Tauri sidecar manager spawns `buddhi serve` (loopback HTTP/WS), completes the `initialize` readiness handshake within `45` seconds, and renders the Angular 22 workspace.
2. **Given** a healthy `buddhi` daemon is already running on the configured loopback port, **When** the user launches the Desktop app, **Then** the desktop shell attaches to the existing daemon without spawning a duplicate process.
3. **Given** the managed daemon crashes unexpectedly while the Desktop app is open, **When** the process exits, **Then** the sidecar manager transitions state to `crashed`, ignores stale callbacks from older process generations, surfaces a recovery banner with restart action, and allows clean `sidecar_restart`.
4. **Given** the user closes the Desktop window, **When** shutdown begins, **Then** the shell sends JSON-RPC `shutdown`, waits up to the grace period (`35s`), force-kills only if still alive, and leaves no orphaned daemon or `litert-lm` child processes.

---

### User Story 5 - Autonomous `/goal` Loop, Paper2Code Workflows, and Scheduled Automations (Priority: P5)

A developer delegates long-running or structured engineering work via `/goal` (`buddhi loop`), Paper2Code workflows, or recurring schedules (`buddhi schedule` / `buddhi automation`) from CLI, TUI, WebUI, or Desktop. The core service runs verification-gated goal loops (rule check → verify command → optional reviewer), executes multi-stage Paper2Code research-to-code pipelines, and triggers scheduled automations while respecting retry caps, staleness guards, and local approval policies.

**Why this priority**: These advanced orchestration capabilities deliver full DeepCode feature parity on top of the verified local runtime and multi-surface UI stack.

**Independent Test**: Start a `/goal` task with an explicit verification command (`buddhi loop`), confirm state transitions (`pending -> running -> verify -> passed` or `escalated` on stall/retry cap), run a Paper2Code workflow dry-run, and create/list/trigger a scheduled automation from both CLI and WebUI.

**Acceptance Scenarios**:

1. **Given** a user starts a `/goal` with an explicit verification command, **When** the agent claims completion, **Then** the runtime calls `settle()`, runs the verification pipeline (rule check -> verify command -> optional independent review), transitions to `passed` on confirmation, or retries until `passed` or a guard fires (`3` consecutive stalled claims, `10` total rejections, or `impossible = true`).
2. **Given** a user provides a research paper or design spec to a Paper2Code workflow, **When** the workflow runs via CLI, TUI, or WebUI, **Then** the core `WorkflowService` orchestrates planning, architecture extraction, and code generation stages using the local LiteRT-LM runtime and streams stage progress over JSON-RPC notifications.
3. **Given** a user creates a recurring automation (`buddhi automation` / `buddhi schedule`), **When** the schedule triggers, **Then** the daemon executes the configured prompt/workflow in the target workspace, persists run history in SQLite, and surfaces results in CLI, TUI, WebUI, and Desktop.

---

### Edge Cases

- **`litert-lm` CLI missing or unhealthy**: `buddhi` detects the missing binary at startup or `buddhi doctor`, exits gracefully with installation guidance (`uv tool install litert-lm`), and does not hang waiting for a local server port.
- **GPU backend unavailable on host**: When `--backend=gpu` fails during `litert-lm serve` startup, the LiteRT-LM service wrapper falls back to CPU backend (when configured) and emits a `server.warning` notification to connected surfaces.
- **Port conflict on loopback daemon or LiteRT-LM server**: If the default loopback port is occupied by an unrelated process, `buddhi` reports a clear port-conflict error or selects an available ephemeral port when configured, recording active PID/port/token in `~/.buddhi` service state.
- **WebSocket backpressure & slow clients**: Clients exceeding `1024` outbound frames or `8 MiB` are disconnected with close code `1013` and recover missed durable events via `event/replay` upon reconnect.
- **Daemon drain mode during shutdown**: While draining, the daemon allows only `initialize`, `shutdown`, `event/replay`, `approval/respond`, and read/interrupt/close methods; all other calls receive JSON-RPC error `-32000` (`SERVICE_DRAINING`, `retryable: true`).
- **Missing or malformed `.agents/` files**: A workspace without `.agents/` operates cleanly using user-global `~/.agents/` and builtin system skills; malformed YAML frontmatter or invalid JSON in a single skill/rule/hook logs a diagnostic warning without crashing the daemon.
- **Goal objective edited mid-verification**: External edits to `expected_objective` invalidate in-flight verification verdicts so stale verdicts cannot mark a modified goal as `passed`.
- **Token budget pressure on edge models (e.g., Gemma 4 E4B)**: When context approaches `70%` of the active model's token budget, the runtime triggers compaction/microcompaction and emits a `server.warning` context-pressure alert.

---

## Requirements *(mandatory)*

### Functional Requirements

#### CLI & Brand Migration
- **FR-001**: System MUST expose `buddhi` as the sole CLI command across all entrypoints, subcommands, help text, shell completions, OS service definitions, and user state paths (`~/.buddhi`), replacing every `deepcode` command and `~/.deepcode` reference.
- **FR-002**: System MUST support the adapted DeepCode CLI command surface under `buddhi`: default/`tui`/`chat`, `web`, `desktop`, `serve`, `service`, `init`, `exec`, `loop`, `schedule`, `automation`, `approval`, `model` (replacing cloud `provider`), `skill`, `plugin`, `hooks`, `mcp`, `session`, `workflow`, `schema`, `exit-codes`, and `doctor`.
- **FR-003**: System MUST be implemented as a clean-slate migration in `buddhi-cli` without copying, importing, or modifying files under `temp/deepcode` at runtime, and without re-porting `buddhi` v1 commands (`generate`, `graph`, `docs`, `sdd`, `scripts`) in this feature.

#### Local AI Runtime (LiteRT-LM CLI Wrapper)
- **FR-004**: System MUST run strictly local AI inference by wrapping the LiteRT-LM CLI (`litert-lm`), managing model pulls from Hugging Face LiteRT repositories (defaulting to Gemma 4 E4B `litert-community/gemma-4-E4B-it-litert-lm` and supporting Gemma 4 E2B and other `.litertlm` models), backend selection (`gpu`/`cpu`), and optional speculative decoding.
- **FR-005**: System MUST manage the lifecycle (`start`, `stop`, `restart`, `health`, `status`, model switching) of a local `litert-lm serve` process and communicate with its loopback OpenAI-compatible HTTP endpoint for streaming chat completions and tool calls.
- **FR-006**: System MUST omit all cloud-only capabilities and RPC namespaces: cloud provider login/logout (`provider/login/*`, `provider/logout`), remote OAuth flows (`mcp/oauth/*`), billing/subscription endpoints, voice dictation, and external telemetry.

#### Core Agentic Service & Clean-Room IPC
- **FR-007**: System MUST provide a frontend-neutral core application service (`core/` + `app_server/`) exposing a JSON-RPC 2.0 protocol over loopback HTTP/WebSocket (`127.0.0.1`) and stdio, backed by SQLite persistence for projects, threads, turns, goals, approvals, workflows, and automation runs.
- **FR-008**: System MUST enforce the clean-room WebSocket framing, heartbeat (`30s` ping / `2s` pong), client limit (`32`), queue backpressure (`1024` frames / `8 MiB`, close code `1013`), `event/replay` recovery, concurrency isolation (`8` normal / `4` slow), and drain-mode semantics defined in `docs/deepcode-audit.md`.
- **FR-009**: System MUST implement headless execution (`buddhi exec`) supporting human transcript (`--transcript summary|normal|verbose`), NDJSON streaming (`--json`), final JSON summary (`--json-result`), detached execution (`--detach`), and canonical exit codes (`0`, `1`, `130`).

#### `.agents/` Canonical Discovery
- **FR-010**: System MUST treat `.agents/` (project workspace hierarchy up to workspace root, plus `~/.agents/` user global) as the canonical directory for skills (`.agents/skills/*/SKILL.md`), rules (`.agents/rules/*.md` plus `AGENTS.md`), subagent presets (`.agents/agents/*.md`), hooks (`.agents/hooks.json` and `.agents/hooks/`), memory (`.agents/memory/`), and MCP configuration (`.agents/mcp_config.json`).
- **FR-011**: System MUST gate workspace hook execution behind cryptographic digest trust verification and expose live configuration reloads (`skills.changed`, `mcp.changed`, `settings.changed`) over JSON-RPC notifications.

#### Textual TUI Surface
- **FR-012**: System MUST implement the interactive TUI (`buddhi`, `buddhi tui`, `buddhi chat`) using the Python `textual` library (replacing DeepCode's Rich REPL).
- **FR-013**: The Textual TUI MUST implement light and dark themes derived from `buddhi-ai`'s color palette (burnt orange primary accent, cool slate/indigo dark background and panels, neutral light surfaces, semantic destructive/muted/border tokens) and support streaming markdown, code syntax highlighting, `@file` completion, slash commands (`/goal`, `/model`, `/theme`, `/skills`, etc.), session resume, and inline approval dialogs.

#### Angular 22 + `angular.lk` WebUI & Design System
- **FR-014**: System MUST implement the WebUI (`web-ui/`) using Angular 22, Tailwind CSS v4, and `angular.lk` UI primitives (`LkSidebarProvider`, `LkSidebarInset`, `LkButton`, `LkDropdownMenu`, `LkDialog`, `LkToaster`, etc.), replicating `buddhi-ai`'s collapsible sidebar layout, `Geist` / `Geist Mono` / `Source Serif 4` typography, and OKLCH light/dark theme tokens (`--primary: oklch(0.6397 0.1720 36.4421)`).
- **FR-015**: System MUST define and maintain a repository `DESIGN.md` documenting the shared two-layer design tokens (mapping OKLCH WebUI tokens and equivalent hex/RGB Textual TUI tokens) and component conventions; `/design-md` SHOULD be run during planning/implementation to validate tokens and contrast.
- **FR-016**: The WebUI MUST provide full DeepCode coding-agent feature surfaces adapted to `buddhi-ai`'s navigation structure: Chat/Threads, History, Models (LiteRT-LM management), Customizations (`.agents/` skills, rules, hooks, agents, plugins, MCP), Goal Runner, Paper2Code Workflows, Scheduled Automations, Workspace/Diff/Terminal Inspector, Approvals, Settings, Usage, and System Info.
- **FR-017**: The daemon MUST serve the compiled Angular 22 WebUI statically over loopback HTTP (`buddhi web`) with one-time ticket browser authentication (`/#ticket=<token>`) and origin-scoped session tokens.

#### Accessibility (A11Y)
- **FR-018**: All WebUI, Desktop, and TUI interactive surfaces MUST meet **WCAG 2.2 AA** (and EN 301 549) compliance per the `a11y` skill: minimum `4.5:1` contrast for normal text and `3:1` for UI components/focus indicators in both light and dark modes (verified programmatically, never estimated), full keyboard operability with visible focus rings and no keyboard traps, semantic HTML/WAI-ARIA landmarks and accessible names on all icon-only controls, live-region announcements for streaming status and approval prompts, and `prefers-reduced-motion` support.

#### Build-From-Source Tauri v2 Desktop App
- **FR-019**: System MUST provide a Tauri v2 desktop application (`desktop/`) built strictly from source (`beforeBuildCommand` compiling `web-ui/`, `frontendDist` pointing to the Angular 22 browser output) with no prebuilt third-party binaries.
- **FR-020**: The Desktop shell MUST manage the local `buddhi` daemon lifecycle (attach to healthy daemon or spawn sidecar, `AtomicU64` generation-guarded callbacks, `45s` startup readiness handshake, `35s` graceful shutdown grace period, and loopback-only CSP `connect-src`).

#### Autonomous `/goal`, Paper2Code Workflows, and Scheduled Automations
- **FR-021**: System MUST implement the `/goal` verification state machine (`pending -> running -> verify -> passed | retry | escalated`, plus `paused`, `reopen`, `cleared`), turn-scoped `GoalRuntimeContext`, tiered verification pipeline (rule check -> verify command -> optional reviewer), retry/stall guards (`3` stalled claims, `10` rejections, `impossible = true`), and two-step confirmation for agent-proposed verification checks.
- **FR-022**: System MUST migrate DeepCode's Paper2Code multi-stage workflow engine and recurring schedule/automation subsystem into `core/` and expose them via CLI (`buddhi workflow`, `buddhi schedule`, `buddhi automation`), TUI slash commands, WebUI, and Desktop.

### Key Entities

- **ModelRuntime**: Represents a local LiteRT-LM model configuration and process state (model ID, Hugging Face repo, `.litertlm` filename, backend `gpu`/`cpu`, speculative decoding flag, loopback port, health status, context budget).
- **WorkspaceProject**: Represents a local repository or folder managed by `buddhi` (root path, discovered `.agents/` assets, trust digests for hooks, active settings).
- **Thread & Turn**: Represents a persistent conversation (`Thread`) and an individual prompt-response-tool execution cycle (`Turn`), including streaming deltas, tool invocations, token counts, and final status.
- **Goal**: Represents an autonomous verification-gated objective bound to a thread (objective text, state, verification commands, `progress_marker`, rejection count, stall count, verdict history).
- **ApprovalRequest**: Represents a pending or resolved human-in-the-loop permission decision for a mutating tool or command (tool name, risk level, arguments summary, scope: once/session/denied).
- **AgentExtension**: Represents a discoverable `.agents/` customization item — Skill, Rule, Hook, AgentPreset, Plugin, or MCP Server — with source scope (`project` | `user` | `builtin`), enabled state, and trust digest (for hooks).
- **WorkflowRun**: Represents a Paper2Code or multi-stage workflow execution (workflow type, input artifact/spec, current stage, stage outputs, status).
- **AutomationSchedule**: Represents a recurring or one-shot scheduled agent task (cron/interval expression, target workspace, prompt/workflow, enabled flag, last run status, run history).
- **SessionTicket**: Represents a short-lived, single-use loopback authentication token exchanged by the WebUI for an origin-scoped WebSocket RPC session.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A developer can install `buddhi-cli`, initialize `~/.buddhi`, start the LiteRT-LM service with Gemma 4 E4B, and complete a first verified coding task via `buddhi exec` or `buddhi tui` in under 5 minutes (excluding one-time model weight download) with zero cloud API keys or outbound inference traffic.
- **SC-002**: Zero occurrences of `deepcode` CLI commands, `~/.deepcode` default paths, or runtime imports from `temp/deepcode` exist in the shipped `buddhi-cli` package.
- **SC-003**: All four user surfaces (Headless CLI, Textual TUI, Angular 22 WebUI, and Tauri v2 Desktop) connect to the single `buddhi` core daemon and reflect live thread, approval, and `.agents/` configuration updates within 500 ms.
- **SC-004**: 100% of `.agents/skills/`, `.agents/rules/`, `.agents/agents/`, `.agents/hooks.json`, `.agents/memory/`, and `.agents/mcp_config.json` assets in a workspace are discovered and respected by the agent runtime without requiring `.deepcode/` or `.claude/` fallback directories.
- **SC-005**: The Angular 22 WebUI and Desktop app pass automated WCAG 2.2 AA static checks and programmatic color-contrast verification (`>= 4.5:1` text, `>= 3:1` UI) in both light and dark modes, with visual layout and color tokens matching `buddhi-ai`.
- **SC-006**: The Tauri v2 Desktop app builds cleanly from source on a developer workstation, completes daemon readiness handshake within `45s` on cold start, and leaves zero orphaned processes after window close.
- **SC-007**: Autonomous `/goal` runs enforce verification gates and deterministically terminate (`passed` or `escalated`) within configured retry/stall bounds on 100% of test scenarios, including simulated stalls, command failures, and mid-run objective edits.

---

## Assumptions

- **Target users**: Developers running local AI coding workflows on Windows, macOS, or Linux workstations with sufficient RAM/VRAM for Gemma 4 E4B/E2B via LiteRT-LM CLI.
- **Clean-slate v2 scope**: Because `v2` was reset (`41c7359`), `buddhi` v1 commands (`generate`, `graph`, `docs`, `sdd`, `scripts`) are intentionally excluded from this migration specification and may be integrated in a future spec if needed.
- **Local-only inference**: All LLM inference runs locally through the `litert-lm` CLI wrapped service; cloud LLM APIs, remote OAuth, billing, and telemetry are out of scope.
- **Reference repositories are read-only**: `temp/deepcode` and `C:\DevDojo\Buddhi\buddhi-ai-vibe\buddhi-ai` serve strictly as architectural and visual references; no runtime code imports or modifies them.
- **Prerequisite toolchain**: Users building from source have Python 3.12+, `uv`, Node.js + `pnpm` (for Angular 22 WebUI), Rust/Cargo (for Tauri v2 Desktop), and `litert-lm` CLI installed.
