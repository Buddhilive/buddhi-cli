import { Injectable, signal } from '@angular/core';

export interface RpcEvent {
  method: string;
  params: Record<string, unknown>;
}

@Injectable({ providedIn: 'root' })
export class RpcClientService {
  readonly connected = signal(false);
  readonly draining = signal(false);
  readonly lastSeq = signal(0);
  readonly lastEvent = signal<RpcEvent | null>(null);
  private ws: WebSocket | null = null;
  private nextId = 1;
  private pending = new Map<number, { resolve: (v: unknown) => void; reject: (e: unknown) => void }>();

  connect(token: string, url?: string): void {
    const wsUrl =
      url ??
      `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}/ws`;
    this.ws = new WebSocket(wsUrl, ['buddhi.rpc', `buddhi.session.${token}`]);
    this.ws.onopen = () => {
      this.connected.set(true);
      if (this.lastSeq() > 0) {
        void this.call('event/replay', { after_seq: this.lastSeq() });
      }
    };
    this.ws.onclose = (ev) => {
      this.connected.set(false);
      if (ev.code === 1013) {
        setTimeout(() => this.connect(token, wsUrl), 500);
      }
    };
    this.ws.onmessage = (msg) => {
      if (typeof msg.data !== 'string') return;
      const data = JSON.parse(msg.data) as Record<string, unknown>;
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
        const params = (data['params'] as Record<string, unknown>) ?? {};
        if (typeof params['seq'] === 'number') {
          this.lastSeq.set(Math.max(this.lastSeq(), params['seq']));
        }
        this.lastEvent.set({ method: data['method'], params });
      }
    };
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
