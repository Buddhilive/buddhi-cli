import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  OnInit,
  signal,
} from '@angular/core';
import { RouterLink } from '@angular/router';
import {
  LucideAlertTriangle,
  LucideCheckCircle2,
  LucideRefreshCw,
} from '@lucide/angular';
import { LkBadge } from '../../components/ui/badge';
import { LkButton } from '../../components/ui/button';
import {
  LkCard,
  LkCardContent,
  LkCardHeader,
  LkCardTitle,
} from '../../components/ui/card';
import { LkIcon } from '../../components/ui/icon';
import { LkSkeleton } from '../../components/ui/skeleton';
import { DaemonRpcService } from '../../core/rpc/daemon-rpc.service';
import type { TaskRun } from '../../core/rpc/rpc.types';

@Component({
  selector: 'app-dashboard',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    RouterLink,
    LkBadge,
    LkButton,
    LkCard,
    LkCardContent,
    LkCardHeader,
    LkCardTitle,
    LkIcon,
    LkSkeleton,
  ],
  template: `
    <div class="mx-auto flex max-w-6xl flex-col gap-6">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 class="m-0 font-sans text-2xl font-bold tracking-tight">Dashboard</h1>
          <p class="mt-1 text-sm text-muted-foreground">
            Live local daemon status, LiteRT-LM readiness, 8K context budget, and active MCP
            delegations.
          </p>
        </div>
        <button lkButton type="button" size="sm" (click)="refresh()">
          <lk-icon [icon]="RefreshIcon" size="xs" />
          <span>Refresh</span>
        </button>
      </div>

      @if (rpc.connectionState() === 'loading') {
        <div
          class="grid gap-4 md:grid-cols-2 lg:grid-cols-3"
          aria-busy="true"
          aria-label="Loading daemon dashboard"
        >
          @for (i of [1, 2, 3]; track i) {
            <div lkCard size="sm" aria-hidden="true">
              <div lkCardHeader>
                <lk-skeleton class="h-4 w-28" />
                <lk-skeleton class="h-7 w-40" />
              </div>
            </div>
          }
        </div>
      } @else {
        <section aria-label="System status cards" class="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          <article lkCard size="sm">
            <div lkCardHeader>
              <h2 lkCardTitle class="font-sans text-sm font-semibold text-muted-foreground">
                Daemon Health
              </h2>
            </div>
            <div lkCardContent>
              @if (rpc.health(); as h) {
                <p class="m-0 font-sans text-xl font-bold">{{ h.status.toUpperCase() }}</p>
                <dl class="mt-3 grid grid-cols-2 gap-y-1 text-xs">
                  <dt class="text-muted-foreground">PID</dt>
                  <dd class="m-0 font-medium tabular-nums">{{ h.pid }}</dd>
                  <dt class="text-muted-foreground">WS Clients</dt>
                  <dd class="m-0 font-medium tabular-nums">{{ h.ws_clients }}</dd>
                  <dt class="text-muted-foreground">Active Tasks</dt>
                  <dd class="m-0 font-medium tabular-nums">{{ h.active_tasks }}</dd>
                </dl>
              } @else {
                <p class="m-0 text-sm text-muted-foreground">Unavailable</p>
              }
            </div>
          </article>

          <article lkCard size="sm">
            <div lkCardHeader>
              <h2 lkCardTitle class="font-sans text-sm font-semibold text-muted-foreground">
                LiteRT-LM Gemma 4 E4B
              </h2>
            </div>
            <div lkCardContent>
              @if (rpc.health(); as h) {
                <p class="m-0 flex items-center gap-2 font-sans text-xl font-bold">
                  <lk-icon [icon]="h.litert_available ? CheckIcon : AlertIcon" size="md" />
                  <span>{{ h.litert_available ? 'Ready' : 'Not Detected' }}</span>
                </p>
                <p class="mt-2 text-xs text-muted-foreground">
                  Model: {{ h.model }} — {{ h.litert_detail }}
                </p>
              } @else {
                <p class="m-0 text-sm text-muted-foreground">Waiting for daemon</p>
              }
            </div>
          </article>

          <article lkCard size="sm">
            <div lkCardHeader>
              <h2 lkCardTitle class="font-sans text-sm font-semibold text-muted-foreground">
                8K Context Budget
              </h2>
            </div>
            <div lkCardContent>
              <p class="m-0 font-sans text-xl font-bold tabular-nums">
                {{ rpc.activeTokens() }} / {{ rpc.maxTokenBudget() }}
              </p>
              <div
                role="progressbar"
                [attr.aria-valuenow]="rpc.activeTokens()"
                aria-valuemin="0"
                [attr.aria-valuemax]="rpc.maxTokenBudget()"
                aria-label="Active context token usage"
                class="mt-3 h-2.5 w-full overflow-hidden rounded-sm bg-muted"
              >
                <div
                  class="h-full transition-[width] duration-150"
                  [class.bg-primary]="rpc.contextPressure() === 'normal'"
                  [class.bg-destructive]="rpc.contextPressure() !== 'normal'"
                  [style.width.%]="rpc.contextRatio()"
                ></div>
              </div>
              <p class="mt-2 flex items-center gap-1.5 text-xs font-medium">
                @switch (rpc.contextPressure()) {
                  @case ('flush') {
                    <lk-icon [icon]="AlertIcon" size="xs" />
                    <span>Flush threshold reached (&ge; 95%)</span>
                  }
                  @case ('warning') {
                    <lk-icon [icon]="AlertIcon" size="xs" />
                    <span>Memory pressure warning (&ge; 70%)</span>
                  }
                  @default {
                    <lk-icon [icon]="CheckIcon" size="xs" />
                    <span>Normal (&lt; 70%)</span>
                  }
                }
              </p>
            </div>
          </article>
        </section>

        <section lkCard size="sm" aria-labelledby="delegations-heading">
          <div lkCardHeader class="flex flex-row items-center justify-between gap-2">
            <h2 id="delegations-heading" lkCardTitle class="font-sans text-base font-semibold">
              Active Delegations
            </h2>
            <a
              routerLink="/tasks"
              class="text-xs font-medium text-accent-foreground underline-offset-4 hover:underline"
            >
              View all tasks
            </a>
          </div>

          <div lkCardContent>
            @if (loadError()) {
              <p role="alert" class="m-0 text-sm text-destructive">{{ loadError() }}</p>
            } @else if (delegations().length === 0) {
              <p class="m-0 text-sm text-muted-foreground">
                No active delegations. Submit a goal from TUI or Antigravity MCP to stream progress
                here.
              </p>
            } @else {
              <ul class="m-0 flex list-none flex-col gap-2 p-0">
                @for (task of delegations(); track task.id) {
                  <li
                    class="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-background p-3 text-xs"
                  >
                    <div class="min-w-0">
                      <p class="m-0 truncate font-medium">{{ task.goal }}</p>
                      <p class="m-0 text-muted-foreground">
                        {{ task.parent_source }} · {{ task.attempts }}/{{ task.max_attempts }}
                        attempts
                      </p>
                    </div>
                    <span lkBadge variant="outline" class="uppercase">
                      {{ task.status }}
                    </span>
                  </li>
                }
              </ul>
            }
          </div>
        </section>
      }
    </div>
  `,
})
export class DashboardComponent implements OnInit {
  protected readonly rpc = inject(DaemonRpcService);
  protected readonly tasks = signal<TaskRun[]>([]);
  protected readonly loadError = signal<string | null>(null);

  protected readonly RefreshIcon = LucideRefreshCw;
  protected readonly CheckIcon = LucideCheckCircle2;
  protected readonly AlertIcon = LucideAlertTriangle;

  protected readonly delegations = computed(() =>
    this.tasks().filter(
      (t) =>
        t.status === 'pending' ||
        t.status === 'running' ||
        t.parent_source === 'antigravity_mcp',
    ),
  );

  ngOnInit(): void {
    if (this.rpc.connectionState() === 'connected') {
      void this.loadTasks();
    }
  }

  async refresh(): Promise<void> {
    this.loadError.set(null);
    if (this.rpc.connectionState() === 'loading') {
      return;
    }
    if (this.rpc.connectionState() !== 'connected') {
      await this.rpc.retry();
    }
    if (this.rpc.connectionState() !== 'connected') return;
    await this.loadTasks();
  }

  private async loadTasks(): Promise<void> {
    try {
      const res = await this.rpc.listTasks(undefined, 20);
      this.tasks.set(res.tasks ?? []);
    } catch (err) {
      this.loadError.set(err instanceof Error ? err.message : 'Failed to load tasks');
    }
  }
}
