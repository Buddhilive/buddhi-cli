-- Initial SQLite schema for Buddhi Agentic Platform (STRICT + WAL)

CREATE TABLE IF NOT EXISTS schema_migrations (
  version     INTEGER PRIMARY KEY,
  name        TEXT NOT NULL,
  checksum    TEXT NOT NULL,
  applied_at  TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS projects (
  id                       TEXT PRIMARY KEY,
  root_path                TEXT NOT NULL UNIQUE,
  name                     TEXT NOT NULL,
  settings_json            TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(settings_json)),
  hook_trust_digests_json  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(hook_trust_digests_json)),
  last_opened_at           TEXT,
  created_at               TEXT NOT NULL,
  updated_at               TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS model_configs (
  id                    TEXT PRIMARY KEY,
  display_name          TEXT NOT NULL,
  hf_repo               TEXT NOT NULL,
  filename              TEXT NOT NULL,
  backend               TEXT NOT NULL DEFAULT 'gpu' CHECK (backend IN ('gpu', 'cpu', 'auto')),
  speculative_decoding  INTEGER NOT NULL DEFAULT 0 CHECK (speculative_decoding IN (0, 1)),
  context_budget        INTEGER NOT NULL DEFAULT 8000 CHECK (context_budget > 0),
  is_default            INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
  is_installed          INTEGER NOT NULL DEFAULT 0 CHECK (is_installed IN (0, 1)),
  local_path            TEXT,
  extra_args_json       TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(extra_args_json)),
  created_at            TEXT NOT NULL,
  updated_at            TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS threads (
  id                 TEXT PRIMARY KEY,
  project_id         TEXT REFERENCES projects(id) ON DELETE SET NULL,
  title              TEXT NOT NULL DEFAULT '',
  status             TEXT NOT NULL DEFAULT 'idle'
                     CHECK (status IN ('idle', 'running', 'waiting_approval', 'paused', 'completed', 'error', 'archived')),
  model_id           TEXT REFERENCES model_configs(id) ON DELETE SET NULL,
  active_goal_id     TEXT,
  source             TEXT NOT NULL DEFAULT 'cli'
                     CHECK (source IN ('cli', 'tui', 'web', 'desktop', 'automation', 'mcp')),
  token_usage_total  INTEGER NOT NULL DEFAULT 0,
  metadata_json      TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(metadata_json)),
  created_at         TEXT NOT NULL,
  updated_at         TEXT NOT NULL,
  archived_at        TEXT
) STRICT;

CREATE TABLE IF NOT EXISTS goals (
  id                    TEXT PRIMARY KEY,
  thread_id             TEXT NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
  objective             TEXT NOT NULL,
  objective_version     INTEGER NOT NULL DEFAULT 1,
  state                 TEXT NOT NULL DEFAULT 'pending'
                        CHECK (state IN ('pending', 'running', 'verify', 'retry', 'passed', 'escalated', 'paused', 'cleared')),
  verify_cmds_json      TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(verify_cmds_json)),
  proposed_checks_json  TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(proposed_checks_json)),
  progress_marker       TEXT,
  stall_count           INTEGER NOT NULL DEFAULT 0,
  rejection_count       INTEGER NOT NULL DEFAULT 0,
  held_claim_count      INTEGER NOT NULL DEFAULT 0,
  completed_turns       INTEGER NOT NULL DEFAULT 0,
  max_attempts          INTEGER,
  escalation_reason     TEXT,
  created_at            TEXT NOT NULL,
  updated_at            TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS turns (
  id             TEXT PRIMARY KEY,
  thread_id      TEXT NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
  turn_index     INTEGER NOT NULL,
  goal_id        TEXT REFERENCES goals(id) ON DELETE SET NULL,
  status         TEXT NOT NULL
                 CHECK (status IN ('queued', 'running', 'waiting_approval', 'verifying', 'passed', 'failed', 'interrupted', 'error')),
  stop_reason    TEXT,
  model_id       TEXT,
  effort         TEXT NOT NULL DEFAULT 'default',
  prompt_text    TEXT NOT NULL,
  final_text     TEXT,
  error_text     TEXT,
  input_tokens   INTEGER NOT NULL DEFAULT 0,
  output_tokens  INTEGER NOT NULL DEFAULT 0,
  started_at     TEXT NOT NULL,
  completed_at   TEXT,
  UNIQUE (thread_id, turn_index)
) STRICT;

CREATE TABLE IF NOT EXISTS turn_items (
  id            TEXT PRIMARY KEY,
  turn_id       TEXT NOT NULL REFERENCES turns(id) ON DELETE CASCADE,
  thread_id     TEXT NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
  seq_in_turn   INTEGER NOT NULL,
  item_type     TEXT NOT NULL
                CHECK (item_type IN ('user_message', 'assistant_message', 'reasoning', 'tool_call', 'tool_result', 'file_diff', 'terminal_output', 'system_notice', 'compaction')),
  tool_name     TEXT,
  call_id       TEXT,
  status        TEXT NOT NULL DEFAULT 'completed'
                CHECK (status IN ('pending', 'running', 'completed', 'failed', 'denied')),
  content_text  TEXT,
  payload_json  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(payload_json)),
  token_count   INTEGER NOT NULL DEFAULT 0,
  created_at    TEXT NOT NULL,
  UNIQUE (turn_id, seq_in_turn)
) STRICT;

CREATE TABLE IF NOT EXISTS goal_verdicts (
  id                 TEXT PRIMARY KEY,
  goal_id            TEXT NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
  turn_id            TEXT REFERENCES turns(id) ON DELETE SET NULL,
  objective_version  INTEGER NOT NULL,
  stage              TEXT NOT NULL CHECK (stage IN ('rule', 'command', 'reviewer')),
  confirmed          INTEGER NOT NULL CHECK (confirmed IN (0, 1)),
  impossible         INTEGER NOT NULL DEFAULT 0 CHECK (impossible IN (0, 1)),
  stale              INTEGER NOT NULL DEFAULT 0 CHECK (stale IN (0, 1)),
  conflict           INTEGER NOT NULL DEFAULT 0 CHECK (conflict IN (0, 1)),
  faithfulness       REAL,
  tokens             INTEGER NOT NULL DEFAULT 0,
  progress_marker    TEXT,
  justification      TEXT NOT NULL,
  evidence_json      TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(evidence_json)),
  created_at         TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS approvals (
  id               TEXT PRIMARY KEY,
  thread_id        TEXT NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
  turn_id          TEXT REFERENCES turns(id) ON DELETE SET NULL,
  call_id          TEXT,
  tool_name        TEXT NOT NULL,
  risk_level       TEXT NOT NULL CHECK (risk_level IN ('read_only', 'mutating_workspace', 'high_risk', 'hard_deny')),
  args_summary     TEXT NOT NULL,
  args_json        TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(args_json)),
  status           TEXT NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'approved_once', 'approved_session', 'denied', 'auto_denied', 'expired')),
  decision_reason  TEXT,
  decided_by       TEXT CHECK (decided_by IN ('user', 'policy', 'non_tty')),
  created_at       TEXT NOT NULL,
  decided_at       TEXT
) STRICT;

CREATE TABLE IF NOT EXISTS events (
  seq          INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id     TEXT NOT NULL UNIQUE,
  method       TEXT NOT NULL CHECK (method != 'item.delta'),
  thread_id    TEXT REFERENCES threads(id) ON DELETE SET NULL,
  turn_id      TEXT,
  project_id   TEXT REFERENCES projects(id) ON DELETE SET NULL,
  params_json  TEXT NOT NULL CHECK (json_valid(params_json)),
  created_at   TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS workflow_runs (
  id                   TEXT PRIMARY KEY,
  project_id           TEXT REFERENCES projects(id) ON DELETE SET NULL,
  thread_id            TEXT REFERENCES threads(id) ON DELETE SET NULL,
  workflow_type        TEXT NOT NULL,
  title                TEXT NOT NULL,
  status               TEXT NOT NULL DEFAULT 'pending'
                       CHECK (status IN ('pending', 'running', 'paused', 'completed', 'failed', 'cancelled')),
  current_stage        TEXT,
  input_spec_json      TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(input_spec_json)),
  output_summary_json  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(output_summary_json)),
  error_text           TEXT,
  created_at           TEXT NOT NULL,
  started_at           TEXT,
  completed_at         TEXT,
  updated_at           TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS workflow_stages (
  id               TEXT PRIMARY KEY,
  workflow_run_id  TEXT NOT NULL REFERENCES workflow_runs(id) ON DELETE CASCADE,
  stage_index      INTEGER NOT NULL,
  stage_name       TEXT NOT NULL,
  status           TEXT NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'running', 'completed', 'failed', 'skipped')),
  turn_id          TEXT REFERENCES turns(id) ON DELETE SET NULL,
  input_json       TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(input_json)),
  output_json      TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(output_json)),
  error_text       TEXT,
  started_at       TEXT,
  completed_at     TEXT,
  UNIQUE (workflow_run_id, stage_index)
) STRICT;

CREATE TABLE IF NOT EXISTS automations (
  id                   TEXT PRIMARY KEY,
  project_id           TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  name                 TEXT NOT NULL,
  schedule_kind        TEXT NOT NULL CHECK (schedule_kind IN ('cron', 'interval', 'once')),
  schedule_expr        TEXT NOT NULL,
  target_kind          TEXT NOT NULL CHECK (target_kind IN ('prompt', 'goal', 'workflow')),
  target_payload_json  TEXT NOT NULL CHECK (json_valid(target_payload_json)),
  enabled              INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
  next_run_at          TEXT,
  last_run_at          TEXT,
  last_status          TEXT CHECK (last_status IN ('running', 'passed', 'failed', 'skipped', 'cancelled')),
  created_at           TEXT NOT NULL,
  updated_at           TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS automation_runs (
  id               TEXT PRIMARY KEY,
  automation_id    TEXT NOT NULL REFERENCES automations(id) ON DELETE CASCADE,
  thread_id        TEXT REFERENCES threads(id) ON DELETE SET NULL,
  workflow_run_id  TEXT REFERENCES workflow_runs(id) ON DELETE SET NULL,
  trigger_kind     TEXT NOT NULL DEFAULT 'schedule' CHECK (trigger_kind IN ('schedule', 'manual')),
  status           TEXT NOT NULL DEFAULT 'queued'
                   CHECK (status IN ('queued', 'running', 'passed', 'failed', 'cancelled', 'skipped')),
  summary_text     TEXT,
  error_text       TEXT,
  started_at       TEXT NOT NULL,
  completed_at     TEXT
) STRICT;

CREATE UNIQUE INDEX IF NOT EXISTS idx_model_configs_single_default ON model_configs(is_default) WHERE is_default = 1;
CREATE UNIQUE INDEX IF NOT EXISTS idx_goals_one_active_per_thread  ON goals(thread_id) WHERE state IN ('pending', 'running', 'verify', 'retry', 'paused');

CREATE INDEX IF NOT EXISTS idx_projects_last_opened      ON projects(last_opened_at DESC);
CREATE INDEX IF NOT EXISTS idx_threads_project_updated   ON threads(project_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_threads_status            ON threads(status);
CREATE INDEX IF NOT EXISTS idx_turns_thread_index        ON turns(thread_id, turn_index DESC);
CREATE INDEX IF NOT EXISTS idx_turns_goal                ON turns(goal_id) WHERE goal_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_turn_items_thread_created ON turn_items(thread_id, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_turn_items_call_id        ON turn_items(call_id) WHERE call_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_goals_thread_created      ON goals(thread_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_goal_verdicts_goal_time   ON goal_verdicts(goal_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_approvals_pending         ON approvals(created_at ASC) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_approvals_thread          ON approvals(thread_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_events_thread_seq         ON events(thread_id, seq ASC) WHERE thread_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_events_created_at         ON events(created_at);
CREATE INDEX IF NOT EXISTS idx_workflow_runs_proj_time   ON workflow_runs(project_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_workflow_runs_status      ON workflow_runs(status);
CREATE INDEX IF NOT EXISTS idx_automations_due           ON automations(next_run_at ASC) WHERE enabled = 1;
CREATE INDEX IF NOT EXISTS idx_automation_runs_auto_time ON automation_runs(automation_id, started_at DESC);
