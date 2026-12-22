import { beforeEach, describe, expect, it, vi } from 'vitest';
import { TicketAuthService } from './ticket-auth.service';

describe('TicketAuthService', () => {
  beforeEach(() => {
    sessionStorage.clear();
    window.history.replaceState(null, '', '/');
  });

  it('extracts and strips #ticket= from the URL hash', () => {
    window.history.replaceState(null, '', '/#ticket=abc123');
    const svc = new TicketAuthService();
    const ticket = svc.extractAndStripTicket();
    expect(ticket).toBe('abc123');
    expect(window.location.hash).toBe('');
  });

  it('exchanges ticket once and stores session token in sessionStorage', async () => {
    window.history.replaceState(null, '', '/#ticket=one-time');
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ sessionToken: 'sess-xyz' }),
    });
    vi.stubGlobal('fetch', fetchMock);
    const svc = new TicketAuthService();
    const token = await svc.exchangeTicket('http://127.0.0.1:7420');
    expect(token).toBe('sess-xyz');
    expect(sessionStorage.getItem('buddhi-session')).toBe('sess-xyz');
    expect(fetchMock).toHaveBeenCalledTimes(1);
    vi.unstubAllGlobals();
  });
});
