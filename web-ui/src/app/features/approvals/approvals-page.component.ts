import { Component, OnInit, inject } from '@angular/core';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import type { ApprovalRecord } from '../../core/rpc/rpc.types';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkBadgeComponent } from '../../components/ui/badge.component';
import { LkButtonComponent } from '../../components/ui/button.component';
import { LkCardComponent } from '../../components/ui/card.component';

@Component({
  selector: 'app-approvals-page',
  imports: [LkCardComponent, LkButtonComponent, LkBadgeComponent],
  template: `
    <div class="space-y-4">
      <header class="flex items-center justify-between">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">Approvals</h1>
          <p class="text-xs text-[var(--muted-foreground)]">Pending and resolved tool permission decisions</p>
        </div>
        <lk-button variant="outline" size="sm" (click)="store.refreshApprovals()">Refresh</lk-button>
      </header>

      <div class="grid gap-3">
        @for (a of store.approvals(); track a.id) {
          <lk-card [heading]="a.tool_name">
            <div class="space-y-2 text-xs">
              <div class="flex flex-wrap items-center gap-2">
                <lk-badge [tone]="a.status === 'pending' ? 'primary' : 'neutral'">{{ a.status }}</lk-badge>
                <lk-badge [tone]="a.risk_level === 'high_risk' ? 'danger' : 'accent'">{{ a.risk_level }}</lk-badge>
              </div>
              <pre class="overflow-x-auto rounded bg-[var(--muted)] p-2">{{ a.args_summary }}</pre>
              @if (a.status === 'pending') {
                <div class="flex flex-wrap gap-2">
                  <lk-button variant="outline" size="sm" (click)="respond(a, 'denied')">Deny</lk-button>
                  <lk-button variant="secondary" size="sm" (click)="respond(a, 'approved_session')">Allow Session</lk-button>
                  <lk-button variant="primary" size="sm" (click)="respond(a, 'approved_once')">Allow Once</lk-button>
                </div>
              }
            </div>
          </lk-card>
        } @empty {
          <lk-card heading="Queue empty">
            <p class="text-sm text-[var(--muted-foreground)]">No tool approvals recorded yet.</p>
          </lk-card>
        }
      </div>
    </div>
  `,
})
export class ApprovalsPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);

  ngOnInit(): void {
    void this.store.refreshApprovals();
  }

  protected async respond(
    approval: ApprovalRecord,
    decision: 'denied' | 'approved_once' | 'approved_session',
  ): Promise<void> {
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
