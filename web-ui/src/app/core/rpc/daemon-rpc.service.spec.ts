import { TestBed } from '@angular/core/testing';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { DaemonRpcService } from './daemon-rpc.service';

describe('DaemonRpcService', () => {
  let service: DaemonRpcService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(DaemonRpcService);
    vi.restoreAllMocks();
  });

  it('transitions to connected when /health succeeds and updates token gauge', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          status: 'ok',
          draining: false,
          pid: 123,
          workspace: '/repo',
          instance_id: 'abc',
          litert_available: true,
          litert_detail: 'ready',
          model: 'gemma-4-e4b',
          active_tasks: 0,
          ws_clients: 1,
          db_path: '/repo/.buddhi/core.db',
          max_token_budget: 8000,
          active_tokens: 5600,
        }),
      }),
    );

    await service.connect();
    expect(service.connectionState()).toBe('connected');
    expect(service.activeTokens()).toBe(5600);
    expect(service.contextPressure()).toBe('warning');
  });

  it('transitions to disconnected on health failure and recovers on retry', async () => {
    const fetchMock = vi.fn().mockRejectedValueOnce(new Error('ECONNREFUSED'));
    vi.stubGlobal('fetch', fetchMock);

    await service.connect();
    expect(service.connectionState()).toBe('disconnected');
    expect(service.lastError()).toContain('ECONNREFUSED');

    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        status: 'ok',
        draining: false,
        pid: 123,
        workspace: '/repo',
        instance_id: 'abc',
        litert_available: false,
        litert_detail: 'missing',
        model: 'gemma-4-e4b',
        active_tasks: 0,
        ws_clients: 0,
        db_path: '/repo/.buddhi/core.db',
        max_token_budget: 8000,
        active_tokens: 0,
      }),
    });

    await service.retry();
    expect(service.connectionState()).toBe('connected');
  });

  it('updates stream events, warnings, and flush threshold from WS frames', () => {
    service.handleWsFrame(
      JSON.stringify({
        jsonrpc: '2.0',
        method: 'task.stream',
        params: { task_id: 't1', phase: 'tool', token_usage: 7600, log_line: 'editing' },
      }),
    );
    expect(service.contextPressure()).toBe('flush');
    expect(service.streamEvents().length).toBe(1);

    service.handleWsFrame(
      JSON.stringify({
        jsonrpc: '2.0',
        method: 'server.warning',
        params: { code: 'CTX_HIGH', message: 'Near limit', active_tokens: 7700 },
      }),
    );
    expect(service.warnings().length).toBe(1);
    expect(service.activeTokens()).toBe(7700);
  });
});
