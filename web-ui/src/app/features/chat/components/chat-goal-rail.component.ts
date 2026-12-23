import { Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  LucideCheck,
  LucideChevronDown,
  LucidePause,
  LucidePencil,
  LucidePlay,
  LucideShieldCheck,
  LucideTarget,
  LucideTrash2,
} from '@lucide/angular';
import { LkBadge } from '../../../components/ui/badge';
import { LkButton } from '../../../components/ui/button';
import {
  LkCollapsible,
  LkCollapsibleContent,
  LkCollapsibleTrigger,
} from '../../../components/ui/collapsible';
import {
  LkDialog,
  LkDialogContent,
  LkDialogDescription,
  LkDialogFooter,
  LkDialogHeader,
  LkDialogTitle,
} from '../../../components/ui/dialog';
import { LkInput } from '../../../components/ui/input';
import { LkLabel } from '../../../components/ui/label';
import { LkProgress } from '../../../components/ui/progress';
import { RpcClientService } from '../../../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../../../core/state/workspace-store.service';
import { LkToastService } from '../../../services/toast.service';

@Component({
  selector: 'app-chat-goal-rail',
  imports: [
    FormsModule,
    LucideCheck,
    LucideChevronDown,
    LucidePause,
    LucidePencil,
    LucidePlay,
    LucideShieldCheck,
    LucideTarget,
    LucideTrash2,
    LkBadge,
    LkButton,
    LkCollapsible,
    LkCollapsibleContent,
    LkCollapsibleTrigger,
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
  template: `
    @if (store.activeGoal(); as g) {
      <section
        aria-label="Active goal"
        class="mx-auto w-full max-w-3xl rounded-xl border border-border bg-card px-3 py-2 text-xs shadow-xs"
      >
        <lk-collapsible [open]="expanded()" (openChange)="expanded.set($event)">
          <div class="flex flex-wrap items-center gap-2">
            <svg lucideTarget class="size-3.5 shrink-0 text-primary" aria-hidden="true" />
            <span class="min-w-0 flex-1 truncate font-medium">{{ g.objective }}</span>
            <span lkBadge [variant]="g.state === 'passed' ? 'default' : g.state === 'escalated' ? 'destructive' : 'secondary'">
              {{ g.state }}
            </span>
            <span class="hidden text-muted-foreground sm:inline">
              v{{ g.objective_version }} · {{ g.rejection_count }}/{{ g.max_attempts ?? 10 }} attempts
            </span>
            <button
              lkCollapsibleTrigger
              lkButton
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label="Toggle goal details"
            >
              <svg
                lucideChevronDown
                class="size-3.5 transition-transform"
                [class.rotate-180]="expanded()"
                aria-hidden="true"
              />
            </button>
          </div>

          <lk-collapsible-content class="mt-2.5 space-y-2.5 border-t border-border pt-2.5">
            <div class="space-y-1">
              <div class="flex justify-between text-[11px] text-muted-foreground">
                <span>Stalls: {{ g.stall_count }}/3</span>
                <span>Rejections: {{ g.rejection_count }}/{{ g.max_attempts ?? 10 }}</span>
              </div>
              <lk-progress [value]="attemptPercent()" class="h-1.5" />
            </div>

            @if (g.escalation_reason) {
              <p class="rounded-md border border-destructive/40 bg-destructive/10 px-2 py-1.5 text-destructive">
                {{ g.escalation_reason }}
              </p>
            }

            @if (g.verify_cmds.length > 0) {
              <div class="space-y-1">
                <p class="font-medium text-muted-foreground">Confirmed checks</p>
                @for (cmd of g.verify_cmds; track cmd) {
                  <code class="block rounded border border-border bg-muted px-2 py-1 text-[11px]">{{ cmd }}</code>
                }
              </div>
            }

            @if (g.proposed_checks.length > 0) {
              <div class="space-y-1.5">
                <p class="font-medium text-primary-text">Proposed checks (confirmation required)</p>
                @for (chk of g.proposed_checks; track $index) {
                  <div class="flex items-center justify-between gap-2 rounded border border-border bg-muted p-1.5">
                    <div class="min-w-0">
                      <code class="block truncate text-[11px]">{{ chk.command }}</code>
                      <span class="text-[11px] text-muted-foreground">{{ chk.reason }}</span>
                    </div>
                    <button lkButton type="button" size="sm" (click)="confirmCheck(g.id, $index)">
                      <svg lucideCheck class="size-3" aria-hidden="true" />
                      Confirm
                    </button>
                  </div>
                }
              </div>
            }

            <div class="flex flex-wrap items-center gap-1.5">
              <button lkButton type="button" variant="outline" size="sm" (click)="verify(g.id)">
                <svg lucideShieldCheck class="size-3" aria-hidden="true" />
                Verify
              </button>
              <button lkButton type="button" variant="outline" size="sm" (click)="pause(g.id)">
                <svg lucidePause class="size-3" aria-hidden="true" />
                Pause
              </button>
              <button lkButton type="button" variant="outline" size="sm" (click)="reopen(g.id)">
                <svg lucidePlay class="size-3" aria-hidden="true" />
                Reopen
              </button>
              <button lkButton type="button" variant="outline" size="sm" (click)="openEdit(g.objective)">
                <svg lucidePencil class="size-3" aria-hidden="true" />
                Edit
              </button>
              <button lkButton type="button" variant="ghost" size="sm" (click)="clear(g.id)">
                <svg lucideTrash2 class="size-3" aria-hidden="true" />
                Clear
              </button>
            </div>
          </lk-collapsible-content>
        </lk-collapsible>
      </section>

      <lk-dialog [open]="editOpen()" (openChange)="editOpen.set($event)">
        <lk-dialog-content class="max-w-md">
          <lk-dialog-header>
            <h2 lkDialogTitle>Edit Goal Objective</h2>
            <p lkDialogDescription>Updating the objective increments its version and clears stale verdicts.</p>
          </lk-dialog-header>
          <form class="space-y-3" (ngSubmit)="saveEdit(g.id)">
            <div class="space-y-1.5">
              <label lkLabel for="rail-goal-objective">Objective</label>
              <input
                lkInput
                id="rail-goal-objective"
                name="editObjective"
                [(ngModel)]="editObjective"
                class="w-full"
              />
            </div>
            <lk-dialog-footer>
              <button lkButton type="button" variant="outline" (click)="editOpen.set(false)">Cancel</button>
              <button lkButton type="submit" [disabled]="!editObjective.trim()">Save</button>
            </lk-dialog-footer>
          </form>
        </lk-dialog-content>
      </lk-dialog>
    }
  `,
})
export class ChatGoalRailComponent {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);
  private readonly toast = inject(LkToastService);

  protected readonly expanded = signal(false);
  protected readonly editOpen = signal(false);
  protected editObjective = '';

  protected readonly attemptPercent = computed(() => {
    const g = this.store.activeGoal();
    if (!g) return 0;
    const max = g.max_attempts ?? 10;
    return Math.min(100, Math.round((g.rejection_count / Math.max(1, max)) * 100));
  });

  protected openEdit(current: string): void {
    this.editObjective = current;
    this.editOpen.set(true);
  }

  protected async saveEdit(goalId: string): Promise<void> {
    if (!this.rpc.connected() || !this.editObjective.trim()) return;
    await this.rpc.call('thread/goal/edit', {
      goal_id: goalId,
      objective: this.editObjective.trim(),
    });
    this.editOpen.set(false);
    await this.store.refreshActiveGoal();
    this.toast.success('Goal updated');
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
    this.toast.success('Verification check confirmed');
  }
}
