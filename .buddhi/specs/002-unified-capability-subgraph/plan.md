# Implementation Plan: Unified Capability Subgraph Retrieval & State Gating MCP Server

**Branch**: `002-unified-capability-subgraph` | **Date**: 2026-12-22 | **Spec**: [spec.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/002-unified-capability-subgraph/spec.md)

**Input**: Feature specification from `.buddhi/specs/002-unified-capability-subgraph/spec.md`

---

## Summary

Replace eager `.agents/` and downstream MCP tool schema dumping with a **Unified Capability Graph** stored in `buddhi.db` (SQLite WAL + FTS5) and exposed via a local-only MCP server (`buddhi mcp serve`). The server exposes a constant 4-tool surface (`capability_retrieve`, `capability_hydrate`, `capability_invoke`, `capability_state` — <1,000 tokens total) built on `buddhi-cli`'s existing zero-dependency JSON-RPC 2.0 `RpcDispatcher` and `serve_stdio` stack, plus optional loopback HTTP/SSE (`127.0.0.1`) and opt-in `notifications/tools/list_changed` tool promotion.

Retrieval synthesizes five mechanisms: **Tool RAG** (test-time versioned schema hydration), **Agent-as-a-Graph** (bipartite capability graph + type-weighted wRRF + ownership parent traversal), **DTDR** (execution-conditioned explicit + learned `co_occurs_with` dependency expansion), **Tool Attention** (ISO scoring, fail-closed state gating, Two-Phase Lazy Schema Loading), and **Database-Backed MCP Skills** (live SQLite CRUD/versioning alongside `<500ms` `AgentsWatcher` hot-sync with 16 MiB / 512-file / symlink safety enforcement).

---

## Technical Context

**Language/Version**: Python 3.12+ (`uv`, `pydantic>=2.9`, `typer>=0.12`, `fastapi>=0.115`, `uvicorn>=0.32`, `pyyaml>=6.0.2`)

**Primary Dependencies**: Zero new PyPI dependencies. Uses stdlib `sqlite3` (SQLite 3.50.4 with FTS5, `STRICT`, `json_valid()`), `array('f')`, `hashlib`, `asyncio`, and existing `RpcDispatcher` / `serve_stdio` / `DatabaseManager` / `McpToolBridge` / `AuthManager`.

**Storage**: Existing `buddhi.db` (SQLite WAL mode, serialized `write_tx()` with `BEGIN IMMEDIATE`, bounded `read_conn()` pool, checksum-verified migration `0002_capability_graph.sql`).

**Testing**: `pytest` + `pytest-asyncio` (unit, contract, integration, and `@pytest.mark.benchmark` suites), `ruff check src tests`, `mypy src`.

**Target Platform**: Cross-platform local workstation (Windows, macOS, Linux) — local stdio MCP clients (`buddhi-cli`, Google Antigravity, Claude Code) and loopback-only HTTP/SSE (`127.0.0.1`).

**Project Type**: Local CLI + MCP server + agent runtime library inside `buddhi-cli`.

**Performance Goals**:
- Per-turn token overhead reduction ≥85% (constant meta-tools <1,000 tokens).
- `capability_retrieve` p95 latency <100ms over 500 nodes / 2,000 edges (DB I/O budget <15ms).
- `.agents/` incremental hot-sync <500ms.
- Multi-step dependency recall@5 ≥95% with <10% irrelevant tool injection.

**Constraints**:
- Strict zero cloud egress (no remote HTTP/OAuth MCP servers, no remote embedding downloads).
- Backward compatibility with existing `buddhi-mcp` entrypoint and `.agents/` discovery layouts.
- WebUI/TUI visualizers are out of scope for v1 (no frontend or A11Y surface changes).

**Scale/Scope**: 50–2,000 local capability nodes, 2,000–10,000 edges, single-user local workstation with concurrent daemon + MCP server SQLite WAL access.

---

## AGENTS.md Compliance Check

*GATE: Passed before design; re-verified after specialist review.*

- [x] **Project build & test commands adhered to**: Uses `uv run pytest`, `uv run ruff check src tests`, `uv run mypy src`.
- [x] **Architectural constraints respected**: Loopback-only (`127.0.0.1`), canonical `.agents/` discovery preserved, zero cloud egress, zero `deepcode` commands or `temp/deepcode` imports.
- [x] **No unapproved external dependencies introduced**: Zero new packages added to `pyproject.toml`.
- [x] **UI/A11Y scope verified**: Backend/CLI/MCP only; no `web-ui/` or `desktop/` changes in v1.

---

## System Design & Architectural Trade-Offs

### Decision 1: Zero-Dependency Local Retrieval & MCP Stack vs. External SDK / ML Packages
- **Alternative A (Chosen)**: Extend `buddhi-cli`'s existing `RpcDispatcher` + `serve_stdio` + `fastapi` for MCP transport; implement pure-Python TF-IDF / character n-gram cosine similarity + SQLite FTS5 BM25 behind a pluggable `EmbeddingProvider` `Protocol`.
  - *Gains*: Zero install bloat, deterministic offline execution, <15ms scoring over 500 nodes, clean seam to attach a future local ONNX/LiteRT `EmbeddingProvider`.
  - *Costs*: Slightly lower semantic recall on zero-lexical-overlap paraphrases until an optional local dense embedding provider is plugged in (mitigated by char n-grams + DTDR co-occurrence transitions + FTS5).
- **Alternative B (Rejected)**: Add `mcp` SDK + `onnxruntime`/`sqlite-vec`.
  - *Rejected because*: Introduces heavy native wheel/platform friction (especially Windows) and duplicates JSON-RPC stdio framing already maintained in `src/buddhi/app_server/stdio.py`.

### Decision 2: Explicit Repository-Managed FTS5 Sync in `buddhi.db` vs. SQLite Triggers / Separate DB
- **Alternative A (Chosen)**: Single migration `0002_capability_graph.sql` in `buddhi.db` with explicit `capability_fts` synchronization inside `CapabilityRepository` under `db.write_tx()`.
  - *Gains*: Works natively with `DatabaseManager._split_sql_statements()` (which splits on line-ending `;` and would break `CREATE TRIGGER ... BEGIN ...; END;`), keeps FTS5 searchable text clean of raw JSON punctuation, and shares WAL/backup lifecycle with `buddhi.db`.
  - *Costs*: All mutations to `capability_nodes` must go through `CapabilityRepository` (enforced by module boundary).
- **Alternative B (Rejected)**: SQLite triggers or a separate `capabilities.db`.
  - *Rejected because*: Triggers break the existing migration splitter; a separate DB splits backup/WAL management and session correlation.

### Three-Lens Evaluation
- **Fewest-Slices (P1 → P4 Vertical Cuts)**:
  1. **P1 (MVP)**: Migration `0002`, `CapabilityRepository`, `TfidfNgramProvider`, `safety.py`, `CapabilityIngestor`, `CapabilityRetriever` (FTS5 + ISO wRRF + parent traversal), `CapabilityGraphService`, and `buddhi mcp serve` over stdio (`capability_retrieve`, `capability_hydrate`).
  2. **P2 (Gating & DTDR)**: `StateGatingEngine`, server-authoritative `capability_state`, gated `capability_invoke` (via `McpToolBridge`), trace recording, and learned `co_occurs_with` DTDR expansion.
  3. **P3 (DB Lifecycle & Hot-Sync)**: DB-backed CRUD/versioning/precedence, `buddhi capability *` CLI, and `AgentsWatcher` incremental path-sync (<500ms).
  4. **P4 (`AgentRunner` & Transport)**: `AgentRunner` dynamic subgraph mode with 70% `is_context_pressure` compaction, opt-in `notifications/tools/list_changed` promotion, and loopback HTTP/SSE (`127.0.0.1`).
- **Risk-First De-Risking**:
  - Cache downstream MCP tool introspection during `sync_workspace()` (never on `capability_retrieve`) with per-server timeouts so crashing servers never stall retrieval.
  - Enforce server-authoritative `SessionState` partitioning so prompt injection cannot forge `completed_capabilities` via `capability_state`.
  - Harden `McpToolBridge` (`_sanitized_env` allowlist + bounded `StreamReader` frame limit) and require SHA-256 trust approval for project `.agents/mcp_config.json` before spawning.
- **Seam-Quality**:
  - Single `CapabilityGraphService` facade consumed by MCP server, `AgentRunner`, and CLI (`explain-retrieval` exercises the exact runtime scorer).
  - Dedicated `src/buddhi/storage/capability_repository.py` avoids bloating `repositories.py` (already 1,188 lines).
  - Backward-compatible `buddhi-mcp` default (`mode="legacy"`) and opt-in `BuddhiConfig.capability_subgraph_mode`.

---

## Database Architecture (`0002_capability_graph.sql`)

All relational tables use SQLite `STRICT` and `CHECK (json_valid(...))`. All writes run inside `db.write_tx()` (`BEGIN IMMEDIATE`); all retrieval reads run lock-free on `db.read_conn()`.

| Table | Purpose & Key Columns |
|---|---|
| `capability_nodes` | `id` (PK), `kind` (`tool\|skill\|rule\|workflow\|agent_preset\|mcp_server`), `name`, `canonical_key`, `scope` (`builtin\|global\|workspace`), `workspace_root`, `source` (`filesystem\|database\|mcp_introspection\|builtin`), `source_uri`, `summary_tier1`, `payload_tier2`, `schema_json`, `gate_policy_json`, `metadata_json`, `token_cost_tier1`, `token_cost_tier2`, `version`, `version_hash`, `enabled`, `status`, `created_at`, `updated_at`. `UNIQUE(canonical_key, scope, workspace_root, source)`. |
| `capability_edges` | `source_id`, `target_id` (FK CASCADE), `relation` (`owns\|requires_skill\|requires_agent\|depends_on\|applies_to_path\|co_occurs_with\|gated_by`), `weight`, `origin` (`explicit\|learned`), `metadata_json`, `updated_at`. `PK(source_id, target_id, relation, origin)` so hot-sync replaces only `explicit` edges and never wipes `learned` DTDR weights. |
| `capability_embeddings` | `node_id` (FK CASCADE), `provider`, `dims`, `encoding` (`sparse_json\|float32_blob`), `vector_blob`, `norm`, `version_hash`, `updated_at`. `PK(node_id, provider)`. |
| `capability_sessions` | `session_id` (PK), `workspace`, `phase`, `active_files_json`, `completed_capabilities_json`, `hydrated_ids_json`, `promoted_ids_json`, `token_budget`, `last_capability_id`, `updated_at`. |
| `capability_invocation_traces` | `trace_id` (PK), `session_id` (FK CASCADE), `event_kind` (`invoke\|hydrate`), `prev_capability_id`, `capability_id`, `phase`, `outcome` (`success\|error\|gated\|timeout`), `latency_ms`, `error_code`, `created_at`. |
| `capability_fts` | FTS5 virtual table `(node_id UNINDEXED, kind UNINDEXED, name, summary_tier1, searchable_terms, tokenize='unicode61 remove_diacritics 2 tokenchars ''_-''')`. |

**Key Indexes**:
- Partial active-scope index: `(workspace_root, scope, kind) WHERE enabled = 1 AND status = 'active'`
- Forward/reverse graph traversal: `(source_id, relation, weight DESC)` and `(target_id, relation)`
- Hot-sync URI lookup: `(source, source_uri) WHERE source_uri IS NOT NULL`
- Trace transition & retention: `(prev_capability_id, capability_id, outcome)` and `(created_at)`

**Precedence Order (deterministic)**:
`workspace/filesystem` > `workspace/database` > `workspace/mcp_introspection` > `global/database` > `global/filesystem` > `builtin`

---

## Security & Isolation Controls

1. **Ingestion Safety (`safety.py`)**:
   - Reject symlinks (`is_symlink()`) and verify `Path(os.path.realpath(path)).is_relative_to(Path(os.path.realpath(root)))` (catches Windows NTFS junctions) during initial scan, DB attachment validation, and `AgentsWatcher` hot-sync.
   - Skip relative dotfile components (`.env`, `.git`, `.ssh`) inside asset roots; reject `..`, drive letters, absolute paths, and NUL bytes in DB attachments.
   - Enforce `stat().st_size` pre-check and streaming cap of **16 MiB** content, **512** attached files per capability, and **64 KiB** YAML frontmatter before `yaml.safe_load`.
2. **State-Gating & Anti-Bypass (`gating.py`, `service.py`)**:
   - Partition `SessionState`: `completed_capabilities`, `trust`/`approval` flags, and invocation traces are **server-authoritative** and cannot be forged via `capability_state`.
   - Bind `SessionState` to the authenticated connection/session; validate `phase` transitions against an allowlist and workspace-confine `active_files`.
   - Fail-closed `capability_invoke`: re-evaluate all predicates against live `SessionState`, validate `arguments` against freshly hydrated `schema_json` (type, required fields, max depth, ≤1 MiB), and route through `ApprovalService` + trusted `HookTrustGate`.
   - Extend `ApprovalService.classify_risk` for proxied MCP tools to honor `readOnlyHint`/`destructiveHint` + `gate_policy.risk_level`, defaulting unannotated tools to `MUTATING_WORKSPACE` and failing closed on `HARD_DENY` / unapproved `HIGH_RISK` in headless stdio mode.
3. **Subprocess & Transport Isolation (`mcp_bridge.py`, `mcp_config.py`, `auth.py`, `http_transport.py`)**:
   - Require SHA-256 bundle digest approval (reusing `HookTrustGate` pattern) before spawning workspace-scoped `.agents/mcp_config.json` servers (`buddhi mcp trust`).
   - Harden `_sanitized_env`: start from a minimal OS allowlist (`PATH`, `HOME`/`USERPROFILE`, `SYSTEMROOT`, `COMSPEC`, `TEMP`/`TMP`, `PATHEXT`, `LANG`/`LC_*`) and filter `server.env` against a denylist (`BUDDHI_*`, `LD_PRELOAD`, `LD_LIBRARY_PATH`, `DYLD_*`, `PYTHONPATH`, `PYTHONSTARTUP`, `NODE_OPTIONS`, `*_PROXY`).
   - Bound subprocess stdout `StreamReader` (`limit=MAX_FRAME_BYTES`, 1 MiB) to prevent unbounded line-read OOM.
   - Harden `load_mcp_config` to reject `url`, `oauth`, `endpoint`, `baseUrl`, `headers`, `auth`, and non-stdio transports (`http`, `https`, `sse`, `streamable-http`, `ws`, `wss`).
   - Bind `--transport http` strictly to `127.0.0.1`, require `Authorization: Bearer <token>` + `AuthManager` Host/Origin validation, and gate `"testserver"` in `AuthManager.allowed_hosts()` behind an explicit test-only flag.
4. **FTS5 & SQLite Hardening (`capability_repository.py`)**:
   - Parameterized `?` queries everywhere; strict FTS5 sanitizer extracting `[A-Za-z0-9_-]{2,64}` tokens (max 24 terms), double-quoting each token to neutralize FTS5 operators (`AND`, `OR`, `NOT`, `NEAR`, `*`, `:`, `^`).
   - Cap traversal `max_depth <= 2` and `top_k <= 50` in Python with visited-node cycle detection.

---

## Project Structure

### Documentation (this feature)

```text
.buddhi/specs/002-unified-capability-subgraph/
├── spec.md              # Feature specification (/specify output)
├── plan.md              # This file (/spec-plan output)
└── tasks.md             # Implementation tasks (/spec-tasks output - not created yet)
```

### Source Code (repository root)

```text
src/buddhi/
├── storage/
│   ├── migrations/
│   │   └── 0002_capability_graph.sql         # New: SQLite STRICT + FTS5 capability graph schema
│   └── capability_repository.py              # New: CapabilityRepository (WAL writes, FTS5 sync, read queries)
├── capabilities/                             # New: Unified Capability Graph subsystem
│   ├── __init__.py                           # Public exports
│   ├── models.py                             # Pydantic v2 domain models (Node, Edge, GatePolicy, Subgraph, Trace)
│   ├── embeddings.py                         # EmbeddingProvider Protocol + pure-Python TfidfNgramProvider
│   ├── safety.py                             # Symlink/junction/dotfile/16MiB/512-file guards + JSON schema arg validator
│   ├── ingestion.py                          # .agents/ + AGENTS.md + isolated McpToolBridge introspection + hot-sync
│   ├── gating.py                             # Fail-closed StateGatingEngine (phase, globs, completions, scope)
│   ├── retrieval.py                          # Hybrid FTS5+ISO wRRF, bipartite parent traversal, DTDR, budget packer, explain
│   └── service.py                            # CapabilityGraphService orchestrator facade
├── mcp_server/
│   ├── server.py                             # Modified: support --mode capability|legacy, --promote-tools, list_changed
│   ├── capability_tools.py                   # New: 4 constant meta-tool schemas (<1,000 tokens) & handlers
│   └── http_transport.py                     # New: loopback-only 127.0.0.1 FastAPI JSON-RPC + SSE transport
├── agents_loader/
│   ├── parsers.py                            # Modified: add WorkflowAsset & RuleAsset.metadata frontmatter parsing
│   ├── discovery.py                          # Modified: discover .agents/workflows/*.md
│   ├── mcp_config.py                         # Modified: harden remote/HTTP transport rejection
│   └── watcher.py                            # Modified: track AGENTS.md + optional on_paths_changed callback
├── app_server/
│   ├── stdio.py                              # Modified: skip response for notifications (id=None) + notification_queue
│   └── auth.py                               # Modified: gate "testserver" behind explicit test-only flag
├── core/
│   ├── container.py                          # Modified: wire CapabilityGraphService & watcher incremental sync
│   ├── approvals.py                          # Modified: extend classify_risk for proxied MCP tool hints & protected paths
│   ├── agent_runner.py                       # Modified: opt-in capability_subgraph_mode + 70% pressure compaction
│   └── tools/
│       └── mcp_bridge.py                     # Modified: allowlist _sanitized_env + bounded StreamReader frame limit
├── config.py                                 # Modified: add capability_subgraph_mode & capability_token_budget
└── cli/
    ├── app.py                                # Modified: add `buddhi mcp serve|trust` & register capability_app
    └── capability_cmds.py                    # New: `buddhi capability list|add|update|disable|sync|inspect|explain-retrieval`

tests/
├── fixtures/
│   └── capability_fixtures.py                # New: fake_stdio_mcp_server, seeded_capability_workspace, zero_egress_guard
├── unit/
│   ├── test_capability_scoring.py            # New: FTS5 + TF-IDF ISO, wRRF, offline fallback, FTS5 injection
│   ├── test_capability_gating.py             # New: phase/glob/completion gates, anti-bypass state partitioning
│   ├── test_capability_graph_traversal.py    # New: owns parent traversal, DTDR expansion, cycles, budget packing
│   └── test_capability_safety.py             # New: 16MiB/512 caps, symlink/junction, dotfiles, precedence, _sanitized_env
├── contract/
│   └── test_mcp_capability_protocol.py       # New: MCP stdio JSON-RPC, <1k tokens, list_changed, loopback HTTP/SSE
├── integration/
│   ├── test_capability_storage_wal.py        # New: WAL concurrency, FTS5 sync, DB CRUD/versioning, CLI commands
│   ├── test_capability_ingestion_hotsync.py  # New: .agents/ + MCP introspection isolation, <500ms AgentsWatcher hot-sync
│   ├── test_capability_mcp_e2e.py            # New: real `buddhi mcp serve` subprocess roundtrip + zero_egress_guard
│   └── test_agent_runner_capability_mode.py  # New: AgentRunner dynamic subgraph mode + 70% pressure eviction
└── benchmarks/
    └── test_capability_benchmarks.py         # New: SC-001 (>=85% token cut), SC-002 (<100ms p95), SC-004 (>=95% recall@5)
```

**Structure Decision**: Extends the existing single-package Python layout under `src/buddhi/` with a cohesive `src/buddhi/capabilities/` package and dedicated `src/buddhi/storage/capability_repository.py`, reusing `DatabaseManager`, `McpToolBridge`, `RpcDispatcher`, `AuthManager`, and `AgentsWatcher` without adding new packages or services.

---

## Verification Plan

```powershell
# Unit, contract, and integration suites
uv run pytest tests/unit/test_capability_*.py tests/contract/test_mcp_capability_protocol.py tests/integration/test_capability_*.py tests/integration/test_agent_runner_capability_mode.py

# Performance & recall gates (SC-001, SC-002, SC-004)
uv run pytest tests/benchmarks/test_capability_benchmarks.py -m benchmark -v

# Full regression, lint, and static type checks (AGENTS.md)
uv run pytest
uv run ruff check src tests
uv run mypy src
```

---

## Complexity Tracking

No `AGENTS.md` compliance violations. All design choices reuse existing dependencies, SQLite WAL storage, loopback-only boundaries, and zero-cloud-egress invariants.
