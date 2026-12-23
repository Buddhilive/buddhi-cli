import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  LucideHistory,
  LucidePause,
  LucidePlay,
  LucideRefreshCw,
  LucideTrash2,
} from '@lucide/angular';
import {
  LkAlertDialog,
  LkAlertDialogAction,
  LkAlertDialogCancel,
  LkAlertDialogContent,
  LkAlertDialogDescription,
  LkAlertDialogFooter,
  LkAlertDialogHeader,
  LkAlertDialogTitle,
} from '../../components/ui/alert-dialog';
import { LkBadge } from '../../components/ui/badge';
import { LkButton } from '../../components/ui/button';
import {
  LkCard,
  LkCardContent,
  LkCardDescription,
  LkCardHeader,
  LkCardTitle,
} from '../../components/ui/card';
import { LkInput } from '../../components/ui/input';
import { LkLabel } from '../../components/ui/label';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import type { AutomationRecord, AutomationRunRecord } from '../../core/rpc/rpc.types';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkToastService } from '../../services/toast.service';
import { AppHeaderComponent } from '../shell/app-header.component';

@Component({
  selector: 'app-automations-page',
  imports: [
    FormsModule,
    LucideHistory,
    LucidePause,
    LucidePlay,
    LucideRefreshCw,
    LucideTrash2,
    AppHeaderComponent,
    LkAlertDialog,
    LkAlertDialogContent,
    LkAlertDialogHeader,
    LkAlertDialogTitle,
    LkAlertDialogDescription,
    LkAlertDialogFooter,
    LkAlertDialogCancel,
    LkAlertDialogAction,
    LkBadge,
    LkButton,
    LkCard,
    LkCardHeader,
    LkCardTitle,
    LkCardDescription,
    LkCardContent,
    LkInput,
    LkLabel,
  ],
  host: {
    class: 'flex h-full min-h-0 flex-col bg-background text-foreground',
  },
  template: `
    <app-header pageTitle="Automations" />

    <div class="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
      <div class="mx-auto flex max-w-5xl flex-col gap-6">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div class="space-y-1">
            <h1 class="text-2xl font-semibold tracking-tight">Scheduled Automations</h1>
            <p class="text-sm text-muted-foreground">
              Cron and interval local agent jobs persisted in SQLite.
            </p>
          </div>
          <button lkButton type="button" variant="outline" size="sm" (click)="store.refreshAutomations()">
            <svg lucideRefreshCw class="size-4" aria-hidden="true" />
            Refresh
          </button>
        </div>

        <section lkCard>
          <div lkCardHeader>
            <h2 lkCardTitle>Create Automation</h2>
            <p lkCardDescription>Configure a local cron or interval schedule.</p>
          </div>
          <div lkCardContent>
            <form class="space-y-3" (ngSubmit)="create()">
              <div class="grid gap-3 sm:grid-cols-4">
                <div class="space-y-1.5 sm:col-span-2">
                  <label lkLabel for="auto-name">Name</label>
                  <input lkInput id="auto-name" name="name" [(ngModel)]="name" placeholder="Nightly test check" class="w-full" />
                </div>
                <div class="space-y-1.5">
                  <label lkLabel for="auto-kind">Schedule Kind</label>
                  <select
                    id="auto-kind"
                    name="scheduleKind"
                    [(ngModel)]="scheduleKind"
                    class="h-9 w-full rounded-md border border-input bg-background px-3 text-sm text-foreground"
                  >
                    <option value="cron">cron</option>
                    <option value="interval">interval</option>
                  </select>
                </div>
                <div class="space-y-1.5">
                  <label lkLabel for="auto-expr">Expression</label>
                  <input lkInput id="auto-expr" name="expr" [(ngModel)]="expr" placeholder="0 * * * *" class="w-full font-mono text-xs" />
                </div>
              </div>
              <div class="flex flex-col gap-3 sm:flex-row sm:items-end">
                <div class="flex-1 space-y-1.5">
                  <label lkLabel for="auto-payload">Prompt / Payload</label>
                  <input
                    lkInput
                    id="auto-payload"
                    name="targetPayload"
                    [(ngModel)]="targetPayload"
                    placeholder="Optional prompt to run when triggered..."
                    class="w-full text-xs"
                  />
                </div>
                <button lkButton type="submit" [disabled]="!name.trim() || !expr.trim() || !rpc.connected()">
                  Create
                </button>
              </div>
            </form>
          </div>
        </section>

        <div class="grid gap-4">
          @for (a of store.automations(); track a.id) {
            <section lkCard>
              <div lkCardHeader>
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <h2 lkCardTitle class="text-base">{{ a.name }}</h2>
                  <span lkBadge [variant]="a.enabled ? 'secondary' : 'outline'">
                    {{ a.enabled ? 'Enabled' : 'Paused' }}
                  </span>
                </div>
                <p lkCardDescription class="font-mono text-xs">
                  {{ a.schedule_kind }}: {{ a.schedule_expr }} · Last: {{ a.last_status ?? 'never' }}
                </p>
              </div>
              <div lkCardContent class="space-y-3">
                <div class="flex flex-wrap gap-2">
                  <button lkButton type="button" variant="outline" size="sm" (click)="toggle(a.id, !a.enabled)">
                    @if (a.enabled) {
                      <svg lucidePause class="size-3.5" aria-hidden="true" />
                      Pause
                    } @else {
                      <svg lucidePlay class="size-3.5" aria-hidden="true" />
                      Enable
                    }
                  </button>
                  <button lkButton type="button" size="sm" (click)="runNow(a.id)">
                    <svg lucidePlay class="size-3.5" aria-hidden="true" />
                    Run Now
                  </button>
                  <button lkButton type="button" variant="outline" size="sm" (click)="loadRuns(a.id)">
                    <svg lucideHistory class="size-3.5" aria-hidden="true" />
                    Runs
                  </button>
                  <button lkButton type="button" variant="destructive" size="sm" (click)="requestDelete(a)">
                    <svg lucideTrash2 class="size-3.5" aria-hidden="true" />
                    Delete
                  </button>
                </div>

                @if (runsById()[a.id]; as runs) {
                  <div class="rounded-md border border-border bg-muted/40 p-2.5 text-xs space-y-1">
                    @for (r of runs; track $index) {
                      <div class="flex items-center justify-between gap-2">
                        <span class="font-mono">{{ r.started_at || 'run' }}</span>
                        <span lkBadge variant="outline">{{ r.status || 'unknown' }}</span>
                      </div>
                    } @empty {
                      <p class="text-muted-foreground">No execution history recorded yet.</p>
                    }
                  </div>
                }
              </div>
            </section>
          } @empty {
            <section lkCard>
              <div lkCardHeader>
                <h2 lkCardTitle>No automations configured</h2>
                <p lkCardDescription>Create one above or via <code>buddhi automation create</code>.</p>
              </div>
            </section>
          }
        </div>
      </div>
    </div>

    <lk-alert-dialog [open]="deleteOpen()" (openChange)="deleteOpen.set($event)">
      <lk-alert-dialog-content>
        <lk-alert-dialog-header>
          <h2 lkAlertDialogTitle>Delete automation?</h2>
          <p lkAlertDialogDescription>
            Remove <strong>{{ deleteTarget()?.name }}</strong> permanently.
          </p>
        </lk-alert-dialog-header>
        <lk-alert-dialog-footer>
          <button lkAlertDialogCancel type="button">Cancel</button>
          <button lkAlertDialogAction type="button" variant="destructive" (click)="confirmDelete()">
            Delete
          </button>
        </lk-alert-dialog-footer>
      </lk-alert-dialog-content>
    </lk-alert-dialog>
  `,
})
export class AutomationsPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  protected readonly rpc = inject(RpcClientService);
  private readonly toast = inject(LkToastService);

  protected name = '';
  protected scheduleKind: 'cron' | 'interval' = 'cron';
  protected expr = '0 * * * *';
  protected targetPayload = '';

  protected readonly runsById = signal<Record<string, AutomationRunRecord[]>>({});
  protected readonly deleteOpen = signal(false);
  protected readonly deleteTarget = signal<AutomationRecord | null>(null);

  ngOnInit(): void {
    void this.store.refreshAutomations();
  }

  protected async create(): Promise<void> {
    if (!this.rpc.connected() || !this.name.trim()) return;
    await this.rpc.call('automation/create', {
      name: this.name.trim(),
      schedule_kind: this.scheduleKind,
      schedule_expr: this.expr.trim(),
      target_kind: 'prompt',
      ...(this.targetPayload.trim() ? { target_payload: { prompt: this.targetPayload.trim() } } : {}),
    });
    this.name = '';
    this.targetPayload = '';
    await this.store.refreshAutomations();
    this.toast.success('Automation created');
  }

  protected async toggle(id: string, enabled: boolean): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('automation/toggle', { automation_id: id, enabled });
    await this.store.refreshAutomations();
  }

  protected async runNow(id: string): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('automation/run', { automation_id: id });
    await this.store.refreshAutomations();
    this.toast.info('Automation triggered');
  }

  protected async loadRuns(id: string): Promise<void> {
    if (!this.rpc.connected()) return;
    const res = await this.rpc.call<{ runs?: AutomationRunRecord[] }>('automation/runs', {
      automation_id: id,
    });
    this.runsById.update((map) => ({ ...map, [id]: res.runs ?? [] }));
  }

  protected requestDelete(record: AutomationRecord): void {
    this.deleteTarget.set(record);
    this.deleteOpen.set(true);
  }

  protected async confirmDelete(): Promise<void> {
    const target = this.deleteTarget();
    this.deleteOpen.set(false);
    if (!target || !this.rpc.connected()) return;
    await this.rpc.call('automation/delete', { automation_id: target.id });
    await this.store.refreshAutomations();
    this.toast.success('Automation deleted');
  }
}
