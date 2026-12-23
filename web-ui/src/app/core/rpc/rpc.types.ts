export interface RpcRequestEnvelope {
  jsonrpc: '2.0';
  id: number;
  method: string;
  params: Record<string, unknown>;
}

export interface RpcErrorEnvelope {
  code: number;
  message: string;
  data?: Record<string, unknown>;
}

export interface ThreadSummary {
  id: string;
  project_id?: string | null;
  title: string;
  status: string;
  model_id?: string | null;
  active_goal_id?: string | null;
  source: string;
  token_usage_total: number;
  created_at: string;
  updated_at: string;
}

export interface TurnItemRecord {
  id: string;
  turn_id: string;
  thread_id: string;
  seq_in_turn: number;
  item_type: string;
  tool_name?: string | null;
  status: string;
  content_text?: string | null;
  payload: Record<string, unknown>;
  token_count: number;
  created_at: string;
}

export interface ApprovalRecord {
  id: string;
  thread_id: string;
  turn_id?: string | null;
  call_id?: string | null;
  tool_name: string;
  risk_level: string;
  args_summary: string;
  args_hash?: string | null;
  status: string;
  decision_reason?: string | null;
  created_at: string;
}

export interface ModelEntry {
  name: string;
  size?: string;
  backend?: string;
  raw?: string;
}

export interface SidecarStatus {
  state: 'stopped' | 'starting' | 'ready' | 'stopping' | 'crashed';
  generation: number;
  daemon_url: string;
  last_error?: string | null;
}

export interface GoalRecord {
  id: string;
  thread_id: string;
  objective: string;
  objective_version: number;
  state: string;
  verify_cmds: string[];
  proposed_checks: Array<{ command: string; reason: string; confirmed?: boolean }>;
  stall_count: number;
  rejection_count: number;
  max_attempts?: number | null;
  escalation_reason?: string | null;
  updated_at: string;
}

export interface WorkflowRunRecord {
  id: string;
  workflow_type: string;
  title: string;
  status: string;
  current_stage?: string | null;
  output_summary: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AutomationRecord {
  id: string;
  name: string;
  schedule_kind: string;
  schedule_expr: string;
  target_kind: string;
  enabled: boolean;
  next_run_at?: string | null;
  last_run_at?: string | null;
  last_status?: string | null;
}

export interface AgentSkillSummary {
  name: string;
  description: string;
  scope: string;
  path: string;
}

export interface AgentRuleSummary {
  name: string;
  scope: string;
  path: string;
}

export interface TaskStreamEvent {
  task_id: string;
  phase: 'context' | 'reason' | 'tool' | 'verify' | string;
  token_usage?: number;
  log_line?: string;
  timestamp: string;
}

export interface AutomationRunRecord {
  id?: string;
  automation_id?: string;
  status?: string;
  started_at?: string;
  finished_at?: string | null;
  summary?: string | null;
  error?: string | null;
}

export interface DaemonHealthPayload {
  status?: string;
  ok?: boolean;
  uptime_s?: number;
  draining?: boolean;
  active_clients?: number;
}

export interface SystemInfoPayload {
  version: string;
  workspace: string;
  buddhi_home: string;
  daemon: string;
  litert_binary: string | null;
  litert_healthy: boolean;
  active_backend: string;
  context_budget: number;
}
