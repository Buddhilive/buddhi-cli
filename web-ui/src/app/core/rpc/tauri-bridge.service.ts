import { Injectable, signal } from '@angular/core';
import type { SidecarLifecycleState } from './rpc.types';

interface TauriEventApi {
  listen?: (
    event: string,
    handler: (payload: { payload?: unknown }) => void,
  ) => Promise<() => void>;
}

interface TauriWindow extends Window {
  __TAURI_INTERNALS__?: unknown;
  __TAURI__?: {
    event?: TauriEventApi;
  };
}

@Injectable({ providedIn: 'root' })
export class TauriBridgeService {
  readonly isTauri = signal<boolean>(false);
  readonly sidecarState = signal<SidecarLifecycleState>('idle');
  readonly sidecarDetail = signal<string>('');

  private unlisteners: (() => void)[] = [];

  async init(onReady?: () => void): Promise<void> {
    if (typeof window === 'undefined') return;
    const win = window as TauriWindow;
    if (!('__TAURI_INTERNALS__' in win)) return;

    this.isTauri.set(true);
    const listen = win.__TAURI__?.event?.listen;
    if (!listen) return;

    const u1 = await listen('sidecar:starting', () => {
      this.sidecarState.set('starting');
      this.sidecarDetail.set('Starting local Buddhi daemon...');
    });
    const u2 = await listen('sidecar:ready', () => {
      this.sidecarState.set('ready');
      this.sidecarDetail.set('Local daemon ready.');
      onReady?.();
    });
    const u3 = await listen('sidecar:error', (ev) => {
      this.sidecarState.set('error');
      this.sidecarDetail.set(typeof ev.payload === 'string' ? ev.payload : 'Sidecar failed.');
    });
    this.unlisteners = [u1, u2, u3];
  }

  dispose(): void {
    for (const un of this.unlisteners) {
      un();
    }
    this.unlisteners = [];
  }
}
