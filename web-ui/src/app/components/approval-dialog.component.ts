import { Component, inject } from '@angular/core';
import { RpcClientService } from '../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../core/state/workspace-store.service';
import { LkBadgeComponent } from './ui/badge.component';
import { LkButtonComponent } from './ui/button.component';
import { LkDialogComponent } from './ui/dialog.component';

@Component({
  selector: 'app-approval-dialog',
  imports: [LkDialogComponent, LkButtonComponent, LkBadgeComponent],
  template: `
    @if (store.pendingApproval(); as approval) {
      <lk-dialog
        [open]="true"
        label="Tool Approval Required"
        (closed)="decide(approval.id, 'deny')"
      >
        <div class="space-y-3 text-sm">
          <div class="flex items-center gap-2">
            <span class="font-semibold">{{ approval.tool_name }}</span>
            <lk-badge [tone]="approval.risk_level === 'high_risk' ? 'danger' : 'accent'">
              {{ approval.risk_level }}
            </lk-badge>
          </div>
          <pre class="overflow-x-auto rounded border bg-[var(--muted)] p-2 text-xs">{{ approval.args_summary }}</pre>
          <div class="flex flex-wrap justify-end gap-2 pt-2">
            <lk-button variant="outline" (click)="decide(approval.id, 'deny')">Deny</lk-button>
            <lk-button variant="secondary" (click)="decide(approval.id, 'allow_session')">Allow Session</lk-button>
            <lk-button variant="primary" (click)="decide(approval.id, 'allow_once')">Allow Once</lk-button>
          </div>
        </div>
      </lk-dialog>
    }
  `,
})
export class ApprovalDialogComponent {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);

  protected async decide(approvalId: string, decision: string): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('approval/respond', { approval_id: approvalId, decision });
    await this.store.refreshApprovals();
  }
}
