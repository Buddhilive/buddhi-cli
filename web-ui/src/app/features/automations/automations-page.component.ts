import { Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkBadgeComponent } from '../../components/ui/badge.component';
import { LkButtonComponent } from '../../components/ui/button.component';
import { LkCardComponent } from '../../components/ui/card.component';

@Component({
  selector: 'app-automations-page',
  imports: [FormsModule, LkCardComponent, LkButtonComponent, LkBadgeComponent],
  template: `
    <div class="space-y-4">
      <header class="flex items-center justify-between">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">Scheduled Automations</h1>
          <p class="text-xs text-[var(--muted-foreground)]">Cron and interval local agent jobs persisted in SQLite</p>
        </div>
        <lk-button variant="outline" size="sm" (click)="store.refreshAutomations()">Refresh</lk-button>
      </header>

      <lk-card heading="Create Automation">
        <form class="grid gap-2 sm:grid-cols-4" (ngSubmit)="create()">
          <label for="auto-name" class="sr-only">Automation name</label>
          <input id="auto-name" name="name" [(ngModel)]="name" placeholder="Name" class="rounded-md border bg-[var(--input)] px-3 py-2 text-sm sm:col-span-2" />
          <label for="auto-expr" class="sr-only">Cron expression</label>
          <input id="auto-expr" name="expr" [(ngModel)]="expr" placeholder="*/30 * * * *" class="rounded-md border bg-[var(--input)] px-3 py-2 text-sm font-mono" />
          <lk-button type="submit" variant="primary" [disabled]="!name.trim() || !expr.trim()">Create</lk-button>
        </form>
      </lk-card>

      <div class="grid gap-3">
        @for (a of store.automations(); track a.id) {
          <lk-card [heading]="a.name">
            <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div class="flex flex-wrap items-center gap-2">
                <lk-badge [tone]="a.enabled ? 'accent' : 'neutral'">{{ a.enabled ? 'Enabled' : 'Paused' }}</lk-badge>
                <code class="rounded bg-[var(--muted)] px-1.5 py-0.5">{{ a.schedule_kind }}: {{ a.schedule_expr }}</code>
                <span>Last: {{ a.last_status ?? 'never' }}</span>
              </div>
              <div class="flex gap-2">
                <lk-button variant="outline" size="sm" (click)="toggle(a.id, !a.enabled)">
                  {{ a.enabled ? 'Pause' : 'Enable' }}
                </lk-button>
                <lk-button variant="primary" size="sm" (click)="runNow(a.id)">Run Now</lk-button>
              </div>
            </div>
          </lk-card>
        } @empty {
          <lk-card heading="No automations configured">
            <p class="text-sm text-[var(--muted-foreground)]">Create one above or via <code>buddhi automation create</code>.</p>
          </lk-card>
        }
      </div>
    </div>
  `,
})
export class AutomationsPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);
  protected name = '';
  protected expr = '0 * * * *';

  ngOnInit(): void {
    void this.store.refreshAutomations();
  }

  protected async create(): Promise<void> {
    if (!this.rpc.connected() || !this.name.trim()) return;
    await this.rpc.call('automation/create', {
      name: this.name.trim(),
      schedule_kind: 'cron',
      schedule_expr: this.expr.trim(),
      target_kind: 'prompt',
    });
    this.name = '';
    await this.store.refreshAutomations();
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
  }
}
