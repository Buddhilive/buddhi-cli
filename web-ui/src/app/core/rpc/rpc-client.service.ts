import { Injectable, signal } from '@angular/core';

export interface RpcEvent {
  method: string;
  params: Record<string, unknown>;
}

interface ReplayResponse {
  events?: Array<{ seq?: number; method: string; params?: Record<string, unknown> }>;
  gap_detected?: boolean;
}

const RECONNECT_BASE_MS = 500;
const RECONNECT_MAX_MS = 8000;
const RECONNECT_CLOSE_CODES = new Set([1001, 1006, 1013]);

@Injectable({ providedIn: 'root' })
export class RpcClientService {
  readonly connected = signal(false);
  readonly draining = signal(false);
  readonly reconnecting = signal(false);
  readonly lastSeq = signal(0);
  readonly lastEvent = signal<RpcEvent | null>(null);
  readonly lastWarning = signal<string | null>(null);
  readonly resyncRequired = signal(0);

  private ws: WebSocket | null = null;
  private nextId = 1;
  private reconnectAttempts = 0;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private manualDisconnect = false;
  private pending = new Map<number, { resolve: (v: unknown) => void; reject: (e: unknown) => void }>();

  static resolveWsUrl(explicitOrBaseUrl?: string): string {
    if (explicitOrBaseUrl) {
      if (explicitOrBaseUrl.startsWith('ws://') || explicitOrBaseUrl.startsWith('wss://')) {
        return explicitOrBaseUrl;
      }
      const wsBase = explicitOrBaseUrl.replace(/^http/, 'ws').replace(/\/$/, '');
      return `${wsBase}/ws`;
    }
    return `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}/ws`;
  }

  connect(token: string, url?: string): void {
    this.manualDisconnect = false;
    this.clearReconnectTimer();
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      this.ws.close(1000, 'reconnect');
    }

    const wsUrl = RpcClientService.resolveWsUrl(url);
    const socket = new WebSocket(wsUrl, ['buddhi.rpc', `buddhi.session.${token}`]);
    this.ws = socket;

    socket.onopen = () => {
      if (this.ws !== socket) return;
      this.connected.set(true);
      this.draining.set(false);
      this.reconnecting.set(false);
      this.reconnectAttempts = 0;
      if (this.lastSeq() > 0) {
        void this.replayMissedEvents();
      }
    };

    socket.onclose = (ev) => {
      if (this.ws !== socket) return;
      this.connected.set(false);
      this.rejectAllPending(new Error(`WebSocket closed (${ev.code})`));
      if (!this.manualDisconnect && RECONNECT_CLOSE_CODES.has(ev.code)) {
        this.scheduleReconnect(token, wsUrl);
      } else {
        this.reconnecting.set(false);
      }
    };

    socket.onmessage = (msg) => {
      if (typeof msg.data !== 'string') return;
      let data: Record<string, unknown>;
      try {
        data = JSON.parse(msg.data) as Record<string, unknown>;
      } catch {
        return;
      }
      if (typeof data['id'] === 'number' && this.pending.has(data['id'])) {
        const entry = this.pending.get(data['id'])!;
        this.pending.delete(data['id']);
        if (data['error']) {
          const err = data['error'] as { code?: number; message?: string };
          if (err.code === -32000) this.draining.set(true);
          entry.reject(err);
        } else {
          entry.resolve(data['result']);
        }
      } else if (typeof data['method'] === 'string') {
        if (data['method'] === 'server.ping') {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ jsonrpc: '2.0', method: 'client.pong', params: {} }));
          }
          return;
        }
        const params = (data['params'] as Record<string, unknown>) ?? {};
        if (data['method'] === 'server.warning') {
          const msgText =
            typeof params['message'] === 'string'
              ? params['message']
              : typeof params['warning'] === 'string'
                ? params['warning']
                : null;
          if (msgText) {
            this.lastWarning.set(msgText);
          }
        }
        this.emitNotification(data['method'], params);
      }
    };
  }

  disconnect(): void {
    this.manualDisconnect = true;
    this.clearReconnectTimer();
    this.reconnecting.set(false);
    if (this.ws) {
      this.ws.close(1000, 'client disconnect');
      this.ws = null;
    }
    this.connected.set(false);
    this.rejectAllPending(new Error('WebSocket disconnected'));
  }

  clearWarning(): void {
    this.lastWarning.set(null);
  }

  private scheduleReconnect(token: string, wsUrl: string): void {
    this.clearReconnectTimer();
    this.reconnecting.set(true);
    const delay = Math.min(RECONNECT_BASE_MS * 2 ** this.reconnectAttempts, RECONNECT_MAX_MS);
    this.reconnectAttempts += 1;
    this.reconnectTimer = setTimeout(() => {
      if (!this.manualDisconnect) {
        this.connect(token, wsUrl);
      }
    }, delay);
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  private rejectAllPending(error: Error): void {
    for (const [, entry] of this.pending) {
      entry.reject(error);
    }
    this.pending.clear();
  }

  private emitNotification(method: string, params: Record<string, unknown>): void {
    if (typeof params['seq'] === 'number') {
      this.lastSeq.set(Math.max(this.lastSeq(), params['seq']));
    }
    this.lastEvent.set({ method, params });
  }

  private async replayMissedEvents(): Promise<void> {
    try {
      const res = await this.call<ReplayResponse>('event/replay', {
        after_seq: this.lastSeq(),
      });
      if (res?.gap_detected) {
        this.resyncRequired.update((v) => v + 1);
      }
      for (const ev of res?.events ?? []) {
        const params = { ...(ev.params ?? {}) };
        if (typeof ev.seq === 'number') {
          params['seq'] = ev.seq;
        }
        this.emitNotification(ev.method, params);
      }
    } catch {
      this.resyncRequired.update((v) => v + 1);
    }
  }

  call<T = unknown>(method: string, params: Record<string, unknown> = {}): Promise<T> {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      return Promise.reject(new Error('WebSocket not connected'));
    }
    const id = this.nextId++;
    return new Promise<T>((resolve, reject) => {
      this.pending.set(id, {
        resolve: (v) => resolve(v as T),
        reject,
      });
      this.ws!.send(JSON.stringify({ jsonrpc: '2.0', id, method, params }));
    });
  }
}
