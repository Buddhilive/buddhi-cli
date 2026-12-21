import { ChangeDetectionStrategy, Component, inject, OnInit, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DaemonRpcService } from '../../core/rpc/daemon-rpc.service';
import type { TaskRun } from '../../core/rpc/rpc.types';

@Component({
  selector: 'app-dashboard',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink],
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
        <button
          type="button"
          (click)="refresh()"
          class="min-h-9 cursor-pointer rounded-md bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground hover:opacity-90"
        >
          Refresh
        </button>
      </div>

      @if (rpc.connectionState() === 'loading') {
        <div
          class="grid gap-4 md:grid-cols-2 lg:grid-cols-3"
          aria-busy="true"
          aria-label="Loading daemon dashboard"
        >
          @for (i of [1, 2, 3]; track i) {
            <div class="rounded-lg border border-border bg-card p-5" aria-hidden="true">
              <div class="mb-3 h-4 w-28 rounded-sm bg-muted"></div>
              <div class="h-7 w-40 rounded-sm bg-muted"></div>
            </div>
          }
        </div>
      } @else {
        <section aria-label="System status cards" class="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          <article class="rounded-lg border border-border bg-card p-5 text-card-foreground">
            <h2 class="m-0 font-sans text-sm font-semibold text-muted-foreground">Daemon Health</h2>
            @if (rpc.health(); as h) {
              <p class="mt-2 font-sans text-xl font-bold">{{ h.status.toUpperCase() }}</p>
              <dl class="mt-3 grid grid-cols-2 gap-y-1 text-xs">
                <dt class="text-muted-foreground">PID</dt>
                <dd class="m-0 font-medium">{{ h.pid }}</dd>
                <dt class="text-muted-foreground">WS Clients</dt>
                <dd class="m-0 font-medium">{{ h.ws_clients }}</dd>
                <dt class="text-muted-foreground">Active Tasks</dt>
                <dd class="m-0 font-medium">{{ h.active_tasks }}</dd>
              </dl>
            } @else {
              <p class="mt-2 text-sm text-muted-foreground">Unavailable</p>
            }
          </article>

          <article class="rounded-lg border border-border bg-card p-5 text-card-foreground">
            <h2 class="m-0 font-sans text-sm font-semibold text-muted-foreground">
              LiteRT-LM Gemma 4 E4B
            </h2>
            @if (rpc.health(); as h) {
              <p class="mt-2 flex items-center gap-2 font-sans text-xl font-bold">
                <span aria-hidden="true">{{ h.litert_available ? '✓' : '!' }}</span>
                <span>{{ h.litert_available ? 'Ready' : 'Not Detected' }}</span>
              </p>
              <p class="mt-2 text-xs text-muted-foreground">
                Model: {{ h.model }} — {{ h.litert_detail }}
              </p>
            } @else {
              <p class="mt-2 text-sm text-muted-foreground">Waiting for daemon</p>
            }
          </article>

          <article class="rounded-lg border border-border bg-card p-5 text-card-foreground">
            <h2 class="m-0 font-sans text-sm font-semibold text-muted-foreground">
              8K Context Budget
            </h2>
            <p class="mt-2 font-sans text-xl font-bold">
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
            <p class="mt-2 text-xs font-medium">
              @switch (rpc.contextPressure()) {
                @case ('flush') {
                  <span aria-hidden="true">▲</span> Flush threshold reached (&ge; 95%)
                }
                @case ('warning') {
                  <span aria-hidden="true">!</span> Memory pressure warning (&ge; 70%)
                }
                @default {
                  <span aria-hidden="true">✓</span> Normal (&lt; 70%)
                }
              }
            </p>
          </article>
        </section>

        <section
          aria-labelledby="delegations-heading"
          class="rounded-lg border border-border bg-card p-5 text-card-foreground"
        >
          <div class="flex items-center justify-between gap-2">
            <h2 id="delegations-heading" class="m-0 font-sans text-base font-semibold">
              Active Delegations
            </h2>
            <a
              routerLink="/tasks"
              class="text-xs font-medium text-accent-foreground underline-offset-4 hover:underline"
            >
              View all tasks
            </a>
          </div>

          @if (loadError()) {
            <p role="alert" class="mt-3 text-sm text-destructive">{{ loadError() }}</p>
          } @else if (tasks().length === 0) {
            <p class="mt-3 text-sm text-muted-foreground">
              No active delegations. Submit a goal from TUI or Antigravity MCP to stream progress
              here.
            </p>
          } @else {
            <ul class="mt-3 flex list-none flex-col gap-2 p-0">
              @for (task of tasks(); track task.id) {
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
                  <span
                    class="inline-flex items-center gap-1 rounded-sm border border-border bg-card px-2 py-0.5 font-semibold uppercase"
                  >
                    {{ task.status }}
                  </span>
                </li>
              }
            </ul>
          }
        </section>
      }
    </div>
  `,
})
export class DashboardComponent implements OnInit {
  protected readonly rpc = inject(DaemonRpcService);
  protected readonly tasks = signal<TaskRun[]>([]);
  protected readonly loadError = signal<string | null>(null);

  ngOnInit(): void {
    void this.refresh();
  }

  async refresh(): Promise<void> {
    this.loadError.set(null);
    if (this.rpc.connectionState() !== 'connected') {
      await this.rpc.retry();
    }
    if (this.rpc.connectionState() !== 'connected') return;
    try {
      const res = await this.rpc.listTasks(undefined, 10);
      this.tasks.set(res.tasks ?? []);
    } catch (err) {
      this.loadError.set(err instanceof Error ? err.message : 'Failed to load tasks');
    }
  }
}
