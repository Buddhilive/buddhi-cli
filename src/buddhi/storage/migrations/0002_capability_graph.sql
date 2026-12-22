-- Unified Capability Graph schema (SQLite STRICT + FTS5)
-- NOTE: No SQL triggers here because DatabaseManager._split_sql_statements()
-- splits naively on line-ending semicolons. FTS5 sync is maintained atomically
-- inside CapabilityRepository under DatabaseManager.write_tx().

CREATE TABLE IF NOT EXISTS capability_nodes (
  id                TEXT PRIMARY KEY,
  kind              TEXT NOT NULL CHECK (kind IN ('tool', 'skill', 'rule', 'workflow', 'agent_preset', 'mcp_server')),
  name              TEXT NOT NULL,
  canonical_key     TEXT NOT NULL,
  scope             TEXT NOT NULL DEFAULT 'workspace' CHECK (scope IN ('builtin', 'global', 'workspace')),
  workspace_root    TEXT NOT NULL DEFAULT '',
  source            TEXT NOT NULL CHECK (source IN ('filesystem', 'database', 'mcp_introspection', 'builtin')),
  source_uri        TEXT,
  summary_tier1     TEXT NOT NULL,
  payload_tier2     TEXT NOT NULL DEFAULT '',
  schema_json       TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(schema_json)),
  gate_policy_json  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(gate_policy_json)),
  metadata_json     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(metadata_json)),
  token_cost_tier1  INTEGER NOT NULL DEFAULT 0 CHECK (token_cost_tier1 >= 0),
  token_cost_tier2  INTEGER NOT NULL DEFAULT 0 CHECK (token_cost_tier2 >= 0),
  version           INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
  version_hash      TEXT NOT NULL,
  enabled           INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
  status            TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'unavailable', 'disabled', 'error')),
  created_at        TEXT NOT NULL,
  updated_at        TEXT NOT NULL,
  UNIQUE (canonical_key, scope, workspace_root, source)
) STRICT;

CREATE TABLE IF NOT EXISTS capability_edges (
  source_id      TEXT NOT NULL REFERENCES capability_nodes(id) ON DELETE CASCADE,
  target_id      TEXT NOT NULL REFERENCES capability_nodes(id) ON DELETE CASCADE,
  relation       TEXT NOT NULL CHECK (relation IN ('owns', 'requires_skill', 'requires_agent', 'depends_on', 'applies_to_path', 'co_occurs_with', 'gated_by')),
  weight         REAL NOT NULL DEFAULT 1.0 CHECK (weight >= 0.0),
  origin         TEXT NOT NULL DEFAULT 'explicit' CHECK (origin IN ('explicit', 'learned')),
  metadata_json  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(metadata_json)),
  updated_at     TEXT NOT NULL,
  PRIMARY KEY (source_id, target_id, relation, origin)
) STRICT;

CREATE TABLE IF NOT EXISTS capability_embeddings (
  node_id       TEXT NOT NULL REFERENCES capability_nodes(id) ON DELETE CASCADE,
  provider      TEXT NOT NULL,
  dims          INTEGER NOT NULL CHECK (dims >= 0),
  encoding      TEXT NOT NULL DEFAULT 'sparse_json' CHECK (encoding IN ('float32_blob', 'sparse_json')),
  vector_blob   BLOB NOT NULL,
  norm          REAL NOT NULL DEFAULT 1.0,
  version_hash  TEXT NOT NULL,
  updated_at    TEXT NOT NULL,
  PRIMARY KEY (node_id, provider)
) STRICT;

CREATE TABLE IF NOT EXISTS capability_sessions (
  session_id                   TEXT PRIMARY KEY,
  workspace                    TEXT NOT NULL DEFAULT '',
  phase                        TEXT NOT NULL DEFAULT 'plan',
  active_files_json            TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(active_files_json)),
  completed_capabilities_json  TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(completed_capabilities_json)),
  hydrated_ids_json            TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(hydrated_ids_json)),
  promoted_ids_json            TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(promoted_ids_json)),
  token_budget                 INTEGER NOT NULL DEFAULT 1500 CHECK (token_budget > 0),
  last_capability_id           TEXT,
  updated_at                   TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS capability_invocation_traces (
  trace_id            TEXT PRIMARY KEY,
  session_id          TEXT NOT NULL REFERENCES capability_sessions(session_id) ON DELETE CASCADE,
  event_kind          TEXT NOT NULL DEFAULT 'invoke' CHECK (event_kind IN ('invoke', 'hydrate')),
  prev_capability_id  TEXT,
  capability_id       TEXT NOT NULL,
  phase               TEXT NOT NULL DEFAULT '',
  outcome             TEXT NOT NULL CHECK (outcome IN ('success', 'error', 'gated', 'timeout')),
  latency_ms          INTEGER NOT NULL DEFAULT 0 CHECK (latency_ms >= 0),
  error_code          TEXT,
  created_at          TEXT NOT NULL
) STRICT;

CREATE VIRTUAL TABLE IF NOT EXISTS capability_fts USING fts5(
  node_id UNINDEXED,
  kind UNINDEXED,
  name,
  summary_tier1,
  searchable_terms,
  tokenize = 'unicode61 remove_diacritics 2 tokenchars ''_-'''
);

CREATE INDEX IF NOT EXISTS idx_cap_nodes_active_scope ON capability_nodes(workspace_root, scope, kind) WHERE enabled = 1 AND status = 'active';
CREATE INDEX IF NOT EXISTS idx_cap_nodes_canonical ON capability_nodes(canonical_key, scope, workspace_root);
CREATE INDEX IF NOT EXISTS idx_cap_nodes_source_uri ON capability_nodes(source, source_uri) WHERE source_uri IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_cap_edges_source_rel ON capability_edges(source_id, relation, weight DESC);
CREATE INDEX IF NOT EXISTS idx_cap_edges_target_rel ON capability_edges(target_id, relation);
CREATE INDEX IF NOT EXISTS idx_cap_embeddings_provider ON capability_embeddings(provider, node_id);
CREATE INDEX IF NOT EXISTS idx_cap_sessions_workspace ON capability_sessions(workspace, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_cap_traces_session_time ON capability_invocation_traces(session_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_cap_traces_transition ON capability_invocation_traces(prev_capability_id, capability_id, outcome) WHERE prev_capability_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_cap_traces_created ON capability_invocation_traces(created_at);
