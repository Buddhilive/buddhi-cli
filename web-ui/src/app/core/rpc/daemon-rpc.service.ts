import { computed, Injectable, OnDestroy, signal } from '@angular/core';
import type {
  ConnectionState,
  ContextPressure,
  DaemonHealth,
  GraphQueryResult,
  JsonRpcResponse,
  MemorySearchResult,
  ServerWarningEvent,
  SessionInfo,
  TaskGetResult,
  TaskListResult,
  TaskStreamEvent,
} from './rpc.types';

const DEFAULT_BASE_HTTP = 'http://127.0.0.1:7420';
const DEFAULT_BASE_WS = 'ws://127.0.0.1:7420/ws';
const MAX_STREAM_HISTORY = 200;
const MAX_WARNINGS = 20;

@Injectable({ providedIn: 'root' })
export class DaemonRpcService implements OnDestroy {
  readonly baseHttpUrl = DEFAULT_BASE_HTTP;
  readonly baseWsUrl = DEFAULT_BASE_WS;

  readonly connectionState = signal<ConnectionState>('loading');
  readonly health = signal<DaemonHealth | null>(null);
  readonly session = signal<SessionInfo | null>(null);
  readonly activeTokens = signal<number>(0);
  readonly maxTokenBudget = signal<number>(8000);
  readonly streamEvents = signal<TaskStreamEvent[]>([]);
  readonly warnings = signal<ServerWarningEvent[]>([]);
  readonly lastError = signal<string | null>(null);
  readonly statusAnnouncement = signal<string>('Connecting to local Buddhi daemon...');

  readonly contextPressure = computed<ContextPressure>(() => {
    const budget = Math.max(1, this.maxTokenBudget());
    const used = this.activeTokens();
    if (used >= Math.floor(budget * 0.95)) return 'flush';
    if (used >= Math.floor(budget * 0.7)) return 'warning';
    return 'normal';
  });

  readonly contextRatio = computed<number>(() => {
    const budget = Math.max(1, this.maxTokenBudget());
    return Math.min(100, Math.round((this.activeTokens() / budget) * 100));
  });

  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private reconnectAttempt = 0;
  private nextRpcId = 1;
  private destroyed = false;

  async connect(): Promise<void> {
    if (this.destroyed) return;
    this.clearReconnectTimer();
    this.connectionState.set('loading');
    this.lastError.set(null);
    this.statusAnnouncement.set('Connecting to local Buddhi daemon...');

    try {
      const h = await this.checkHealth();
      this.health.set(h);
      this.maxTokenBudget.set(h.max_token_budget || 8000);
      if (typeof h.active_tokens === 'number') {
        this.activeTokens.set(h.active_tokens);
      }
      this.connectionState.set('connected');
      this.reconnectAttempt = 0;
      this.statusAnnouncement.set('Connected to local Buddhi daemon.');
      this.openWebSocket();
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Daemon unreachable';
      this.lastError.set(message);
      this.connectionState.set('disconnected');
      this.statusAnnouncement.set(`Daemon disconnected: ${message}`);
      this.scheduleReconnect();
    }
  }

  async retry(): Promise<void> {
    this.reconnectAttempt = 0;
    await this.connect();
  }

  async checkHealth(): Promise<DaemonHealth> {
    const res = await fetch(`${this.baseHttpUrl}/health`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Health check failed (HTTP ${res.status})`);
    }
    return (await res.json()) as DaemonHealth;
  }

  async rpc<T>(method: string, params: Record<string, unknown> = {}): Promise<T> {
    const id = this.nextRpcId++;
    const res = await fetch(`${this.baseHttpUrl}/rpc`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ jsonrpc: '2.0', id, method, params }),
    });
    if (!res.ok) {
      throw new Error(`RPC ${method} failed (HTTP ${res.status})`);
    }
    const payload = (await res.json()) as JsonRpcResponse<T>;
    if (payload.error) {
      throw new Error(payload.error.message || `RPC ${method} error`);
    }
    return payload.result as T;
  }

  async createSession(maxTokenBudget = 8000): Promise<SessionInfo> {
    const sess = await this.rpc<SessionInfo>('session.create', {
      max_token_budget: maxTokenBudget,
    });
    this.session.set(sess);
    this.maxTokenBudget.set(sess.max_token_budget);
    return sess;
  }

  listTasks(status?: string, limit = 50): Promise<TaskListResult> {
    const params: Record<string, unknown> = { limit };
    if (status) params['status'] = status;
    return this.rpc<TaskListResult>('task.list', params);
  }

  getTask(taskId: string): Promise<TaskGetResult> {
    return this.rpc<TaskGetResult>('task.get', { task_id: taskId });
  }

  queryGraph(query: string, kind?: string, topK = 50): Promise<GraphQueryResult> {
    const params: Record<string, unknown> = { query, top_k: topK };
    if (kind) params['kind'] = kind;
    return this.rpc<GraphQueryResult>('graph.query', params);
  }

  searchMemory(
    query: string,
    options: { topK?: number; includeArchival?: boolean; includeSuperseded?: boolean } = {},
  ): Promise<MemorySearchResult> {
    return this.rpc<MemorySearchResult>('memory.search', {
      query,
      top_k: options.topK ?? 50,
      include_archival: options.includeArchival ?? false,
      include_superseded: options.includeSuperseded ?? true,
    });
  }

  openWebSocket(): void {
    if (this.destroyed || typeof WebSocket === 'undefined') return;
    this.closeWebSocket();

    try {
      const socket = new WebSocket(this.baseWsUrl);
      this.ws = socket;

      socket.onopen = () => {
        this.reconnectAttempt = 0;
        this.connectionState.set('connected');
        this.lastError.set(null);
      };

      socket.onmessage = (event: MessageEvent) => {
        if (typeof event.data !== 'string') return;
        this.handleWsFrame(event.data);
      };

      socket.onclose = (event: CloseEvent) => {
        this.ws = null;
        if (this.destroyed) return;
        if (event.code === 1000) {
          this.connectionState.set('disconnected');
          this.statusAnnouncement.set('Daemon closed connection.');
          return;
        }
        this.connectionState.set('disconnected');
        this.scheduleReconnect();
      };

      socket.onerror = () => {
        if (this.destroyed) return;
        this.lastError.set('WebSocket connection error');
        this.connectionState.set('error');
      };
    } catch {
      this.connectionState.set('disconnected');
    }
  }

  handleWsFrame(raw: string): void {
    try {
      const msg = JSON.parse(raw) as { method?: string; params?: Record<string, unknown> };
      if (!msg.method || !msg.params) return;
      if (msg.method === 'task.stream') {
        const ev = msg.params as unknown as TaskStreamEvent;
        if (typeof ev.token_usage === 'number') {
          this.activeTokens.set(ev.token_usage);
        }
        this.streamEvents.update((list) => [...list.slice(-(MAX_STREAM_HISTORY - 1)), ev]);
      } else if (msg.method === 'server.warning') {
        const warn = msg.params as unknown as ServerWarningEvent;
        if (typeof warn.active_tokens === 'number') {
          this.activeTokens.set(warn.active_tokens);
        }
        this.warnings.update((list) => [...list.slice(-(MAX_WARNINGS - 1)), warn]);
      }
    } catch {
      // Ignore malformed frames safely.
    }
  }

  private scheduleReconnect(): void {
    this.clearReconnectTimer();
    const delayMs = Math.min(15000, 500 * Math.pow(2, this.reconnectAttempt++));
    this.reconnectTimer = setTimeout(() => {
      if (!this.destroyed) {
        void this.connect();
      }
    }, delayMs);
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  private closeWebSocket(): void {
    if (this.ws !== null) {
      try {
        this.ws.close(1000);
      } catch {
        // Ignore close errors.
      }
      this.ws = null;
    }
  }

  ngOnDestroy(): void {
    this.destroyed = true;
    this.clearReconnectTimer();
    this.closeWebSocket();
  }
}
