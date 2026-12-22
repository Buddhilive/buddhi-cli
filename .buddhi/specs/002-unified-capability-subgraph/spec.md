# Feature Specification: Unified Capability Subgraph Retrieval & State Gating MCP Server

**Feature Branch**: `002-unified-capability-subgraph`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Implement a Unified Capability Subgraph Retrieval & State Gating as an MCP server that will be connected to `buddhi-cli` coding agent and any coding agent like Google Antigravity. Inspired by Tool RAG (arXiv:2305.15334), Agent-as-a-Graph (arXiv:2511.18194v1), Dynamic Tool Dependency Retrieval (arXiv:2512.17052v4), Tool Attention (arXiv:2604.21816v1), and Database-Backed MCP Skills (Laravel MCP 1.4.0)."

## Overview & Research Grounding

Modern coding agents suffer from the **MCP / Context Tax**: eagerly injecting every `.agents/` skill, rule, workflow, agent preset, and downstream MCP tool JSON schema into every turn consumes 10k–60k tokens, degrades reasoning near context pressure thresholds (70% in `buddhi-cli`), and breaks down on multi-step tool dependencies.

This feature introduces a **Unified Capability Graph** stored in `buddhi.db` (SQLite WAL) and exposed via a local-only MCP server (`buddhi mcp serve`) for both `buddhi-cli` and external MCP hosts (such as Google Antigravity or Claude Code). Its design synthesizes five mechanisms:

1. **Tool RAG (arXiv:2305.15334)**: Ground agent tool/skill calls in freshly retrieved, versioned schemas at test time so parameter updates never require retraining or static prompt edits.
2. **Agent-as-a-Graph (arXiv:2511.18194v1)**: Model all capabilities (MCP servers, tools, skills, rules, workflows, agent presets) in a unified bipartite/typed graph; combine semantic matches across node types with type-weighted Reciprocal Rank Fusion (**wRRF**) and traverse ownership/parent edges to preserve execution context.
3. **Dynamic Tool Dependency Retrieval — DTDR (arXiv:2512.17052v4)**: Condition retrieval on both the user intent and the evolving execution plan/history, expanding explicit dependency edges and learned co-occurrence transitions across multi-step workflows.
4. **Tool Attention (arXiv:2604.21816v1)**: Eliminate per-turn schema bloat through **Intent–Schema Overlap (ISO)** scoring, a **State-Aware Gating** function (preconditions, workflow phases, access scopes), and a **Two-Phase Lazy Schema Loader** (Tier-1 compressed stubs → Tier-2 full payloads on demand).
5. **Database-Backed MCP Skills (Laravel MCP 1.4.0)**: Support live, database-backed capability records (skills, rules, workflows, policies) alongside hot-synced `.agents/` filesystem assets, enforcing strict content safety limits.

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Unified Capability Graph Ingestion & Lazy Subgraph Retrieval via MCP (Priority: P1)

A developer connects `buddhi-cli` or an external MCP-compatible coding agent (such as Google Antigravity) to `buddhi mcp serve` over stdio. On startup, the server indexes all `.agents/` assets (skills, rules, agent presets, workflows, and downstream `mcp_config.json` tool definitions) into the local SQLite capability graph. Instead of loading every `.agents/` file and downstream tool schema into the agent's system prompt, the agent sees only a constant, minimal set of meta-tools. When given a task, the agent calls `capability_retrieve` to receive a compressed Tier-1 summary subgraph (matching tools, skills, rules, and parent relationships) and calls `capability_hydrate` to fetch full schemas or markdown instructions only for the capabilities it chooses to use.

**Why this priority**: This is the standalone MVP slice that immediately eliminates eager `.agents/` and MCP schema bloat for any MCP client while keeping zero-cloud-egress local execution.

**Independent Test**: Start `buddhi mcp serve` over stdio against a workspace containing 50+ skills/rules/tools; call `tools/list`, `capability_retrieve`, and `capability_hydrate` via a JSON-RPC MCP client; verify constant meta-tool token footprint, accurate wRRF-ranked Tier-1 subgraph results, and on-demand Tier-2 hydration.

**Acceptance Scenarios**:

1. **Given** a workspace with `.agents/skills/`, `.agents/rules/`, `.agents/agents/`, and `.agents/mcp_config.json`, **When** an MCP client connects to `buddhi mcp serve` and calls `tools/list`, **Then** the server exposes only the constant meta-tool surface (`capability_retrieve`, `capability_hydrate`, `capability_invoke`, `capability_state`) totaling under 1,000 tokens.
2. **Given** an indexed capability graph with heterogeneous nodes (tools, skills, rules, workflows, agent presets), **When** the client calls `capability_retrieve` with a task intent and optional active file paths, **Then** the server returns a compressed Tier-1 subgraph ranked by hybrid local search (FTS5 BM25 + local vector ISO score fused via type-weighted wRRF) including parent/owner links and applicable path-scoped rules.
3. **Given** a Tier-1 capability ID returned by `capability_retrieve`, **When** the client calls `capability_hydrate` with one or more capability IDs, **Then** the server returns the full Tier-2 payload (complete JSON tool schema, full skill/rule markdown body, or workflow steps) along with its current version hash.
4. **Given** a downstream tool schema updated on disk or in a local stdio MCP server, **When** the client re-hydrates that capability, **Then** the server returns the updated schema without requiring client restart or prompt reconfiguration.

---

### User Story 2 - State-Aware Gating & Dynamic Tool Dependency Expansion (Priority: P2)

During a multi-step coding session (for example, planning → editing → testing → reviewing), the agent updates its workflow phase, active files, completed capability steps, and remaining context budget via `capability_state`. Subsequent `capability_retrieve` calls automatically filter out capabilities whose preconditions or phase/scope gates are unsatisfied, and expand the returned subgraph with required downstream dependencies (both explicit metadata links like `requires_skills` / `requires_agents` / `depends_on` and learned DTDR co-occurrence transitions from prior tool invocations). When the agent invokes a downstream tool through `capability_invoke`, the server validates all state gates before proxying the call via `McpToolBridge`.

**Why this priority**: Retrieval without state gating and dependency awareness still surfaces premature or destructive tools and misses multi-step prerequisites, reducing function-calling accuracy.

**Independent Test**: Configure capabilities with phase preconditions and dependency edges; transition session state via `capability_state`; verify gated tools are excluded from retrieval, blocked on premature `capability_invoke` with actionable precondition errors, and automatically included once prerequisites complete.

**Acceptance Scenarios**:

1. **Given** a capability with a precondition requiring phase `verify` or prior completion of `run_tests`, **When** the session is in phase `plan` and calls `capability_retrieve` or `capability_invoke`, **Then** the capability is gated out of active results (or marked locked with unmet preconditions) and `capability_invoke` rejects execution with a structured precondition error.
2. **Given** a retrieved skill node that declares `requires_skills`, `requires_agents`, or `depends_on` edges in the graph, **When** `capability_retrieve` runs, **Then** the returned subgraph includes the 1-hop (configurable depth) dependency neighborhood within the requested token budget.
3. **Given** recorded invocation traces where tool `B` reliably follows tool `A` in successful sessions, **When** the session state records that `A` just executed, **Then** `capability_retrieve` boosts `B` via DTDR transition scoring even when `B` shares few lexical tokens with the original prompt.
4. **Given** an allowed `capability_invoke` call targeting a downstream local stdio MCP tool, **When** preconditions and argument schema checks pass, **Then** the server proxies execution through `McpToolBridge`, returns the tool result, and logs a local invocation trace to update transition weights.

---

### User Story 3 - Database-Backed Capability Lifecycle & Live `.agents/` Hot-Sync (Priority: P3)

A developer or team maintains reusable skills, rules, and workflows directly in SQLite (via CLI commands or MCP management operations) without scattering static files across `.agents/` folders, while still allowing local `.agents/` files to hot-sync automatically when edited. Capabilities stored in SQLite support versioning, enable/disable toggles, workspace vs. global scoping, and strict structural safety checks (size limits, file count caps, symlink/dotfile rejection).

**Why this priority**: Database-backed capabilities (inspired by Laravel MCP 1.4.0) enable dynamic policy updates, versioning, and multi-workspace sharing without static file sprawl, while preserving full backward compatibility with `.agents/`.

**Independent Test**: Create, update, version, and disable a database-backed skill via CLI; verify it appears immediately in `capability_retrieve` and `capability_hydrate` without any `.agents/` file on disk; edit a `.agents/` file and verify hot-sync updates the graph within 500ms.

**Acceptance Scenarios**:

1. **Given** a user adds a skill or rule directly to the SQLite capability store via CLI (`buddhi capability add`), **When** an MCP client queries `capability_retrieve`, **Then** the database-backed capability is retrieved and hydrated identically to filesystem-backed `.agents/` assets.
2. **Given** a database-backed capability and a `.agents/` file sharing the same canonical identifier, **When** precedence is resolved, **Then** deterministic precedence rules apply (workspace `.agents/` override vs. DB workspace record vs. global DB record vs. builtin, configurable by policy) and conflicts are surfaced cleanly.
3. **Given** an active `buddhi mcp serve` process monitoring `.agents/` via `AgentsWatcher`, **When** a developer creates, edits, or deletes a `.agents/` skill or rule file, **Then** the capability graph incrementally re-indexes the changed node and its edges within 500ms without restarting the server.
4. **Given** a capability registration or `.agents/` asset containing symlinks, dotfiles, or exceeding safety limits (>16 MiB or >512 attached resource files), **When** ingestion runs, **Then** the unsafe content is rejected with a structured warning and never indexed into the graph.

---

### User Story 4 - `buddhi-cli` `AgentRunner` Integration & Dynamic Protocol Promotion (Priority: P4)

`buddhi-cli`'s own `AgentRunner` replaces eager `.agents/` prompt dumping in `build_system_prompt` with per-turn capability subgraph retrieval bounded by the active context budget (respecting the 70% context-pressure compaction threshold). Additionally, for MCP clients that support `notifications/tools/list_changed`, `buddhi mcp serve` can optionally hot-promote hydrated downstream tools directly into the client's `tools/list`, and expose a loopback-only HTTP/SSE transport on `127.0.0.1` for daemon-attached clients.

**Why this priority**: Completes end-to-end integration inside `buddhi-cli`'s native agent loop and unlocks protocol-native tool promotion for advanced MCP hosts after the core graph, gating, and DB lifecycle are solid.

**Independent Test**: Run `AgentRunner.run_turn` with dynamic capability mode enabled on a workspace with 40+ `.agents/` files; verify system prompt token count stays below the configured cap and context pressure triggers subgraph pruning. Test `notifications/tools/list_changed` emission with a mock MCP client.

**Acceptance Scenarios**:

1. **Given** `buddhi-cli` configured to use capability subgraph mode, **When** `AgentRunner.run_turn` builds context for a user prompt, **Then** it injects only the constant meta-tool definitions and the retrieved Tier-1 subgraph (plus active invariant rules) rather than concatenating all `.agents/` files.
2. **Given** conversation context utilization approaching the 70% `is_context_pressure` threshold, **When** a new turn executes, **Then** `AgentRunner` automatically tightens the subgraph token budget and evicts stale hydrated Tier-2 schemas from inactive phases.
3. **Given** an MCP client that advertises support for dynamic tool list updates and opts into promotion mode, **When** `capability_hydrate` promotes a downstream tool, **Then** the server emits `notifications/tools/list_changed` and serves the promoted tool schema in subsequent `tools/list` responses until evicted or phase-gated.
4. **Given** `buddhi mcp serve --transport http` started locally, **When** a client connects, **Then** the server binds exclusively to `127.0.0.1` with Origin/Host validation and rejects non-loopback requests.

---

### Edge Cases

- **Circular dependencies**: Skill A depends on Skill B which depends on Skill A. Graph traversal MUST track visited node IDs and cap expansion depth (default max depth 2) to prevent infinite loops.
- **Unresponsive or crashing downstream stdio MCP server**: If a downstream server in `mcp_config.json` fails to initialize or times out during schema discovery or `capability_invoke`, ingestion MUST isolate the failure, mark that server's nodes as `unavailable` with diagnostic metadata, and continue serving all healthy capabilities.
- **Missing local embedding model**: If no local ONNX/LiteRT embedding runtime is installed, the retrieval engine MUST fall back seamlessly to deterministic local TF-IDF / character n-gram vectors + SQLite FTS5 BM25 without errors or network requests.
- **Token budget exhaustion**: If a retrieved subgraph + mandatory rules exceeds the caller's `token_budget`, the server MUST always preserve mandatory safety/invariant rules first, then greedily pack highest-wRRF Tier-1 stubs, and report truncation metadata (`omitted_count`, `budget_used`).
- **Stale `.agents/` edits mid-turn**: If a capability is edited on disk between `capability_retrieve` and `capability_hydrate`, `capability_hydrate` MUST serve the latest version and include the updated `version_hash` so the caller detects the refresh.
- **Concurrent SQLite writers**: When `buddhi mcp serve` runs alongside the `buddhi` daemon, all SQLite writes MUST use WAL mode and serialized `BEGIN IMMEDIATE` transactions with busy timeouts to prevent `SQLITE_BUSY` failures.
- **Path traversal & symlink escape**: Ingestion MUST reject symlinks pointing outside the workspace/agents root and skip dotfiles/hidden credentials when indexing resource directories.
- **Zero-cloud-egress violation attempt**: Remote HTTP/OAuth MCP server entries in `mcp_config.json` MUST remain rejected with warnings (consistent with `load_mcp_config`).

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Unified Capability Graph Schema)**: System MUST store all capability types (`tool`, `skill`, `rule`, `workflow`, `agent_preset`, `mcp_server`) as typed nodes and directed typed edges (`owns`, `requires_skill`, `requires_agent`, `depends_on`, `applies_to_path`, `co_occurs_with`, `gated_by`) in SQLite (`buddhi.db`, WAL mode).
- **FR-002 (Automatic `.agents/` & Downstream MCP Ingestion)**: System MUST ingest skills, rules, agent presets, workflows, and local stdio MCP tool schemas from canonical discovery scopes (`builtin` → `~/.agents/` → workspace hierarchy) and incrementally hot-sync filesystem changes via `AgentsWatcher` within 500ms.
- **FR-003 (Database-Backed Capability CRUD & Versioning)**: System MUST support creating, reading, updating, versioning, scoping (`global` or `workspace`), and enabling/disabling capability records directly in SQLite without requiring `.agents/` files on disk, enforcing structural safety caps (maximum 16 MiB content and 512 attached files per capability; no symlinks or dotfiles).
- **FR-004 (Local-Only Hybrid Retrieval with wRRF)**: System MUST execute 100% local zero-egress retrieval combining SQLite FTS5 (BM25) and local vector similarity (Intent–Schema Overlap via local embedding provider with deterministic local TF-IDF/n-gram fallback), fused using type-weighted Reciprocal Rank Fusion (**wRRF**) across node types.
- **FR-005 (Bipartite Parent & Ownership Traversal)**: System MUST traverse ownership edges (`tool` → `mcp_server`, `tool`/`skill` → `agent_preset` / `workflow`) during retrieval so fine-grained tool matches surface their governing context and rules (Agent-as-a-Graph).
- **FR-006 (Dynamic Tool Dependency Expansion — DTDR)**: System MUST condition retrieval on both the current query and active session execution history, expanding explicit dependency edges and learned co-occurrence transitions from local invocation traces.
- **FR-007 (State-Aware Gating Engine)**: System MUST evaluate gating predicates (workflow phase, active file globs, required prior capability completions, access scope, and trust/approval flags) before returning active capabilities in `capability_retrieve` and before executing any call in `capability_invoke`.
- **FR-008 (Two-Phase Lazy Schema Loading)**: System MUST separate capability payloads into **Tier-1 compressed stubs** (ID, type, 1-line summary, parent, gate status, estimated token cost) returned by `capability_retrieve`, and **Tier-2 full payloads** (complete JSON schema, markdown instructions, examples, version hash) returned only on demand via `capability_hydrate`.
- **FR-009 (Constant Meta-Tool MCP Server Surface)**: System MUST expose a local MCP server (`buddhi mcp serve`) over stdio (default) and optional loopback-only HTTP/SSE (`127.0.0.1`) with a constant meta-tool surface: `capability_retrieve`, `capability_hydrate`, `capability_invoke`, and `capability_state`.
- **FR-010 (Gated Tool Execution Proxy)**: System MUST proxy validated `capability_invoke` requests to downstream local stdio MCP servers via `McpToolBridge`, validate arguments against the current schema, enforce state gates, and record execution traces (latency, success/failure, predecessor tool) locally.
- **FR-011 (Optional `tools/list_changed` Promotion)**: System MUST support an opt-in mode where hydrating a downstream tool emits `notifications/tools/list_changed` and temporarily promotes that tool's full schema into `tools/list`, with automatic eviction on phase change or budget pressure.
- **FR-012 (Token-Budgeted Subgraph Assembly)**: System MUST enforce caller-specified `token_budget` limits using deterministic token estimation, prioritizing mandatory invariant rules, then gated high-wRRF nodes and their required dependencies, and returning explicit budget/truncation telemetry.
- **FR-013 (`AgentRunner` Integration)**: System MUST provide a configuration mode in `buddhi-cli` where `AgentRunner` retrieves per-turn capability subgraphs instead of eagerly concatenating all `.agents/` files into `build_system_prompt`, adapting budget limits under `is_context_pressure` (70% threshold).
- **FR-014 (CLI Management & Diagnostics)**: System MUST provide CLI commands (`buddhi mcp serve`, `buddhi capability list|add|update|disable|sync|inspect|explain-retrieval`) for inspecting the capability graph, managing DB-backed capabilities, and debugging retrieval/gating scores.
- **FR-015 (Zero Cloud Egress & Security Isolation)**: System MUST perform zero outbound network calls for indexing, embeddings, retrieval, or proxying, and MUST preserve sanitized subprocess environments and destructive-action guardrails when proxying downstream tools.

### Key Entities

- **CapabilityNode**: Unified record representing any retrievable capability (`id`, `kind` ∈ {`tool`, `skill`, `rule`, `workflow`, `agent_preset`, `mcp_server`}, `name`, `scope`, `source` ∈ {`filesystem`, `database`, `mcp_introspection`, `builtin`}, `summary_tier1`, `payload_tier2`, `schema_json`, `gate_policy`, `token_cost_tier1`, `token_cost_tier2`, `version_hash`, `enabled`, `status`).
- **CapabilityEdge**: Directed relationship between two `CapabilityNode` records (`source_id`, `target_id`, `relation` ∈ {`owns`, `requires_skill`, `requires_agent`, `depends_on`, `applies_to_path`, `co_occurs_with`, `gated_by`}, `weight`, `origin` ∈ {`explicit`, `learned`}).
- **CapabilityEmbedding**: Local vector representation and FTS5 index row linked to a `CapabilityNode` (`node_id`, `provider`, `vector_blob`, `updated_at`).
- **SessionState**: Per-session workflow context tracked by `capability_state` (`session_id`, `workspace`, `phase`, `active_files`, `completed_capabilities`, `hydrated_ids`, `token_budget`, `updated_at`).
- **InvocationTrace**: Local telemetry record of a `capability_invoke` or `capability_hydrate` event (`trace_id`, `session_id`, `prev_capability_id`, `capability_id`, `phase`, `outcome`, `latency_ms`, `created_at`) used to compute DTDR transition weights.
- **RetrievalSubgraph**: Structured response returned by `capability_retrieve` containing `nodes` (Tier-1 stubs + scores + gate reasons), `edges` (active dependencies/ownership), `mandatory_rules`, `budget_used`, and `omitted_count`.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Context Token Reduction)**: Per-turn capability/tool schema overhead drops by **≥85%** (target ≥90% on catalogs with 50+ tools/skills) compared to eager `.agents/` + full MCP schema injection, with the constant meta-tool baseline staying under **1,000 tokens**.
- **SC-002 (Retrieval Latency)**: End-to-end `capability_retrieve` latency (hybrid FTS5 + local vector wRRF + 1-hop dependency expansion + state gating) completes in **<100ms at p95** on a local graph of 500 capability nodes and 2,000 edges.
- **SC-003 (State-Gating Enforcement)**: **100%** of `capability_invoke` calls whose preconditions, phase constraints, or safety caps are unsatisfied are rejected with structured diagnostic errors before reaching downstream MCP processes.
- **SC-004 (Multi-Step Dependency Recall)**: On multi-step benchmark tasks requiring chained skills/tools, dynamic subgraph retrieval (with explicit + DTDR edges) achieves **≥95% recall@5** of required next-step capabilities while keeping irrelevant tool injection below 10%.
- **SC-005 (Live Sync Freshness)**: Edits to `.agents/` files or database-backed capabilities are reflected in subsequent `capability_retrieve` queries within **<500ms** without restarting `buddhi mcp serve`.
- **SC-006 (Cross-Agent Interoperability & Zero Egress)**: Both `buddhi-cli` (`AgentRunner`) and an external standard MCP stdio client (such as Google Antigravity) complete full retrieve → hydrate → invoke workflows with **zero outbound network connections** verified during test execution.

---

## Assumptions

- **Packaging**: The MCP server ships inside `buddhi-cli` (`buddhi mcp serve`) and shares the existing SQLite WAL `DatabaseManager` (`buddhi.db`) and `McpToolBridge` rather than introducing a separate daemon or external database.
- **Transport**: Local `stdio` is the primary transport for universal compatibility with `buddhi-cli`, Google Antigravity, and other MCP hosts; optional HTTP/SSE binds strictly to `127.0.0.1`.
- **UI Scope**: WebUI and TUI visualizers for the capability graph (e.g., `InspectorModal` or Angular panels) are out of scope for v1; CLI inspection commands (`buddhi capability inspect` / `explain-retrieval`) provide full observability.
- **Local-Only Execution**: All indexing, embeddings, retrieval, and tool proxying operate offline with zero cloud API dependencies, matching `buddhi-cli`'s core architecture contract.
- **Backward Compatibility**: Existing `.agents/` directory layouts remain fully supported and auto-ingested; teams can adopt database-backed capabilities incrementally.
