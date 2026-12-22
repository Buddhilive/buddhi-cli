import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  OnInit,
  signal,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  LucideAlertTriangle,
  LucideCheckCircle2,
  LucideCircle,
  LucideLoader2,
  LucideRefreshCw,
} from '@lucide/angular';
import { LkBadge } from '../../components/ui/badge';
import { LkButton } from '../../components/ui/button';
import { LkIcon } from '../../components/ui/icon';
import { LkSkeleton } from '../../components/ui/skeleton';
import { DaemonRpcService } from '../../core/rpc/daemon-rpc.service';
import type { TaskRun } from '../../core/rpc/rpc.types';
import { parseUnifiedDiff } from './diff-parser';

const STATUS_OPTIONS = [
  'all',
  'pending',
  'running',
  'paused',
  'passed',
  'escalated',
  'cleared',
] as const;

@Component({
  selector: 'app-task-trace',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, LkBadge, LkButton, LkIcon, LkSkeleton],
  template: `
    <div class="mx-auto flex max-w-6xl flex-col gap-5">
      <div class="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 class="m-0 font-sans text-2xl font-bold tracking-tight">Task Trace</h1>
          <p class="mt-1 text-sm text-muted-foreground">
            Inspect delegated and local <code>/goal</code> task runs, diffs, and verification logs.
          </p>
        </div>

        <div class="flex items-end gap-2">
          <div class="flex flex-col gap-1">
            <label for="status-filter" class="text-xs font-medium">Status</label>
            <select
              id="status-filter"
              [ngModel]="statusFilter()"
              (ngModelChange)="statusFilter.set($event); loadTasks()"
              class="min-h-9 rounded-md border border-border bg-input px-3 text-sm text-foreground"
            >
              @for (s of statusOptions; track s) {
                <option [value]="s">{{ s }}</option>
              }
            </select>
          </div>
          <button lkButton type="button" size="sm" (click)="loadTasks()">
            <lk-icon [icon]="RefreshIcon" size="xs" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      @if (loading()) {
        <div aria-busy="true" aria-label="Loading task runs" class="grid gap-4 lg:grid-cols-5">
          <div
            class="flex flex-col gap-2 rounded-lg border border-border bg-card p-4 lg:col-span-2"
          >
            @for (i of [1, 2, 3, 4]; track i) {
              <lk-skeleton class="h-8 w-full" />
            }
          </div>
          <div
            class="flex flex-col gap-3 rounded-lg border border-border bg-card p-5 lg:col-span-3"
          >
            <lk-skeleton class="h-5 w-48" />
            <lk-skeleton class="h-32 w-full" />
            <lk-skeleton class="h-24 w-full" />
          </div>
        </div>
      } @else if (errorMsg()) {
        <p role="alert" class="text-sm text-destructive">{{ errorMsg() }}</p>
      } @else if (tasks().length === 0) {
        <p class="rounded-lg border border-border bg-card p-6 text-sm text-muted-foreground">
          No task runs recorded yet.
        </p>
      } @else {
        <div class="grid gap-4 lg:grid-cols-5">
          <div class="overflow-x-auto rounded-lg border border-border bg-card lg:col-span-2">
            <table class="w-full border-collapse text-left text-xs">
              <caption class="sr-only">
                Task run history
              </caption>
              <thead>
                <tr class="border-b border-border bg-muted text-muted-foreground">
                  <th scope="col" class="px-3 py-2 font-semibold">Goal</th>
                  <th scope="col" class="px-3 py-2 font-semibold">Status</th>
                  <th scope="col" class="px-3 py-2 font-semibold">Tries</th>
                </tr>
              </thead>
              <tbody>
                @for (task of tasks(); track task.id) {
                  <tr class="border-b border-border last:border-b-0">
                    <td class="px-3 py-2 font-medium">
                      <button
                        type="button"
                        (click)="selectTask(task)"
                        class="cursor-pointer text-left text-accent-foreground hover:underline"
                      >
                        {{ task.goal }}
                      </button>
                    </td>
                    <td class="px-3 py-2">
                      <span lkBadge variant="outline" class="gap-1 uppercase">
                        <lk-icon [icon]="statusIcon(task.status)" size="xs" />
                        <span>{{ task.status }}</span>
                      </span>
                    </td>
                    <td class="px-3 py-2 tabular-nums">
                      {{ task.attempts }}/{{ task.max_attempts }}
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>

          <section
            aria-label="Selected task detail"
            class="flex flex-col gap-4 rounded-lg border border-border bg-card p-5 lg:col-span-3"
          >
            @if (selectedTask(); as t) {
              <div>
                <h2 class="m-0 font-sans text-base font-semibold">{{ t.goal }}</h2>
                <p class="mt-1 text-xs text-muted-foreground">
                  ID: {{ t.id }} · Source: {{ t.parent_source }} · Verify:
                  <code>{{ t.verify_cmd }}</code>
                </p>
              </div>

              <div>
                <h3
                  class="m-0 mb-1.5 font-sans text-xs font-semibold uppercase text-muted-foreground"
                >
                  Diff Preview
                </h3>
                @if (diffRows().length > 0) {
                  <div
                    class="max-h-72 overflow-auto rounded-md border border-border bg-background"
                    data-testid="side-by-side-diff"
                  >
                    <table class="w-full min-w-[36rem] border-collapse font-mono text-xs">
                      <caption class="sr-only">
                        Side-by-side diff preview
                      </caption>
                      <thead>
                        <tr class="border-b border-border bg-muted text-left text-muted-foreground">
                          <th scope="col" class="w-10 px-2 py-1 font-semibold">-</th>
                          <th
                            scope="col"
                            class="w-1/2 border-r border-border px-2 py-1 font-semibold"
                          >
                            Before
                          </th>
                          <th scope="col" class="w-10 px-2 py-1 font-semibold">+</th>
                          <th scope="col" class="w-1/2 px-2 py-1 font-semibold">After</th>
                        </tr>
                      </thead>
                      <tbody>
                        @for (row of diffRows(); track $index) {
                          @if (row.oldKind === 'meta') {
                            <tr class="border-b border-border bg-muted/60 text-muted-foreground">
                              <td colspan="4" class="px-2 py-1 whitespace-pre">
                                {{ row.oldText }}
                              </td>
                            </tr>
                          } @else {
                            <tr class="border-b border-border/50 last:border-b-0">
                              <td
                                class="select-none px-2 py-0.5 text-right tabular-nums text-muted-foreground"
                                [class.bg-destructive/15]="row.oldKind === 'removed'"
                              >
                                {{ row.oldLine ?? '' }}
                              </td>
                              <td
                                class="border-r border-border px-2 py-0.5 whitespace-pre"
                                [class.bg-destructive/10]="row.oldKind === 'removed'"
                              >
                                {{ row.oldKind === 'removed' ? '-' : '' }}{{ row.oldText }}
                              </td>
                              <td
                                class="select-none px-2 py-0.5 text-right tabular-nums text-muted-foreground"
                                [class.bg-accent/60]="row.newKind === 'added'"
                              >
                                {{ row.newLine ?? '' }}
                              </td>
                              <td
                                class="px-2 py-0.5 whitespace-pre"
                                [class.bg-accent/40]="row.newKind === 'added'"
                              >
                                {{ row.newKind === 'added' ? '+' : '' }}{{ row.newText }}
                              </td>
                            </tr>
                          }
                        }
                      </tbody>
                    </table>
                  </div>
                } @else {
                  <pre
                    class="m-0 rounded-md border border-border bg-background p-3 text-xs text-muted-foreground"
                  ><code>(no diff captured)</code></pre>
                }
              </div>

              <div>
                <h3
                  class="m-0 mb-1.5 font-sans text-xs font-semibold uppercase text-muted-foreground"
                >
                  Verification Log
                </h3>
                <pre
                  class="m-0 max-h-60 overflow-auto rounded-md border border-border bg-background p-3 text-xs"
                ><code>{{ t.last_error_summary || '(no errors recorded)' }}</code></pre>
              </div>
            } @else {
              <p class="text-sm text-muted-foreground">
                Select a task run to inspect its diff preview and verification log.
              </p>
            }
          </section>
        </div>
      }
    </div>
  `,
})
export class TaskTraceComponent implements OnInit {
  private readonly rpc = inject(DaemonRpcService);

  protected readonly RefreshIcon = LucideRefreshCw;
  protected readonly statusOptions = STATUS_OPTIONS;
  protected readonly statusFilter = signal<string>('all');
  protected readonly loading = signal(false);
  protected readonly errorMsg = signal<string | null>(null);
  protected readonly tasks = signal<TaskRun[]>([]);
  protected readonly selectedTask = signal<TaskRun | null>(null);
  protected readonly diffRows = computed(() =>
    parseUnifiedDiff(this.selectedTask()?.last_diff ?? ''),
  );

  protected statusIcon(status: string) {
    switch (status) {
      case 'passed':
        return LucideCheckCircle2;
      case 'escalated':
        return LucideAlertTriangle;
      case 'running':
        return LucideLoader2;
      default:
        return LucideCircle;
    }
  }

  ngOnInit(): void {
    void this.loadTasks();
  }

  protected selectTask(task: TaskRun): void {
    this.selectedTask.set(task);
  }

  protected async loadTasks(): Promise<void> {
    this.loading.set(true);
    this.errorMsg.set(null);
    try {
      const status = this.statusFilter() === 'all' ? undefined : this.statusFilter();
      const res = await this.rpc.listTasks(status, 50);
      const list = res.tasks ?? [];
      this.tasks.set(list);
      if (list.length > 0 && !this.selectedTask()) {
        this.selectedTask.set(list[0]);
      }
    } catch (err) {
      this.errorMsg.set(err instanceof Error ? err.message : 'Failed to load task runs');
    } finally {
      this.loading.set(false);
    }
  }
}
