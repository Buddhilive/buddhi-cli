import { Injectable, signal } from '@angular/core';
import type { SidecarStatus } from '../rpc/rpc.types';

interface TauriDaemonSession {
  daemon_url: string;
  ticket: string | null;
  state: SidecarStatus['state'];
}

@Injectable({ providedIn: 'root' })
export class TicketAuthService {
  readonly sessionToken = signal<string | null>(null);
  readonly daemonBaseUrl = signal<string>('');
  readonly isDesktop = signal<boolean>(false);
  readonly sidecarStatus = signal<SidecarStatus | null>(null);

  static detectTauri(): boolean {
    return typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;
  }

  extractAndStripTicket(): string | null {
    if (typeof window === 'undefined') return null;
    const hash = window.location.hash;
    if (!hash || !hash.includes('ticket=')) return null;
    const params = new URLSearchParams(hash.slice(1));
    const ticket = params.get('ticket');
    window.history.replaceState(null, '', window.location.pathname + window.location.search);
    return ticket;
  }

  async exchangeRawTicket(ticket: string, baseUrl = ''): Promise<string | null> {
    const resp = await fetch(`${baseUrl}/auth/exchange`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ticket }),
    });
    if (!resp.ok) return null;
    const data = (await resp.json()) as { sessionToken?: string };
    const token = data.sessionToken ?? null;
    this.sessionToken.set(token);
    if (token && typeof sessionStorage !== 'undefined') {
      sessionStorage.setItem('buddhi-session', token);
    }
    return token;
  }

  async exchangeTicket(baseUrl = ''): Promise<string | null> {
    if (TicketAuthService.detectTauri()) {
      this.isDesktop.set(true);
      return this.exchangeDesktopSession();
    }
    const ticket = this.extractAndStripTicket();
    if (!ticket) {
      const cached =
        typeof sessionStorage !== 'undefined' ? sessionStorage.getItem('buddhi-session') : null;
      this.sessionToken.set(cached);
      return cached;
    }
    return this.exchangeRawTicket(ticket, baseUrl);
  }

  async exchangeDesktopSession(): Promise<string | null> {
    try {
      const { invoke } = await import('@tauri-apps/api/core');
      const session = await invoke<TauriDaemonSession>('get_daemon_session');
      if (session?.daemon_url) {
        this.daemonBaseUrl.set(session.daemon_url);
      }
      this.sidecarStatus.set({
        state: session.state,
        generation: 0,
        daemon_url: session.daemon_url,
      });
      if (session?.ticket) {
        return this.exchangeRawTicket(session.ticket, session.daemon_url);
      }
      return null;
    } catch {
      return null;
    }
  }

  async subscribeDesktopEvents(onReady: (token: string, baseUrl: string) => void): Promise<void> {
    if (!TicketAuthService.detectTauri()) return;
    try {
      const { listen } = await import('@tauri-apps/api/event');
      await listen<SidecarStatus>('sidecar://state-changed', async (event) => {
        this.sidecarStatus.set(event.payload);
        if (event.payload.daemon_url) {
          this.daemonBaseUrl.set(event.payload.daemon_url);
        }
        if (event.payload.state === 'ready') {
          const token = await this.exchangeDesktopSession();
          if (token) {
            onReady(token, this.daemonBaseUrl());
          }
        }
      });
    } catch {
      // Non-Tauri or test runtime
    }
  }

  async refreshSidecarStatus(): Promise<SidecarStatus | null> {
    if (!TicketAuthService.detectTauri()) return null;
    try {
      const { invoke } = await import('@tauri-apps/api/core');
      const st = await invoke<SidecarStatus>('sidecar_status');
      this.sidecarStatus.set(st);
      return st;
    } catch {
      return null;
    }
  }

  async restartSidecar(): Promise<SidecarStatus | null> {
    if (!TicketAuthService.detectTauri()) return null;
    try {
      const { invoke } = await import('@tauri-apps/api/core');
      const st = await invoke<SidecarStatus>('sidecar_restart');
      this.sidecarStatus.set(st);
      return st;
    } catch {
      return null;
    }
  }
}
