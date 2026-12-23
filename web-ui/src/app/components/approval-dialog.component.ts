import { Component, inject } from '@angular/core';
import { LucideShieldAlert } from '@lucide/angular';
import { RpcClientService } from '../core/rpc/rpc-client.service';
import type { ApprovalRecord } from '../core/rpc/rpc.types';
import { WorkspaceStoreService } from '../core/state/workspace-store.service';
import { LkBadge } from './ui/badge';
import { LkButton } from './ui/button';
import {
  LkDialog,
  LkDialogContent,
  LkDialogDescription,
  LkDialogFooter,
  LkDialogHeader,
  LkDialogTitle,
} from './ui/dialog';

export type ApprovalDecision = 'denied' | 'approved_once' | 'approved_session';

@Component({
  selector: 'app-approval-dialog',
  imports: [
    LucideShieldAlert,
    LkDialog,
    LkDialogContent,
    LkDialogHeader,
    LkDialogTitle,
    LkDialogDescription,
    LkDialogFooter,
    LkButton,
    LkBadge,
  ],
  template: `
    @if (store.pendingApproval(); as approval) {
      <lk-dialog
        [open]="true"
        (openChange)="onOpenChange($event, approval)"
      >
        <lk-dialog-content class="max-w-lg">
          <lk-dialog-header>
            <div class="flex items-center gap-2">
              <svg lucideShieldAlert class="size-4 text-primary" aria-hidden="true" />
              <h2 lkDialogTitle>Tool Approval Required</h2>
            </div>
            <p lkDialogDescription>
              Review the tool call arguments before granting execution permission.
            </p>
          </lk-dialog-header>

          <div class="space-y-3 text-sm">
            <div class="flex flex-wrap items-center gap-2">
              <span class="font-mono font-semibold">{{ approval.tool_name }}</span>
              <span
                lkBadge
                [variant]="approval.risk_level === 'high_risk' ? 'destructive' : 'secondary'"
              >
                {{ approval.risk_level }}
              </span>
            </div>
            <pre class="max-h-56 overflow-auto rounded-md border border-border bg-muted p-3 font-mono text-xs">{{ approval.args_summary }}</pre>
          </div>

          <lk-dialog-footer class="gap-2">
            <button lkButton type="button" variant="outline" (click)="decide(approval, 'denied')">
              Deny
            </button>
            <button lkButton type="button" variant="secondary" (click)="decide(approval, 'approved_session')">
              Allow Session
            </button>
            <button lkButton type="button" variant="default" (click)="decide(approval, 'approved_once')">
              Allow Once
            </button>
          </lk-dialog-footer>
        </lk-dialog-content>
      </lk-dialog>
    }
  `,
})
export class ApprovalDialogComponent {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);

  protected onOpenChange(isOpen: boolean, approval: ApprovalRecord): void {
    if (!isOpen) {
      void this.decide(approval, 'denied');
    }
  }

  protected async decide(approval: ApprovalRecord, decision: ApprovalDecision): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('approval/respond', {
      approval_id: approval.id,
      decision,
      turn_id: approval.turn_id ?? null,
      call_id: approval.call_id ?? null,
      args_hash: approval.args_hash ?? null,
    });
    await this.store.refreshApprovals();
  }
}
