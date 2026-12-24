# Implementation Plan: Unified Capability Subgraph Retrieval & State Gating MCP Server (v2.0.0)

**Branch**: `001-unified-capability-subgraph` (off `v2`) | **Date**: 2026-12-24 | **Spec**: [spec.md](file:///C:/DevDojo/Buddhi/buddhi-cli/.buddhi/specs/001-unified-capability-subgraph/spec.md)

**Input**: Feature specification from `.buddhi/specs/001-unified-capability-subgraph/spec.md`

---

## Summary

Rebuild BuddhiAI CLI **v2.0.0** cleanly from scratch as a lean, local-first **Unified Capability Subgraph & State Gating MCP Server** paired with SDD scaffolding and lean code-graph/memory tools, dropping `v1.1.0` non-core extras (Pelican OKF docgen, RTK shell filters, standalone a11y/contrast scripts) and ignoring exploratory pre-reset `v2` commits.

Core technical approach:
- **Global Capability Graph (`~/.buddhi/capabilities.db`)**: Single SQLite3 (`STRICT`, `WAL`, `FTS5`) graph storing heterogeneous nodes (`skill`, `rule`, `workflow`, `agent`, `tool`, `template`), typed dependency edges, embedded reference resources, cached embeddings, and session execution state, scoped cleanly between `global` and `repo:<id>`.
- **Two-Phase Lazy Retrieval + State Gating + DTDR**: Expose a minimal 8-tool FastMCP StdIO surface (4 capability tools + 4 lean code-graph/memory tools) and dynamic `buddhi://` MCP Resources. Phase 1 evaluates Tool Attention state preconditions and ranks compact summaries via type-specific Weighted Reciprocal Rank Fusion (wRRF) across SQLite FTS5 BM25, DTDR execution-history graph traversal, and optional local **LiteRT-LM CLI** (`litert-lm serve` `/v1/embeddings`) Intent–Schema Overlap (ISO) cosine similarity. Phase 2 performs cycle-safe bounded BFS over mandatory dependencies within an explicit token budget.
- **Zero-Breakage `buddhi init` & Legacy Migration**: Seeds `~/.buddhi/capabilities.db`, keeps only the minimal SDD-safe local bootstrap in `.agents/` (8 SDD slash-command skills, lean hooks, `mcp_config.json`, repo `memory/`, SDD `templates/`, and a ~15-line `buddhi-mcp.md` rule), and safely migrates/removes legacy `v1.1.0` non-SDD files with two-phase commit and `--dry-run`.

---

## Technical Context

**Language/Version**: Python 3.12+ (clean-slate `src/buddhi/` package)

**Primary Dependencies**: `mcp[cli]>=1.2.0,<2.0.0`, `typer>=0.12.0`, `pyyaml>=6.0.2`, `pathspec>=0.12.0`, `rich>=13.9.0`, `tree-sitter>=0.24.0` (+ core language grammars), `igraph>=0.11.0` (for lean code-graph clustering/paths). Dev: `pytest`, `pytest-asyncio`, `ruff`, `mypy`, `types-PyYAML`. Zero Pelican, RTK, FastAPI/Uvicorn, Textual, WebSockets, or ML runtime dependencies.

**Storage**:
- Global capability graph: SQLite3 stdlib (`~/.buddhi/capabilities.db`, override via `BUDDHI_HOME` / `BUDDHI_CAPABILITIES_DB`) with `WAL`, `FTS5`, `STRICT`, `trusted_schema=OFF`.
- Per-repo code graph: SQLite3 stdlib (`<repo>/.buddhi/graphs/tree-graph.db`) with `WAL`, `FTS5`, `STRICT`.
- Per-repo memory: OKF v0.2 Markdown files under `<repo>/.agents/memory/`.

**Testing**: `pytest` (`unit/`, `integration/`, `contract/`, `benchmark/`), `ruff check`/`format`, `mypy src`.

**Target Platform**: Windows, macOS, and Linux local developer workstations; MCP StdIO transport for Google Antigravity, Claude Code, Cursor, and any MCP client.

**Project Type**: Local CLI (`buddhi`) + StdIO MCP Server (`buddhi-mcp`).

**Performance Goals**:
- Phase 1 discovery and Phase 2 subgraph loading: **< 150 ms p95** on 100+ nodes in zero-dependency FTS5 + graph mode (target: 10–25 ms).
- Static `.agents/` token reduction: **>= 75%** vs `v1.1.0`.
- Per-turn token reduction: **>= 70%** vs full catalog injection.
- Retrieval accuracy: **>= 90% Recall@5** and **100% mandatory dependency inclusion** across >= 20 multi-step benchmark tasks.

**Constraints**: Offline-capable with zero cloud API keys; safe concurrent multi-IDE SQLite access on Windows NTFS; strict localhost-only fail-open for optional LiteRT-LM embeddings; 0% strict state-gating false pass-through; zero silent data loss on legacy migration.

**Scale/Scope**: 50–500 capability nodes per user machine; 100–50,000 code symbols per repo.

---

## AGENTS.md & DESIGN.md Compliance Check

*GATE: Checked before implementation; re-verify after Slice 0.*

- [x] **Build & test commands**: `uv sync`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run mypy src`, `uv run pytest -m "not live_llm"`.
- [ ] **`AGENTS.md` presence**: Currently absent after `15381c8 Reset project`. **Action**: Create a lean ~12-line v2.0.0 `AGENTS.md` in Slice 0 (per `agents-md` skill).
- [x] **`DESIGN.md` & A11Y**: **N/A** — v2.0.0 is a headless CLI and StdIO MCP server with no web, desktop, or frontend UI surface.
- [x] **Architectural constraints**: Clean-slate rewrite; drops Pelican, RTK, and a11y/contrast; preserves SDD slash-command workflow on disk in `.agents/skills/`.
- [x] **No unapproved external dependencies**: LiteRT-LM CLI integration uses Python stdlib `urllib.request` over localhost HTTP with zero new dependencies.

---

## Architecture & Trade-Off Analysis

### System-Design Alternatives

| Structural Choice | Selected Design | Rejected Alternative(s) | Trade-Off Rationale |
| :--- | :--- | :--- | :--- |
| **Capability Storage Topology** | Single global SQLite DB (`~/.buddhi/capabilities.db`) with `scope` (`global` vs `repo:<sha256[:12]>`) and deterministic repo-over-global precedence | Separate SQLite DB per repository | Single global DB avoids duplicating the stock catalog across repos, shares cached embeddings by `content_hash`, and directly matches `buddhi init` global initialization; WAL + `BEGIN IMMEDIATE` handles multi-IDE concurrency cleanly. |
| **MCP Tool Surface** | Fixed lean 8-tool surface (4 two-phase capability tools + 4 core code/memory tools) + dynamic `buddhi://` MCP Resources | Dynamic `notifications/tools/list_changed` registering 50+ skills as live MCP tools | Fixed meta-tools work identically across every MCP host (Antigravity, Claude Code, Cursor), keep tool-schema token tax near zero, and avoid host clients that ignore or mis-cache `tools/list_changed`. |
| **Local Embedding Execution** | Stdlib HTTP client calling user-run `litert-lm serve` (`POST /v1/embeddings`) with EmbeddingGemma task prefixes and fail-open to FTS5 | (a) Bundling ONNX/PyTorch weights; (b) Auto-spawning a `litert-lm` daemon from StdIO MCP | Keeps package install tiny and fast, avoids orphan child processes on StdIO EOF/crash, and guarantees zero-error offline operation when LiteRT-LM is absent. |

### Three Architectural Lenses

1. **Fewest-Slices**: Slice 1 (P1) builds only `buddhi.core`, `buddhi.capabilities.store`, FTS5 + wRRF + Phase 2 loader, bundled catalog seeding, and the FastMCP server — delivering measurable token savings end-to-end before layering P2 gating/DTDR, P3 `buddhi init` migration, P4 LiteRT-LM ISO, and P5 mutations/code-graph.
2. **Risk-First**: De-risk the four highest-volatility areas in Slice 1 & Slice 3:
   - Windows SQLite concurrency (`WAL` + `BEGIN IMMEDIATE` + `busy_timeout=5000` + 4-attempt jittered retry; no `VACUUM` under concurrency).
   - FTS5 rowid stability (`seq_id INTEGER PRIMARY KEY`) and safe FTS5 `MATCH` query tokenization.
   - Zero-data-loss `.agents/` migration (parse & validate -> atomic DB `COMMIT` -> verify -> delete; never follow symlinks/junctions; `.casefold()` SDD allowlist on Windows).
   - Localhost-only SSRF guardrails for LiteRT-LM (`getaddrinfo` loopback check, `follow_redirects=False`, `trust_env=False`, strict timeouts, fail-open).
3. **Seam-Quality**: Strict 4-layer DAG (`core` -> persistence/providers -> domain engines -> entrypoints) with zero circular imports and a clean `EmbeddingProvider` protocol so FTS5-only and LiteRT-LM hybrid share the exact same ranking pipeline.

---

## Database & Storage Design

### 1. Global Capability Graph (`~/.buddhi/capabilities.db`)
- **Per-connection PRAGMAs**: `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`, `foreign_keys=ON`, `trusted_schema=OFF`, `temp_store=MEMORY`, `cache_size=-16000`.
- **Tables (`STRICT`)**:
  - `meta(key PRIMARY KEY, value)` + `PRAGMA user_version = 1`.
  - `capabilities(seq_id INTEGER PRIMARY KEY, id UNIQUE, name, type, scope, title, summary, tags_text, body, metadata_json, preconditions_json, content_hash, estimated_tokens, priority, origin, version, enabled, created_at, updated_at, UNIQUE(scope, type, name))` — `seq_id` keeps FTS5 rowids stable across maintenance.
  - `capability_edges(id PRIMARY KEY, source_id FK, target_id FK, relation CHECK(...), weight, condition_json, UNIQUE(source_id, target_id, relation), CHECK(source_id != target_id))`.
  - `capability_resources(id PRIMARY KEY, capability_id FK, rel_path, mime_type, byte_size, content_hash, body BLOB, updated_at, UNIQUE(capability_id, rel_path))`.
  - `capability_embeddings(capability_id FK, model, content_hash, dims, norm, vector BLOB, created_at, PRIMARY KEY(capability_id, model))` — packed IEEE-754 `float32` + precomputed L2 norm, indexed on `(content_hash, model)` for cache reuse.
  - `execution_states(session_id PRIMARY KEY, repo_id, phase, active_files_json, loaded_ids_json, recent_outcomes_json, updated_at)`.
- **FTS5**: External-content `capabilities_fts(name, title, summary, tags_text, body, content='capabilities', content_rowid='seq_id', tokenize='porter unicode61')` kept atomic via `AFTER INSERT/DELETE/UPDATE` triggers.
- **Indexes**: `(scope, type, enabled)`, `(name, scope)`, `(origin)`, edges `(source_id, relation)` & `(target_id, relation)`, resources `(capability_id)`, embeddings `(content_hash, model)`.

### 2. Lean Per-Repo Code Graph (`<repo>/.buddhi/graphs/tree-graph.db`)
- `STRICT` tables (`meta`, `nodes` with `seq_id`, `edges`, `communities`, `extract_cache`) + `nodes_fts` external-content FTS5 table for fast `buddhi_search` symbol/signature/path lookup; same `WAL` + `BEGIN IMMEDIATE` settings so `buddhi generate` never breaks live MCP reads.

---

## MCP Server Surface & Retrieval Engine

### MCP Tools (`buddhi-mcp`, StdIO, 8 tools total)

| Tool | `readOnlyHint` | Role |
| :--- | :---: | :--- |
| `buddhi_discover_capabilities` | `True` | **Phase 1**: State-gated discovery returning compact summaries (id, type, scope, summary, fused score, dep hints, est_tokens, gate status) within `token_budget` (default 800). |
| `buddhi_load_capabilities` | `True` | **Phase 2**: Cycle-safe bounded BFS (`max_depth <= 4`) over mandatory edges (`requires_skill`, `requires_agent`, `applies_rule`, `belongs_to_workflow`), returning full bodies and optional embedded resources within `token_budget` (default 4000) with explicit truncation notice if tight. |
| `buddhi_set_state` | `False` | Updates session `ExecutionState` (`phase`, `active_files`, `loaded_ids`, `last_outcome`, `reset`) and returns newly unlocked capability hints. |
| `buddhi_upsert_capability` | `False` | Upserts or deletes a capability + edges + resources with schema, safety-cap, secret-scan, and mandatory-edge DAG cycle validation. |
| `buddhi_graph` | `True` | Lean code-graph topology queries (`blast_radius`, `god_nodes`, `shortest_path`, `cycles`, `community`, `stats`). |
| `buddhi_search` | `True` | Lean FTS5 + topology code search with token budget. |
| `buddhi_read` | `True` | Focused file or symbol slice reader. |
| `buddhi_memory` | `False` | Lean OKF v0.2 project memory (`search`, `read`, `add`, `update`, `list`). |

### Dynamic MCP Resources
- `buddhi://capabilities/index` — Visible capability catalog index for active repo scope.
- `buddhi://capability/{type}/{name}` — On-the-fly rendered Markdown with synthesized YAML frontmatter + body (`repo:<id>` overrides `global`).
- `buddhi://capability/{type}/{name}/resource/{rel_path}` — Embedded `CapabilityResource` served directly from SQLite.
- `buddhi://state/current` — Active `ExecutionState` JSON snapshot.

### Hybrid Two-Phase Ranking Pipeline
1. **Scope Resolution**: Effective view over `scope IN ('global', 'repo:<id>')`, `repo:<id>` wins on `(type, name)`.
2. **Tool Attention State Gate**: Evaluates `required_phases`, `excluded_phases`, `file_globs`, and `required_prereqs`. Strict mode drops ineligible nodes (0% false pass-through); optional `include_gated=True` surfaces concise gate reasons.
3. **Signals & Type-Specific wRRF** ($k=60$):
   - Lexical: FTS5 `bm25(capabilities_fts, 8.0, 5.0, 4.0, 3.0, 1.0)` over sanitized query tokens.
   - Semantic ISO (optional): LiteRT-LM `/v1/embeddings` (`task: search result | query: ...` vs cached `title: ... | text: ...`), cosine similarity; renormalize `(w_lex, w_graph)` when unavailable.
   - DTDR Graph Boost: 1–2 hop outgoing traversal from recency-decayed `state.loaded_ids` ($\gamma = 0.75$) weighted by relation (`transitions_to` 1.0, `requires_*` 0.9, `applies_rule` 0.85, `invokes_tool` 0.7, `belongs_to_workflow` 0.6, `optional_skill` 0.5).
   - Node-type weights `(w_lex, w_iso, w_graph)`: `skill (0.45, 0.35, 0.20)`, `rule (0.25, 0.25, 0.50)`, `workflow (0.35, 0.30, 0.35)`, `agent (0.35, 0.35, 0.30)`, `tool (0.40, 0.35, 0.25)`, `template (0.30, 0.20, 0.50)`.

---

## Security & Safe Migration Boundaries

- **Mutation & Resource Caps**: Max **20** resources per capability, **128 KiB** per resource, **256 KiB** body, **512 KiB** total UTF-8 bytes, **32** edges, `MAX_TRAVERSAL_DEPTH = 4`. Reject NUL bytes and non-text MIME types. Strict slug regex (`^[a-z0-9][a-z0-9_-]{0,63}$`), Windows reserved-name blocking, POSIX relative-path sanitization (`<= 3` levels deep, no `..`/drive letters/UNC).
- **DAG & Builtin Integrity**: Reject self-loops and mandatory-edge cycles inside `BEGIN IMMEDIATE` transaction via recursive CTE. Block `agent-staged` mutations from overwriting `origin='builtin'` global rows; scan global writes for secret patterns.
- **Safe `buddhi init` Migration**:
  - Anchored strictly under `<repo>/.agents/`; `followlinks=False`; skip symlinks and Windows junctions (`os.path.isjunction`) with warning.
  - Immutable SDD/bootstrap allowlist matched with `.casefold()` on Windows: `skills/{specify,spec-plan,spec-tasks,implement,verify,review,close-spec,handoff-spec}`, `hooks.json`, `hooks/`, `mcp_config.json`, `memory/`, `templates/`, `.gitignore`.
  - Parse with `yaml.safe_load`; malformed files are warned and left untouched on disk. Commit all custom/modified imports to `~/.buddhi/capabilities.db` **before** deleting any migrated `.agents/` file. `--dry-run` performs zero writes/deletes.
  - Atomic `mcp_config.json` merge (backup `.bak` if malformed JSON).
- **LiteRT-LM SSRF Guardrails**: Allow `http://` only on verified loopback IPs (`127.0.0.1`, `::1`, `localhost` resolved via `socket.getaddrinfo` with `is_loopback` check), fixed path `/v1/embeddings`, redirects disabled, env proxies ignored, connect 0.5s / read 1.5s timeout, 1 MiB response cap, finite float vector check, fail-open to FTS5.

---

## Project Structure

### Documentation (this feature)

```text
.buddhi/specs/001-unified-capability-subgraph/
├── spec.md              # Feature specification
├── plan.md              # This implementation plan
└── tasks.md             # Created by /spec-tasks
```

### Source Code (repository root)

```text
AGENTS.md                               # Lean v2.0.0 project manifest (Slice 0)
pyproject.toml                          # Lean v2.0.0 dependencies & scripts (buddhi, buddhi-mcp)
src/buddhi/
├── __init__.py
├── core/                               # Layer 0: pure models, config, paths, tokens, hashing, security
│   ├── __init__.py
│   ├── config.py
│   ├── hashing.py
│   ├── models.py
│   ├── paths.py
│   ├── security.py
│   └── tokens.py
├── capabilities/                       # Layer 1 & 2: Unified Capability Subgraph & State Gating
│   ├── __init__.py
│   ├── catalog.py                      # Stock catalog loader & idempotent seeder
│   ├── embeddings.py                   # Optional LiteRT-LM /v1/embeddings provider + fail-open
│   ├── gating.py                       # Tool Attention state-gating evaluator
│   ├── migrate.py                      # Safe v1.1.0 .agents/ scanner, importer & MigrationReport
│   ├── retrieval.py                    # Phase 1 (FTS5 + ISO + DTDR + wRRF) & Phase 2 (BFS + budget)
│   ├── session.py                      # ExecutionState tracker
│   └── store.py                        # SQLite WAL + FTS5 + cycle/cap-validated store
├── codegraph/                          # Lean clean-slate code graph (tree-sitter + SQLite FTS5)
│   ├── __init__.py
│   ├── analyze.py
│   ├── builder.py
│   ├── extractor.py
│   ├── languages.py
│   ├── search.py
│   └── store.py
├── memory/                             # Lean OKF v0.2 repo memory
│   ├── __init__.py
│   ├── models.py
│   └── store.py
├── sdd/                                # SDD branch/spec/plan/tasks scaffolding
│   ├── __init__.py
│   └── service.py
├── mcp/                                # Layer 3: FastMCP StdIO server
│   ├── __init__.py
│   ├── resources.py                    # buddhi:// dynamic MCP resources
│   ├── server.py                       # FastMCP entrypoint (buddhi-mcp)
│   ├── tools_capabilities.py           # 4 capability tools
│   └── tools_code.py                   # 4 lean code-graph & memory tools
├── cli/                                # Layer 3: Typer CLI
│   ├── __init__.py
│   ├── app.py                          # buddhi root CLI
│   ├── cmd_capabilities.py             # list, search, show, add, remove, reindex, validate
│   ├── cmd_generate.py                 # buddhi generate
│   ├── cmd_init.py                     # buddhi init (--dry-run, --exclude, --exclude-all)
│   ├── cmd_mcp.py                      # buddhi mcp
│   └── cmd_sdd.py                      # buddhi sdd create|setup-plan|setup-tasks|check
└── assets/                             # Bundled package data
    ├── bootstrap/                      # Minimal .agents/ bootstrap (8 SDD skills, lean hooks, templates, buddhi-mcp.md)
    └── catalog/                        # Builtin v2.0.0 capabilities (adapted from v1.1.0 catalog)

tests/
├── conftest.py                         # isolated_buddhi_home, v1_1_0_repo, mock_litert_server, mcp_stdio_client
├── fixtures/
│   ├── v1_1_0_catalog/                 # Frozen v1.1.0 fixture snapshot
│   └── benchmark_tasks.json            # >=20 multi-step coding tasks for SC-002/SC-003
├── unit/                               # Fast pure-Python & SQLite tests (store, fts/wrrf, gating, dtdr, loader, validation, embeddings)
├── integration/                        # CLI init/migration, hybrid embeddings, SDD/codegraph, WAL concurrency
├── contract/                           # Real StdIO MCP JSON-RPC contract tests & lean dependency footprint check
└── benchmark/                          # Automated SC-001, SC-002, SC-003, SC-005 gates (@pytest.mark.benchmark)
```

**Structure Decision**: Single Python `src/buddhi/` package organized as a strict 4-layer DAG so capability graph, lean code-graph, SDD, CLI, and MCP server share core contracts without circular imports or legacy `v1.1.0` coupling.

---

## Testing, Verification & Git Workflow

### Verification Commands & SC Gates
- **Static checks**: `uv run ruff check src tests && uv run ruff format --check src tests && uv run mypy src`
- **Fast suite**: `uv run pytest -m "not benchmark and not live_llm"`
- **SC benchmarks**: `uv run pytest -m benchmark -v`
  - `SC-001` (`test_sc001_static_tokens.py`): `>= 75%` static `.agents/` token reduction post-`buddhi init`.
  - `SC-002` (`test_sc002_turn_tokens.py`): `>= 70%` per-turn token reduction + strict budget cap.
  - `SC-003` (`test_sc003_recall_deps.py`): `>= 90%` Recall@5 & `100%` mandatory dep inclusion across >= 20 tasks.
  - `SC-004` (`test_state_gating.py`): `0%` false pass-through under strict gating.
  - `SC-005` (`test_sc005_latency_p95.py`): `< 150 ms` p95 Phase 1 & Phase 2 latency on 120+ nodes (FTS5 mode).
  - `SC-006` (`test_buddhi_init_migration.py`): `100%` SDD + custom-skill preservation, `--dry-run` safety, idempotency.
  - `SC-007` (`test_packaging_footprint.py`, `test_mcp_tools_schema.py`): Zero Pelican/RTK/a11y dependencies or tools.

### Git Strategy & Confirmation Gates
- Cut feature branch `001-unified-capability-subgraph` from `v2` (`15381c8 Reset project`), landing atomic conventional commits per slice (Slice 0 Scaffold -> P1 -> P2 -> P3 -> P4 -> P5 -> Closeout).
- `.buddhi/.gitignore` ignores `graphs/` (keeping `.buddhi/specs/` trackable); `.agents/.gitignore` ignores `memory.local/`; `buddhi init --exclude` / `--exclude-all` writes `.git/info/exclude`.
- **Confirmation-gated git ops**: Any `git push --force`, `git reset --hard`, `git clean -fd`, history rebase on pushed branches, or release tag push requires explicit user confirmation first.

---

## Complexity Tracking

No `AGENTS.md` compliance violations. All architectural choices stay within a single Python package and stdlib SQLite + minimal core dependencies.
