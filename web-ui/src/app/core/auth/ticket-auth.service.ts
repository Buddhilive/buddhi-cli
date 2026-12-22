import { Injectable, signal } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class TicketAuthService {
  readonly sessionToken = signal<string | null>(null);

  extractAndStripTicket(): string | null {
    if (typeof window === 'undefined') return null;
    const hash = window.location.hash;
    if (!hash || !hash.includes('ticket=')) return null;
    const params = new URLSearchParams(hash.slice(1));
    const ticket = params.get('ticket');
    window.history.replaceState(null, '', window.location.pathname + window.location.search);
    return ticket;
  }

  async exchangeTicket(baseUrl = ''): Promise<string | null> {
    const ticket = this.extractAndStripTicket();
    if (!ticket) {
      const cached =
        typeof sessionStorage !== 'undefined' ? sessionStorage.getItem('buddhi-session') : null;
      this.sessionToken.set(cached);
      return cached;
    }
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
}
