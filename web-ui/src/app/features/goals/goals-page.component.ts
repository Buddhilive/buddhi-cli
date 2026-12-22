import { Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkBadgeComponent } from '../../components/ui/badge.component';
import { LkButtonComponent } from '../../components/ui/button.component';
import { LkCardComponent } from '../../components/ui/card.component';

@Component({
  selector: 'app-goals-page',
  imports: [FormsModule, LkCardComponent, LkButtonComponent, LkBadgeComponent],
  template: `
    <div class="space-y-4">
      <header class="flex items-center justify-between">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">Autonomous /goal Runner</h1>
          <p class="text-xs text-[var(--muted-foreground)]">Verification-gated goal loop with stall & rejection guards</p>
        </div>
        <lk-button variant="outline" size="sm" (click)="store.refreshActiveGoal()">Refresh</lk-button>
      </header>

      <lk-card heading="Set Goal">
        <form class="flex flex-col gap-2 sm:flex-row" (ngSubmit)="createGoal()">
          <label for="goal-objective" class="sr-only">Goal objective</label>
          <input
            id="goal-objective"
            name="objective"
            [(ngModel)]="objective"
            placeholder="Describe a verifiable goal..."
            class="flex-1 rounded-md border bg-[var(--input)] px-3 py-2 text-sm"
          />
          <lk-button type="submit" variant="primary" [disabled]="!objective.trim()">Start Goal</lk-button>
        </form>
      </lk-card>

      @if (store.activeGoal(); as g) {
        <lk-card [heading]="g.objective">
          <div class="space-y-3 text-xs">
            <div class="flex flex-wrap items-center gap-2">
              <lk-badge tone="accent">{{ g.state }}</lk-badge>
              <span>Version: {{ g.objective_version }}</span>
              <span>Stalls: {{ g.stall_count }} / 3</span>
              <span>Rejections: {{ g.rejection_count }} / {{ g.max_attempts ?? 10 }}</span>
            </div>
            <div class="flex flex-wrap gap-2">
              <lk-button variant="outline" size="sm" (click)="verify(g.id)">Run Verification</lk-button>
              <lk-button variant="outline" size="sm" (click)="pause(g.id)">Pause</lk-button>
              <lk-button variant="outline" size="sm" (click)="reopen(g.id)">Reopen</lk-button>
            </div>
            @if (g.proposed_checks.length > 0) {
              <div class="space-y-1">
                <h3 class="font-semibold">Proposed Checks (Confirmation Required)</h3>
                @for (chk of g.proposed_checks; track $index) {
                  <div class="flex items-center justify-between rounded border bg-[var(--muted)] p-2">
                    <span class="font-mono">{{ chk.command }}</span>
                    <lk-button variant="primary" size="sm" (click)="confirmCheck(g.id, $index)">Confirm</lk-button>
                  </div>
                }
              </div>
            }
          </div>
        </lk-card>
      } @else {
        <lk-card heading="No active goal">
          <p class="text-sm text-[var(--muted-foreground)]">Set an objective above or use <code>buddhi loop</code> from CLI.</p>
        </lk-card>
      }
    </div>
  `,
})
export class GoalsPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);
  protected objective = '';

  ngOnInit(): void {
    void this.store.refreshActiveGoal();
  }

  protected async createGoal(): Promise<void> {
    if (!this.rpc.connected() || !this.objective.trim()) return;
    let tid = this.store.activeThreadId();
    if (!tid) {
      const t = await this.rpc.call<{ id: string }>('thread/create', { title: this.objective.slice(0, 60), source: 'web' });
      tid = t.id;
      this.store.activeThreadId.set(tid);
    }
    await this.rpc.call('thread/goal/set', { thread_id: tid, objective: this.objective.trim() });
    this.objective = '';
    await this.store.refreshActiveGoal();
  }

  protected async verify(goalId: string): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('thread/goal/verify', { goal_id: goalId });
    await this.store.refreshActiveGoal();
  }

  protected async pause(goalId: string): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('thread/goal/pause', { goal_id: goalId });
    await this.store.refreshActiveGoal();
  }

  protected async reopen(goalId: string): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('thread/goal/reopen', { goal_id: goalId });
    await this.store.refreshActiveGoal();
  }

  protected async confirmCheck(goalId: string, index: number): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('thread/goal/confirm-check', { goal_id: goalId, index });
    await this.store.refreshActiveGoal();
  }
}
