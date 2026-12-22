export type ConnectionState = 'loading' | 'connected' | 'disconnected' | 'error';
export type ContextPressure = 'normal' | 'warning' | 'flush';
export type TaskPhase = 'context' | 'reason' | 'tool' | 'verify';
export type TaskStatus = 'pending' | 'running' | 'paused' | 'passed' | 'escalated' | 'cleared';
export type GraphNodeKind =
  'file' | 'code_symbol' | 'tool' | 'skill' | 'agent' | 'workflow' | 'rule' | 'memory_note';

export interface JsonRpcRequest {
  jsonrpc: '2.0';
  id: number | string;
  method: string;
  params: Record<string, unknown>;
}

export interface JsonRpcError {
  code: number;
  message: string;
  data?: Record<string, unknown>;
}

export interface JsonRpcResponse<T = unknown> {
  jsonrpc: '2.0';
  id: number | string | null;
  result?: T;
  error?: JsonRpcError;
}

export interface JsonRpcNotification {
  jsonrpc: '2.0';
  method: string;
  params: Record<string, unknown>;
}

export interface DaemonHealth {
  status: string;
  draining: boolean;
  pid: number;
  workspace: string;
  instance_id: string;
  litert_available: boolean;
  litert_detail: string;
  model: string;
  active_tasks: number;
  ws_clients: number;
  db_path: string;
  max_token_budget: number;
  active_tokens?: number;
  active_session_id?: string | null;
}

export interface SessionInfo {
  session_id: string;
  max_token_budget: number;
}

export interface TaskRun {
  id: string;
  parent_source: string;
  goal: string;
  verify_cmd: string;
  status: TaskStatus;
  attempts: number;
  max_attempts: number;
  last_diff: string;
  last_error_summary: string;
  created_at: string;
  completed_at: string | null;
}

export interface TaskStreamEvent {
  task_id: string;
  phase: TaskPhase;
  token_usage: number;
  log_line: string;
}

export interface ServerWarningEvent {
  code: string;
  message: string;
  task_id?: string;
  session_id?: string;
  active_tokens?: number;
  max_token_budget?: number;
}

export interface GraphNode {
  id: string;
  kind: GraphNodeKind;
  name: string;
  summary: string;
  reliability_score: number;
  distance: number;
}

export interface GraphEdge {
  source_id: string;
  target_id: string;
  relation: string;
  weight: number;
  is_valid: number;
}

export interface MemoryNoteMetadata {
  source_type?: string;
  keywords?: string[];
  tags?: string[];
  linked_note_ids?: string[];
  superseded_by?: string | null;
  created_at?: string;
  updated_at?: string;
  session_id?: string;
  role?: string;
}

export interface MemoryNote {
  id: string;
  source: string;
  content: string;
  context_description: string;
  score: number;
  metadata: MemoryNoteMetadata;
}

export interface GraphQueryResult {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface MemorySearchResult {
  notes: MemoryNote[];
}

export interface TaskListResult {
  tasks: TaskRun[];
}

export interface TaskGetResult {
  task: TaskRun | null;
}

export type SidecarLifecycleState = 'idle' | 'starting' | 'ready' | 'error';
