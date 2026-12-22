import { describe, expect, it } from 'vitest';
import { RpcClientService } from './rpc-client.service';

describe('RpcClientService', () => {
  it('starts disconnected and not draining', () => {
    const svc = new RpcClientService();
    expect(svc.connected()).toBe(false);
    expect(svc.draining()).toBe(false);
    expect(svc.lastSeq()).toBe(0);
  });

  it('rejects call when WebSocket is not connected', async () => {
    const svc = new RpcClientService();
    await expect(svc.call('daemon.health')).rejects.toThrow('WebSocket not connected');
  });
});
