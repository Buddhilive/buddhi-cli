import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  LucideCheck,
  LucidePause,
  LucidePencil,
  LucidePlay,
  LucidePlus,
  LucideRefreshCw,
  LucideShieldCheck,
  LucideTrash2,
} from '@lucide/angular';
import { LkAlert, LkAlertDescription, LkAlertTitle } from '../../components/ui/alert';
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
  LkDialog,
  LkDialogContent,
  LkDialogDescription,
  LkDialogFooter,
  LkDialogHeader,
  LkDialogTitle,
} from '../../components/ui/dialog';
import { LkInput } from '../../components/ui/input';
import { LkLabel } from '../../components/ui/label';
import { LkProgress } from '../../components/ui/progress';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkToastService } from '../../services/toast.service';
import { AppHeaderComponent } from '../shell/app-header.component';

@Component({
  selector: 'app-goals-page',
  imports: [
    FormsModule,
    LucideCheck,
    LucidePause,
    LucidePencil,
    LucidePlay,
    LucidePlus,
    LucideRefreshCw,
    LucideShieldCheck,
    LucideTrash2,
    AppHeaderComponent,
    LkAlert,
    LkAlertTitle,
    LkAlertDescription,
    LkBadge,
    LkButton,
    LkCard,
    LkCardHeader,
    LkCardTitle,
    LkCardDescription,
    LkCardContent,
    LkDialog,
    LkDialogContent,
    LkDialogHeader,
    LkDialogTitle,
    LkDialogDescription,
    LkDialogFooter,
    LkInput,
    LkLabel,
    LkProgress,
  ],
  host: {
    class: 'flex h-full min-h-0 flex-col bg-background text-foreground',
  },
  template: `
    <app-header pageTitle="Goals" />

    <div class="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
      <div class="mx-auto flex max-w-4xl flex-col gap-6">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div class="space-y-1">
            <h1 class="text-2xl font-semibold tracking-tight">Autonomous /goal Runner</h1>
            <p class="text-sm text-muted-foreground">
              Verification-gated task loop with stall and rejection guards.
            </p>
          </div>
          <button lkButton type="button" variant="outline" size="sm" (click)="store.refreshActiveGoal()">
            <svg lucideRefreshCw class="size-4" aria-hidden="true" />
            Refresh
          </button>
        </div>

        <section lkCard>
          <div lkCardHeader>
            <h2 lkCardTitle>Set Goal Objective</h2>
            <p lkCardDescription>Bind a verifiable goal to the active thread.</p>
          </div>
          <div lkCardContent>
            <form class="flex flex-col gap-2 sm:flex-row" (ngSubmit)="createGoal()">
              <label for="goal-objective" class="sr-only">Goal objective</label>
              <input
                lkInput
                id="goal-objective"
                name="objective"
                [(ngModel)]="objective"
                placeholder="Describe a verifiable goal..."
                class="flex-1"
              />
              <button lkButton type="submit" [disabled]="!objective.trim() || !rpc.connected()">
                Start Goal
              </button>
            </form>
          </div>
        </section>

        @if (store.activeGoal(); as g) {
          <section lkCard>
            <div lkCardHeader>
              <div class="flex flex-wrap items-start justify-between gap-2">
                <div class="space-y-1">
                  <h2 lkCardTitle class="text-base">{{ g.objective }}</h2>
                  <p lkCardDescription>
                    Version {{ g.objective_version }} · Stalls {{ g.stall_count }}/3 · Rejections {{ g.rejection_count }}/{{ g.max_attempts ?? 10 }}
                  </p>
                </div>
                <span
                  lkBadge
                  [variant]="g.state === 'passed' ? 'default' : g.state === 'escalated' ? 'destructive' : 'secondary'"
                >
                  {{ g.state }}
                </span>
              </div>
            </div>

            <div lkCardContent class="space-y-4 text-sm">
              <lk-progress [value]="attemptPercent()" class="h-2" />

              @if (g.escalation_reason) {
                <lk-alert variant="destructive" role="alert">
                  <div lkAlertTitle>Escalated</div>
                  <div lkAlertDescription>{{ g.escalation_reason }}</div>
                </lk-alert>
              }

              <div class="flex flex-wrap gap-2">
                <button lkButton type="button" variant="outline" size="sm" (click)="verify(g.id)">
                  <svg lucideShieldCheck class="size-3.5" aria-hidden="true" />
                  Run Verification
                </button>
                <button lkButton type="button" variant="outline" size="sm" (click)="pause(g.id)">
                  <svg lucidePause class="size-3.5" aria-hidden="true" />
                  Pause
                </button>
                <button lkButton type="button" variant="outline" size="sm" (click)="reopen(g.id)">
                  <svg lucidePlay class="size-3.5" aria-hidden="true" />
                  Reopen
                </button>
                <button lkButton type="button" variant="outline" size="sm" (click)="openEdit(g.objective)">
                  <svg lucidePencil class="size-3.5" aria-hidden="true" />
                  Edit Objective
                </button>
                <button lkButton type="button" variant="ghost" size="sm" (click)="clear(g.id)">
                  <svg lucideTrash2 class="size-3.5" aria-hidden="true" />
                  Clear
                </button>
              </div>

              <div class="space-y-2">
                <h3 class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  Confirmed Verification Checks ({{ g.verify_cmds.length }})
                </h3>
                @for (cmd of g.verify_cmds; track cmd) {
                  <code class="block rounded-md border border-border bg-muted px-3 py-2 text-xs">{{ cmd }}</code>
                } @empty {
                  <p class="text-xs text-muted-foreground">No confirmed verification commands yet.</p>
                }
              </div>

              <div class="space-y-2 border-t border-border pt-4">
                <h3 class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  Propose Verification Check
                </h3>
                <form class="grid gap-2 sm:grid-cols-5" (ngSubmit)="proposeCheck(g.id)">
                  <label for="propose-cmd" class="sr-only">Command</label>
                  <input
                    lkInput
                    id="propose-cmd"
                    name="proposedCmd"
                    [(ngModel)]="proposedCmd"
                    placeholder="pytest tests/"
                    class="font-mono text-xs sm:col-span-2"
                  />
                  <label for="propose-reason" class="sr-only">Reason</label>
                  <input
                    lkInput
                    id="propose-reason"
                    name="proposedReason"
                    [(ngModel)]="proposedReason"
                    placeholder="Reason for check"
                    class="text-xs sm:col-span-2"
                  />
                  <button lkButton type="submit" variant="secondary" size="sm" [disabled]="!proposedCmd.trim()">
                    <svg lucidePlus class="size-3.5" aria-hidden="true" />
                    Propose
                  </button>
                </form>
              </div>

              @if (g.proposed_checks.length > 0) {
                <div class="space-y-2">
                  <h3 class="text-xs font-semibold uppercase tracking-wide text-primary-text">
                    Proposed Checks (Confirmation Required)
                  </h3>
                  @for (chk of g.proposed_checks; track $index) {
                    <div class="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-muted p-2.5 text-xs">
                      <div class="min-w-0">
                        <code class="font-mono font-medium">{{ chk.command }}</code>
                        <p class="text-muted-foreground">{{ chk.reason }}</p>
                      </div>
                      <button lkButton type="button" size="sm" (click)="confirmCheck(g.id, $index)">
                        <svg lucideCheck class="size-3.5" aria-hidden="true" />
                        Confirm
                      </button>
                    </div>
                  }
                </div>
              }
            </div>
          </section>
        } @else {
          <section lkCard>
            <div lkCardHeader>
              <h2 lkCardTitle>No active goal</h2>
              <p lkCardDescription>
                Set an objective above or run <code>buddhi loop</code> from the CLI.
              </p>
            </div>
          </section>
        }
      </div>
    </div>

    <lk-dialog [open]="editOpen()" (openChange)="editOpen.set($event)">
      <lk-dialog-content class="max-w-md">
        <lk-dialog-header>
          <h2 lkDialogTitle>Edit Goal Objective</h2>
          <p lkDialogDescription>Changing the objective bumps its version and discards stale verdicts.</p>
        </lk-dialog-header>
        <form class="space-y-3" (ngSubmit)="saveEdit()">
          <div class="space-y-1.5">
            <label lkLabel for="goal-edit-input">Objective</label>
            <input lkInput id="goal-edit-input" name="editObjective" [(ngModel)]="editObjective" class="w-full" />
          </div>
          <lk-dialog-footer>
            <button lkButton type="button" variant="outline" (click)="editOpen.set(false)">Cancel</button>
            <button lkButton type="submit" [disabled]="!editObjective.trim()">Save</button>
          </lk-dialog-footer>
        </form>
      </lk-dialog-content>
    </lk-dialog>
  `,
})
export class GoalsPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  protected readonly rpc = inject(RpcClientService);
  private readonly toast = inject(LkToastService);

  protected objective = '';
  protected proposedCmd = '';
  protected proposedReason = '';
  protected editObjective = '';
  protected readonly editOpen = signal(false);

  protected readonly attemptPercent = computed(() => {
    const g = this.store.activeGoal();
    if (!g) return 0;
    return Math.min(100, Math.round((g.rejection_count / Math.max(1, g.max_attempts ?? 10)) * 100));
  });

  ngOnInit(): void {
    void this.store.refreshActiveGoal();
  }

  protected async createGoal(): Promise<void> {
    if (!this.rpc.connected() || !this.objective.trim()) return;
    let tid = this.store.activeThreadId();
    if (!tid) {
      const t = await this.rpc.call<{ id: string }>('thread/create', {
        title: this.objective.slice(0, 60),
        source: 'web',
      });
      tid = t.id;
      this.store.activeThreadId.set(tid);
      void this.store.refreshThreads();
    }
    await this.rpc.call('thread/goal/set', { thread_id: tid, objective: this.objective.trim() });
    this.objective = '';
    await this.store.refreshActiveGoal();
    this.toast.success('Goal started');
  }

  protected openEdit(current: string): void {
    this.editObjective = current;
    this.editOpen.set(true);
  }

  protected async saveEdit(): Promise<void> {
    const g = this.store.activeGoal();
    if (!g || !this.rpc.connected() || !this.editObjective.trim()) return;
    await this.rpc.call('thread/goal/edit', { goal_id: g.id, objective: this.editObjective.trim() });
    this.editOpen.set(false);
    await this.store.refreshActiveGoal();
    this.toast.success('Goal objective updated');
  }

  protected async proposeCheck(goalId: string): Promise<void> {
    if (!this.rpc.connected() || !this.proposedCmd.trim()) return;
    await this.rpc.call('thread/goal/propose-check', {
      goal_id: goalId,
      command: this.proposedCmd.trim(),
      reason: this.proposedReason.trim() || 'User-proposed verification check',
    });
    this.proposedCmd = '';
    this.proposedReason = '';
    await this.store.refreshActiveGoal();
    this.toast.info('Check proposed (confirm to activate)');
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

  protected async clear(goalId: string): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('thread/goal/clear', { goal_id: goalId });
    await this.store.refreshActiveGoal();
    this.toast.info('Goal cleared');
  }

  protected async confirmCheck(goalId: string, index: number): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('thread/goal/confirm-check', { goal_id: goalId, index });
    await this.store.refreshActiveGoal();
    this.toast.success('Check confirmed');
  }
}
