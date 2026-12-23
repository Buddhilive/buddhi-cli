import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { LucideChevronDown, LucideRefreshCw, LucideShieldAlert } from '@lucide/angular';
import { LkBadge } from '../../components/ui/badge';
import { LkButton } from '../../components/ui/button';
import {
  LkCard,
  LkCardContent,
  LkCardDescription,
  LkCardHeader,
  LkCardTitle,
} from '../../components/ui/card';
import {
  LkCollapsible,
  LkCollapsibleContent,
  LkCollapsibleTrigger,
} from '../../components/ui/collapsible';
import { LkTabs, LkTabsContent, LkTabsList, LkTabsTrigger } from '../../components/ui/tabs';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import type { ApprovalRecord } from '../../core/rpc/rpc.types';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { AppHeaderComponent } from '../shell/app-header.component';

@Component({
  selector: 'app-approvals-page',
  imports: [
    LucideChevronDown,
    LucideRefreshCw,
    LucideShieldAlert,
    AppHeaderComponent,
    LkBadge,
    LkButton,
    LkCard,
    LkCardHeader,
    LkCardTitle,
    LkCardDescription,
    LkCardContent,
    LkCollapsible,
    LkCollapsibleContent,
    LkCollapsibleTrigger,
    LkTabs,
    LkTabsContent,
    LkTabsList,
    LkTabsTrigger,
  ],
  host: {
    class: 'flex h-full min-h-0 flex-col bg-background text-foreground',
  },
  template: `
    <app-header pageTitle="Approvals" />

    <div class="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
      <div class="mx-auto flex max-w-4xl flex-col gap-6">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div class="space-y-1">
            <h1 class="text-2xl font-semibold tracking-tight">Approvals</h1>
            <p class="text-sm text-muted-foreground">
              Pending and resolved tool permission decisions.
            </p>
          </div>
          <button lkButton type="button" variant="outline" size="sm" (click)="store.refreshApprovals()">
            <svg lucideRefreshCw class="size-4" aria-hidden="true" />
            Refresh
          </button>
        </div>

        <lk-tabs [value]="activeTab()" (valueChange)="activeTab.set($event)" class="space-y-4">
          <lk-tabs-list aria-label="Approval status filter">
            <button lkTabsTrigger value="pending">Pending ({{ pendingApprovals().length }})</button>
            <button lkTabsTrigger value="resolved">Resolved ({{ resolvedApprovals().length }})</button>
          </lk-tabs-list>

          <lk-tabs-content value="pending" class="space-y-3">
            @for (a of pendingApprovals(); track a.id) {
              <section lkCard>
                <div lkCardHeader>
                  <div class="flex flex-wrap items-center justify-between gap-2">
                    <div class="flex items-center gap-2">
                      <svg lucideShieldAlert class="size-4 text-primary" aria-hidden="true" />
                      <h2 lkCardTitle class="font-mono text-sm">{{ a.tool_name }}</h2>
                    </div>
                    <div class="flex gap-1.5">
                      <span lkBadge variant="default">{{ a.status }}</span>
                      <span lkBadge [variant]="a.risk_level === 'high_risk' ? 'destructive' : 'secondary'">
                        {{ a.risk_level }}
                      </span>
                    </div>
                  </div>
                  <p lkCardDescription class="font-mono text-xs">{{ a.created_at }}</p>
                </div>
                <div lkCardContent class="space-y-3">
                  <pre class="overflow-x-auto rounded-md border border-border bg-muted p-3 font-mono text-xs">{{ a.args_summary }}</pre>
                  <div class="flex flex-wrap gap-2">
                    <button lkButton type="button" variant="outline" size="sm" (click)="respond(a, 'denied')">
                      Deny
                    </button>
                    <button lkButton type="button" variant="secondary" size="sm" (click)="respond(a, 'approved_session')">
                      Allow Session
                    </button>
                    <button lkButton type="button" size="sm" (click)="respond(a, 'approved_once')">
                      Allow Once
                    </button>
                  </div>
                </div>
              </section>
            } @empty {
              <section lkCard>
                <div lkCardHeader>
                  <h2 lkCardTitle>Queue empty</h2>
                  <p lkCardDescription>No pending tool approvals require attention.</p>
                </div>
              </section>
            }
          </lk-tabs-content>

          <lk-tabs-content value="resolved" class="space-y-3">
            @for (a of resolvedApprovals(); track a.id) {
              <section lkCard>
                <div lkCardContent class="py-3">
                  <lk-collapsible [open]="false">
                    <button
                      lkCollapsibleTrigger
                      type="button"
                      class="flex w-full items-center justify-between gap-2 text-left text-xs"
                    >
                      <span class="font-mono font-medium">{{ a.tool_name }}</span>
                      <div class="flex items-center gap-2">
                        <span lkBadge [variant]="a.status === 'denied' ? 'destructive' : 'secondary'">
                          {{ a.status }}
                        </span>
                        <span lkBadge variant="outline">{{ a.risk_level }}</span>
                        <svg lucideChevronDown class="size-3.5 text-muted-foreground" aria-hidden="true" />
                      </div>
                    </button>
                    <lk-collapsible-content class="mt-2 border-t border-border pt-2">
                      <pre class="overflow-x-auto rounded bg-muted p-2 font-mono text-[11px]">{{ a.args_summary }}</pre>
                    </lk-collapsible-content>
                  </lk-collapsible>
                </div>
              </section>
            } @empty {
              <section lkCard>
                <div lkCardHeader>
                  <h2 lkCardTitle>No resolved approvals</h2>
                  <p lkCardDescription>Completed tool permission decisions will appear here.</p>
                </div>
              </section>
            }
          </lk-tabs-content>
        </lk-tabs>
      </div>
    </div>
  `,
})
export class ApprovalsPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);

  protected readonly activeTab = signal('pending');
  protected readonly pendingApprovals = computed(() =>
    this.store.approvals().filter((a) => a.status === 'pending'),
  );
  protected readonly resolvedApprovals = computed(() =>
    this.store.approvals().filter((a) => a.status !== 'pending'),
  );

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
