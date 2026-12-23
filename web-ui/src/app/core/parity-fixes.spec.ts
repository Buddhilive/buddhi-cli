import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { RpcClientService } from './rpc/rpc-client.service';

const approvalDialog = readFileSync(
  resolve(__dirname, '../components/approval-dialog.component.ts'),
  'utf-8',
);
const approvalsPage = readFileSync(
  resolve(__dirname, '../features/approvals/approvals-page.component.ts'),
  'utf-8',
);
const modelsPage = readFileSync(
  resolve(__dirname, '../features/models/models-page.component.ts'),
  'utf-8',
);
const dialogComp = readFileSync(
  resolve(__dirname, '../components/ui/dialog/dialog.ts'),
  'utf-8',
);
const appHtml = readFileSync(resolve(__dirname, '../app.html'), 'utf-8');

describe('Buddhi Parity Fixes (WebUI)', () => {
  it('uses canonical backend approval decision values', () => {
    for (const src of [approvalDialog, approvalsPage]) {
      expect(src).toContain("'denied'");
      expect(src).toContain("'approved_once'");
      expect(src).toContain("'approved_session'");
      expect(src).not.toContain("'allow_once'");
      expect(src).not.toContain("'allow_session'");
    }
  });

  it('renders ModelEntry objects instead of raw {{ m }}', () => {
    expect(modelsPage).toContain('m.name');
    expect(modelsPage).not.toContain('{{ m }}');
  });

  it('resolves loopback HTTP daemon URL to WebSocket URL for Desktop', () => {
    expect(RpcClientService.resolveWsUrl('http://127.0.0.1:7420')).toBe('ws://127.0.0.1:7420/ws');
    expect(RpcClientService.resolveWsUrl('ws://127.0.0.1:7420/ws')).toBe('ws://127.0.0.1:7420/ws');
  });

  it('uses native modal dialog, aria-labelledby, LkSidebarProvider, and LkToaster', () => {
    expect(dialogComp).toContain('<dialog');
    expect(dialogComp).toContain('syncDialogOpenState');
    expect(dialogComp).toContain('aria-labelledby');
    expect(appHtml).toContain('<lk-sidebar-provider');
    expect(appHtml).toContain('<lk-toaster />');
  });
});
