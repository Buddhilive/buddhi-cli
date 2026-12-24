# Feature Specification: Unified Capability Subgraph Retrieval & State Gating MCP Server (v2.0.0)

**Feature Branch**: `001-unified-capability-subgraph`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "The version 2.0.0 of this project BuddhiAI CLI is planned to use a Unified Capability Subgraph Retrieval & State Gating as an MCP server that will be connected to any coding agent like Google Antigravity especially. Port current agent skills, rules, workflows, subagents etc in .agents folder to this subgraph retrieval method, ensuring token budget save while keeping the flow intact. Inspired by Tool RAG (arXiv:2305.15334), Agent-as-a-Graph (arXiv:2511.18194v1), Dynamic Tool Dependency Retrieval (arXiv:2512.17052v4), Tool Attention (arXiv:2604.21816v1), and Database-Backed MCP Skills (Laravel MCP 1.4.0). Keep SDD skills in .agents if needed so SDD does not break. buddhi init initializes a global skill graph in <user_folder>/.buddhi and migrates/removes old skills when run in an old initialized repo. Rebuild v2.0.0 as a lean capability-graph + SDD + code-graph MCP server only, dropping v1.1.0 extras like Pelican OKF docgen or RTK/a11y scripts."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Two-Phase Lazy Capability Subgraph Retrieval via MCP (Priority: P1)

A developer connects any MCP-compatible coding agent (such as Google Antigravity, Claude Code, or Cursor) to the Buddhi v2.0.0 MCP server. Instead of loading dozens of static markdown skills, rules, workflows, and subagent playbooks from `.agents/` into every turn's prompt, the agent queries the capability graph in two phases: first retrieving compact, ranked summaries for the current task intent, and then loading full instructions, schemas, and attached reference files only for the selected capability subgraph within an explicit token budget.

**Why this priority**: This is the core MVP of Buddhi v2.0.0. It directly eliminates the "MCP/Tools & `.agents/` Context Tax" while keeping all agent capabilities discoverable and usable across any MCP client.

**Independent Test**: Seed the global capability graph with the migrated `v1.1.0` catalog (skills, rules, workflows, subagent playbooks, tools). Connect an MCP client, run a Phase 1 discovery query for a specific task (for example, "review code and check architecture trade-offs"), verify that only compact summaries are returned within budget, then run a Phase 2 load on the top match and verify that the full body plus its transitive `requires_skill` / `applies_rule` dependencies are returned accurately.

**Acceptance Scenarios**:

1. **Given** a populated global capability graph containing heterogeneous nodes (`skill`, `rule`, `workflow`, `agent`, `tool`, `template`), **When** an agent invokes the Phase 1 capability discovery tool with a natural-language task intent, **Then** the server ranks candidate capabilities using joint retrieval and type-specific Weighted Reciprocal Rank Fusion (wRRF) and returns only compact metadata summaries (identifier, type, one-line summary, relevance score, dependency hints, and estimated token cost) without full markdown bodies.
2. **Given** one or more capability identifiers selected from Phase 1, **When** an agent invokes the Phase 2 subgraph loader with an optional traversal depth and token budget, **Then** the server traverses typed dependency edges (`requires_skill`, `requires_agent`, `applies_rule`, `belongs_to_workflow`) and returns the full instruction bodies and embedded reference metadata for the resolved subgraph, truncating or prioritizing lower-priority optional nodes if the token budget would be exceeded.
3. **Given** an MCP client that supports MCP Resources, **When** the client lists or reads database-backed capability URIs (for example, `buddhi://capabilities/index` or `buddhi://capability/<type>/<name>`), **Then** the server dynamically renders the capability's frontmatter, body, and embedded reference files directly from the database without reading static `.agents/` skill files from disk.

---

### User Story 2 - State-Aware Gating & Dynamic Tool Dependency Retrieval (Priority: P2)

As a coding agent progresses through a multi-step engineering task (such as moving from specification to planning, implementation, verification, and review, or switching from backend Python files to frontend UI files), the Buddhi MCP server dynamically gates and re-ranks capabilities based on the active execution state, workflow phase, touched file patterns, and already-loaded capabilities.

**Why this priority**: Static top-$k$ retrieval over the initial prompt misses downstream dependencies and surfaces out-of-phase instructions that waste tokens or confuse the agent. State gating (Tool Attention) and execution-conditioned dependency retrieval (DTDR) preserve workflow integrity with minimal context.

**Independent Test**: Set the active session state to an implementation phase touching frontend files, query the capability graph, and confirm that implementation/UI-scoped capabilities pass the state gate while planning-only or unrelated-domain capabilities are gated out with explicit gate reasons. Then advance the state to review/verification and confirm that the next-step dependent capabilities surface automatically.

**Acceptance Scenarios**:

1. **Given** capabilities annotated with state preconditions (such as required SDD phase, active file glob patterns, or prerequisite capabilities), **When** an agent queries the capability graph with its current execution state, **Then** the server evaluates the state-gating function before returning results, excluding ineligible capabilities or marking them gated with a concise precondition reason.
2. **Given** an active multi-step workflow where capability A has already been loaded and has outgoing dependency or transition edges to capabilities B and C, **When** the agent reports a state transition or issues a follow-up discovery query, **Then** the server conditions ranking on both the query intent and the unfolding execution history so next-step dependent capabilities rank ahead of unrelated nodes.
3. **Given** a capability that declares mandatory dependencies (such as a skill requiring a specific rule or specialist playbook), **When** the capability passes state gating and is loaded in Phase 2, **Then** its mandatory dependencies are automatically included in the returned subgraph while optional dependencies are surfaced as compact hints unless requested.

---

### User Story 3 - Global Graph Initialization & Legacy `.agents/` Repo Migration via `buddhi init` (Priority: P3)

A developer runs `buddhi init` in either a brand-new repository or an existing repository previously initialized with Buddhi `v1.1.0`. The command initializes or updates the global capability graph under `<user_home>/.buddhi/`, configures a minimal SDD-safe `.agents/` bootstrap in the repository, and cleanly migrates and removes legacy non-SDD skills, rules, workflows, and subagent files from `.agents/` so the agent no longer pays the static context cost.

**Why this priority**: Smooth onboarding and safe migration from `v1.1.0` are essential so existing users immediately gain token savings without losing custom skills or breaking native slash-command SDD workflows in Google Antigravity and other IDEs.

**Independent Test**: Create a fixture repository populated with a full `v1.1.0` `.agents/` directory plus one custom user-authored skill and one modified rule. Run `buddhi init`, then verify: (1) `<user_home>/.buddhi/` contains the seeded stock capabilities plus the imported custom skill and modified rule; (2) `.agents/` retains only SDD slash-command skills, hooks, `mcp_config.json`, repo memory, SDD templates, and the minimal bootstrap rule; (3) all migrated non-SDD files are removed from `.agents/`; and (4) SDD commands (`buddhi sdd create`) continue to function normally.

**Acceptance Scenarios**:

1. **Given** a machine where `<user_home>/.buddhi/` does not yet exist, **When** a developer runs `buddhi init` in a repository, **Then** the CLI creates the global capability graph database under `<user_home>/.buddhi/`, seeds it with the built-in Buddhi v2.0.0 catalog (skills, rules, workflows, subagent playbooks), generates the repo code graph under `<repo>/.buddhi/graphs/`, and writes only the minimal local bootstrap into `<repo>/.agents/`.
2. **Given** a repository previously initialized with Buddhi `v1.1.0` containing 50 skills, 7 rules, and 10 subagents under `.agents/`, **When** a developer runs `buddhi init`, **Then** the CLI imports any custom or user-modified non-SDD capabilities into the global `~/.buddhi/` graph (tagged with provenance and scope), removes all migrated non-SDD skills, rules, and subagent files from `.agents/`, preserves the SDD slash-command skills (`specify`, `spec-plan`, `spec-tasks`, `implement`, `verify`, `review`, `close-spec`, `handoff-spec`), hooks, `mcp_config.json`, repo `memory/`, and SDD `templates/`, and writes a concise bootstrap rule pointing the agent to the Buddhi MCP server.
3. **Given** a developer wants to inspect changes before modifying an existing repository, **When** they run `buddhi init --dry-run`, **Then** the CLI prints the exact list of capabilities that would be imported into `~/.buddhi/` and the exact `.agents/` files that would be kept or removed, without modifying disk state.
4. **Given** `buddhi init` is run multiple times in the same repository, **When** subsequent runs execute, **Then** initialization and global graph seeding are idempotent and do not duplicate nodes, overwrite user-customized capabilities, or corrupt `.agents/mcp_config.json`.

---

### User Story 4 - Hybrid Local Retrieval with Optional LiteRT-LM CLI Embeddings (Priority: P4)

A developer runs Buddhi v2.0.0 out of the box with zero external API keys or heavy ML dependencies, relying on fast local full-text search (SQLite FTS5 BM25), graph topology, and state gating. When the developer also has Google's LiteRT-LM CLI installed locally, Buddhi automatically (or via configuration) enables local semantic embedding generation to compute Intent–Schema Overlap (ISO) vector scores and fuse them with lexical and graph signals via wRRF.

**Why this priority**: Keeping zero-dependency FTS5 + graph traversal as the baseline guarantees fast, universal installation, while optional LiteRT-LM CLI embeddings unlock semantic Intent–Schema Overlap matching for paraphrased or cross-vocabulary queries without cloud dependencies.

**Independent Test**: Run identical natural-language queries (including synonym/paraphrase queries that share few exact keywords with skill names) in two modes: (1) without LiteRT-LM CLI available, verifying graceful zero-error fallback to FTS5 BM25 + wRRF + graph traversal; and (2) with LiteRT-LM CLI enabled/mocked, verifying that vector embeddings are cached in the capability DB, ISO cosine similarity scores are computed, and hybrid wRRF improves recall on semantic queries.

**Acceptance Scenarios**:

1. **Given** a machine without LiteRT-LM CLI installed, **When** the capability graph is seeded and queried, **Then** retrieval operates completely locally using SQLite FTS5 (BM25), node-type wRRF, dependency graph traversal, and state gating with zero startup errors or network calls.
2. **Given** a machine with LiteRT-LM CLI installed and embedding mode enabled, **When** capabilities are indexed or updated, **Then** Buddhi computes and caches local embeddings per capability content hash in the global database and fuses Intent–Schema Overlap (ISO) vector rankings with FTS5 lexical rankings via wRRF at query time.
3. **Given** LiteRT-LM CLI is configured but temporarily unavailable or times out during a query, **When** an agent invokes capability discovery, **Then** the server fails open to the FTS5 + graph baseline within the latency budget and records a non-fatal diagnostic note rather than failing the MCP tool call.

---

### User Story 5 - Dynamic Capability Authoring, Lifecycle Management & Lean Core MCP Tools (Priority: P5)

A developer or coding agent adds, updates, or stages custom project/global skills, rules, or workflows directly into the capability graph (via MCP mutation tool or `buddhi capabilities` CLI) while using the lean v2.0.0 code-graph and memory MCP tools (`buddhi_graph`, `buddhi_search`, `buddhi_read`, `buddhi_memory`) from the same single MCP server connection.

**Why this priority**: Agents learn repo-specific procedures over time and developers author custom playbooks. Supporting safe database-backed mutations with explicit size/file bounds—alongside the lean code-graph and memory tools—keeps the entire v2.0.0 workflow unified in one lightweight server.

**Independent Test**: Upsert a new custom skill with one attached reference file via the MCP mutation tool (and via CLI), verify size/file safety limits reject oversized payloads, query it immediately via Phase 1/Phase 2 retrieval, and verify that `buddhi_graph`, `buddhi_search`, `buddhi_read`, and `buddhi_memory` work on the repo without any dropped `v1.1.0` dependencies (no Pelican, no RTK, no a11y/contrast scripts).

**Acceptance Scenarios**:

1. **Given** a connected coding agent or CLI user, **When** they upsert or stage a new skill, rule, workflow, or subagent playbook (with optional embedded reference files and dependency edges), **Then** the system validates the metadata schema and safety bounds (maximum files and byte size per capability), persists it in the capability graph, updates its search index, and makes it immediately discoverable on the next query.
2. **Given** a mutation payload that exceeds safety limits (for example, exceeding maximum embedded files or total byte size) or creates a cyclic mandatory dependency, **When** submitted via MCP or CLI, **Then** the system rejects the mutation with a structured validation error and leaves the existing graph state unchanged.
3. **Given** a repository with a generated code graph and OKF memory, **When** an agent connects to `buddhi-mcp`, **Then** the server exposes the lean v2.0.0 tool set (capability discovery, subgraph loading, state gating, capability upsert, plus `buddhi_graph`, `buddhi_search`, `buddhi_read`, and `buddhi_memory`) without registering removed `v1.1.0` tools (`check_contrast`, `verify_a11y`) or requiring dropped dependencies.

---

### Edge Cases

- **Cyclic or Deep Dependency Graphs**: When capability edges form a cycle (`A -> B -> A`) or exceed the configured traversal depth, Phase 2 subgraph loading MUST terminate cleanly using visited-set tracking and depth bounds without infinite recursion.
- **Tight Token Budgets**: When the requested token budget is smaller than a single matched capability's full body, Phase 2 MUST return the highest-priority capability's header/summary plus a clear budget-exceeded notice (or explicit truncation indicator) rather than silently dropping all results or exceeding the budget unboundedly.
- **Global vs. Repo-Scoped Collisions**: When two repositories define custom skills with the same name (for example, `deploy`), the capability graph MUST isolate repo-scoped capabilities by repository identifier while allowing global capabilities to serve as defaults, with repo-scoped overrides taking precedence when queried from that repository.
- **Partial or Corrupted Legacy `.agents/` Directory**: When `buddhi init` runs on a repo with malformed frontmatter in a custom `.agents/skills/*/SKILL.md` file, migration MUST warn the user, preserve the unreadable file on disk (do not delete unmigrated content), and continue migrating valid capabilities.
- **Concurrent Multi-Agent Access**: When multiple coding agent sessions (for example, two IDE windows) query `~/.buddhi/capabilities.db` simultaneously, the database MUST handle concurrent reads and occasional writes safely without lock failures or corruption.
- **Offline / No LiteRT-LM Environment**: When LiteRT-LM CLI is absent, misconfigured, or offline, all capability indexing, discovery, gating, and loading MUST succeed deterministically via FTS5 + graph topology.
- **SDD Workflow Preservation**: When all non-SDD capabilities are migrated out of `.agents/`, invoking `/specify`, `/spec-plan`, `/spec-tasks`, `/implement`, `/verify`, `/review`, or `/close-spec` in Google Antigravity MUST still trigger natively from `.agents/skills/` and resolve any specialist playbooks or rules dynamically from the Buddhi MCP server.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Global Capability Graph Store)**: The system MUST persist capabilities (skills, rules, workflows, subagent playbooks, tools, templates) and their typed relationships in a local relational/graph database under `<user_home>/.buddhi/` (configurable via CLI flag or environment variable for testing/isolation).
- **FR-002 (Heterogeneous Graph Schema)**: The capability graph MUST model typed nodes (`skill`, `rule`, `workflow`, `agent`, `tool`, `template`) and typed directed edges (`requires_skill`, `requires_agent`, `optional_skill`, `applies_rule`, `belongs_to_workflow`, `invokes_tool`, `transitions_to`, `supersedes`), along with scope (`global` or `repo:<id>`), version, content hash, and embedded reference attachments.
- **FR-003 (Two-Phase Lazy Retrieval — Phase 1 Discovery)**: The MCP server MUST expose a Phase 1 discovery tool that accepts a task intent, optional execution state, optional node-type filters, and result/token limits, returning compact capability summaries (id, type, title, one-line summary, fused relevance score, dependency hints, estimated tokens, gate status) without full bodies.
- **FR-004 (Weighted Reciprocal Rank Fusion & Graph Scoring)**: Phase 1 ranking MUST combine retrieval signals using type-specific Weighted Reciprocal Rank Fusion (wRRF) across lexical full-text search (SQLite FTS5 BM25), optional semantic Intent–Schema Overlap (ISO) vector similarity, and graph neighborhood/dependency signals.
- **FR-005 (Two-Phase Lazy Retrieval — Phase 2 Subgraph Loading)**: The MCP server MUST expose a Phase 2 loader tool that accepts selected capability IDs, optional max traversal depth, and a token budget, returning full instruction bodies, metadata, and embedded reference listings/contents for the selected nodes and their resolved mandatory dependency subgraph.
- **FR-006 (State-Aware Gating)**: The system MUST evaluate state preconditions on capabilities (including workflow/SDD phase, active file glob/domain patterns, scope match, and prerequisite capabilities) during retrieval and loading, filtering out ineligible capabilities and optionally reporting gate reasons for transparency.
- **FR-007 (Dynamic Tool Dependency Retrieval — DTDR)**: The MCP server MUST track or accept unfolding execution context (current phase, active files, previously loaded capabilities, recent tool outcomes) and boost/surface next-step dependent capabilities along workflow and dependency edges as execution progresses.
- **FR-008 (Database-Backed MCP Resources)**: The MCP server MUST expose database-backed capabilities and their embedded reference files as dynamic MCP Resources with on-the-fly frontmatter/metadata rendering, subject to explicit per-capability safety limits (maximum embedded file count and maximum total byte size).
- **FR-009 (Optional LiteRT-LM CLI Embedding Provider)**: The system MUST support a pluggable local embedding provider backed by Google's LiteRT-LM CLI when installed and enabled, caching computed embeddings by capability content hash and failing open seamlessly to the zero-dependency FTS5 + graph baseline when unavailable.
- **FR-010 (Capability Authoring & Staging)**: The system MUST allow users (via CLI) and agents (via MCP mutation tool) to create, update, or stage capabilities and reference attachments with schema validation, cycle checks on mandatory edges, and safety-bound enforcement.
- **FR-011 (`buddhi init` Global Initialization & Minimal `.agents/` Bootstrap)**: `buddhi init` MUST initialize/update `<user_home>/.buddhi/` with the stock capability catalog, build the repository code graph under `<repo>/.buddhi/graphs/`, and write only the minimal local bootstrap into `<repo>/.agents/`: SDD slash-command skills (`specify`, `spec-plan`, `spec-tasks`, `implement`, `verify`, `review`, `close-spec`, `handoff-spec`), lean hooks (`hooks.json`, `hooks/`), `mcp_config.json`, repo `memory/`, SDD `templates/`, and a concise bootstrap rule instructing the agent to use the Buddhi MCP server.
- **FR-012 (Safe Legacy `v1.1.0` `.agents/` Migration)**: When `buddhi init` detects a legacy `.agents/` layout, it MUST import custom or modified non-SDD skills, rules, workflows, and subagent playbooks into the global capability graph (preserving provenance and repo scope), remove migrated non-SDD files from `.agents/`, leave SDD skills and unreadable/malformed files untouched on disk, and support `--dry-run` preview mode.
- **FR-013 (Lean v2.0.0 Scope & Core Tools)**: Buddhi v2.0.0 MUST retain core code-graph generation (`buddhi generate`), SDD CLI helpers (`buddhi sdd`), and lean MCP tools (`buddhi_graph`, `buddhi_search`, `buddhi_read`, `buddhi_memory`), and MUST drop `v1.1.0` non-core extras (Pelican OKF static-site docgen, RTK shell filter scripts, and standalone a11y/contrast scripts and MCP tools).
- **FR-014 (Multi-Agent Compatibility)**: The MCP server MUST communicate over standard MCP StdIO transport with deterministic JSON/structured outputs so Google Antigravity, Claude Code, Cursor, and other MCP-compatible coding agents can connect without host-specific hacks.

### Key Entities

- **CapabilityNode**: A unified record representing a `skill`, `rule`, `workflow`, `agent` (subagent playbook), `tool`, or `template`. Key attributes: unique ID, name, type, scope (`global` or `repo:<id>`), compact summary, full body content, metadata/frontmatter, state-gating preconditions (phases, file globs, prerequisites), content hash, estimated token count, origin (`builtin`, `migrated`, `user`, `agent-staged`), and timestamps.
- **CapabilityEdge**: A typed directed relationship between two `CapabilityNode` records. Key attributes: source ID, target ID, relation type (`requires_skill`, `requires_agent`, `optional_skill`, `applies_rule`, `belongs_to_workflow`, `invokes_tool`, `transitions_to`, `supersedes`), weight, and optional condition.
- **CapabilityResource**: An embedded reference file (such as a checklist, schema, or guide) attached to a `CapabilityNode`, stored in the database with relative path, MIME type, byte size, content hash, and body content.
- **CapabilityEmbedding**: Cached vector representation linked to a `CapabilityNode` and its `content_hash`, along with provider/model identifier, enabling fast ISO similarity scoring without recomputation.
- **ExecutionState**: Session-scoped or request-scoped state snapshot capturing active repository ID, current workflow/SDD phase, active file paths/domains, and ordered history of loaded capability IDs for state gating and DTDR.
- **MigrationReport**: Structured record produced by `buddhi init` (and `--dry-run`) detailing imported capabilities, skipped/malformed files, preserved SDD files, and removed legacy `.agents/` paths.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Static Context Token Reduction)**: Migrating a standard `v1.1.0` repository to v2.0.0 reduces the static prompt/discovery token footprint loaded from `.agents/` at session start by at least **75%** compared to `v1.1.0` (where 50 skills, 7 rules, and 10 subagents reside on disk).
- **SC-002 (Per-Turn Retrieval Efficiency)**: Two-phase lazy retrieval (Phase 1 summary discovery + Phase 2 subgraph loading) delivers task-relevant capabilities using at least **70% fewer tokens** per turn than injecting the full capability catalog, while strictly honoring caller-specified token budgets.
- **SC-003 (Retrieval & Dependency Accuracy)**: On a representative benchmark suite of at least 20 multi-step coding tasks spanning the migrated `v1.1.0` catalog, Phase 1 + Phase 2 retrieval achieves **>= 90% Recall@5** for primary target capabilities and **100% inclusion** of declared mandatory dependencies (`requires_skill`, `applies_rule`) when budget permits.
- **SC-004 (State-Gating Precision)**: Capabilities with unsatisfied workflow-phase or file-domain preconditions are excluded with **0% false pass-through** when strict gating is active.
- **SC-005 (Local Latency)**: Phase 1 discovery and Phase 2 subgraph loading over a 100+ node capability graph complete in **under 150 ms** (p95) in zero-dependency FTS5 + graph mode on standard developer hardware.
- **SC-006 (Zero-Breakage SDD & Safe Migration)**: Running `buddhi init` on a `v1.1.0` repository preserves **100%** of SDD slash-command workflows and **100%** of user-authored custom capabilities (zero silent data loss), and re-running `buddhi init` is completely idempotent.
- **SC-007 (Lean Footprint)**: The v2.0.0 package installs without Pelican, RTK, or a11y/contrast dependencies and passes all unit, integration, and MCP protocol tests cleanly.

## Assumptions

- Target users are developers running local MCP-capable coding agents (primarily Google Antigravity, plus Claude Code, Cursor, and similar clients) on Windows, macOS, and Linux with Python 3.12+.
- Google Antigravity and similar host IDEs require slash-command entrypoints (SDD skills), hooks, and `mcp_config.json` to remain on disk in `.agents/` for native IDE discovery, while all other skills, rules, workflows, and specialist playbooks can be served dynamically via MCP.
- The `v1.1.0` git tag serves as the authoritative reference for stock skills, rules, subagents, code-graph extraction, and SDD helpers; previous exploratory commits on the `v2` branch are intentionally ignored.
- LiteRT-LM CLI (`https://developers.google.com/edge/litert-lm/cli`) is an optional external local binary that users may or may not have installed; v2.0.0 must never require network access or cloud API keys to function.
- Token counts for budget enforcement can be estimated deterministically using a fast local heuristic (e.g., character/word-based approximation) without requiring external tokenizer downloads.
