import { TestBed } from '@angular/core/testing';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { TauriBridgeService } from './tauri-bridge.service';

describe('TauriBridgeService', () => {
  afterEach(() => {
    delete (window as unknown as Record<string, unknown>)['__TAURI_INTERNALS__'];
    delete (window as unknown as Record<string, unknown>)['__TAURI__'];
    TestBed.resetTestingModule();
  });

  it('no-ops safely outside the Tauri runtime', async () => {
    const service = TestBed.inject(TauriBridgeService);
    const onReady = vi.fn();
    await service.init(onReady);
    expect(service.isTauri()).toBe(false);
    expect(service.sidecarState()).toBe('idle');
    expect(onReady).not.toHaveBeenCalled();
  });

  it('subscribes to sidecar lifecycle events, invokes onReady, and cleans up on dispose', async () => {
    const handlers = new Map<string, (ev: { payload?: unknown }) => void>();
    const unlistens = [vi.fn(), vi.fn(), vi.fn()];
    let idx = 0;

    (window as unknown as Record<string, unknown>)['__TAURI_INTERNALS__'] = {};
    (window as unknown as Record<string, unknown>)['__TAURI__'] = {
      event: {
        listen: vi.fn(async (event: string, cb: (ev: { payload?: unknown }) => void) => {
          handlers.set(event, cb);
          return unlistens[idx++];
        }),
      },
    };

    const service = TestBed.inject(TauriBridgeService);
    const onReady = vi.fn();
    await service.init(onReady);

    expect(service.isTauri()).toBe(true);
    expect(handlers.size).toBe(3);

    handlers.get('sidecar:starting')?.({ payload: { detail: 'Starting daemon' } });
    expect(service.sidecarState()).toBe('starting');

    handlers.get('sidecar:ready')?.({ payload: { detail: 'Ready on :7420' } });
    expect(service.sidecarState()).toBe('ready');
    expect(onReady).toHaveBeenCalledTimes(1);

    handlers.get('sidecar:error')?.({ payload: 'Port busy' });
    expect(service.sidecarState()).toBe('error');
    expect(service.sidecarDetail()).toBe('Port busy');

    service.dispose();
    for (const unlisten of unlistens) {
      expect(unlisten).toHaveBeenCalledTimes(1);
    }
  });
});
