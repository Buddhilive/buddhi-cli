import { ChangeDetectionStrategy, Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { DaemonRpcService } from '../../core/rpc/daemon-rpc.service';
import type { TaskRun } from '../../core/rpc/rpc.types';

const STATUS_OPTIONS = ['all', 'pending', 'running', 'passed', 'escalated'] as const;

@Component({
  selector: 'app-task-trace',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule],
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
          <button
            type="button"
            (click)="loadTasks()"
            class="min-h-9 cursor-pointer rounded-md bg-primary px-4 text-xs font-semibold text-primary-foreground"
          >
            Refresh
          </button>
        </div>
      </div>

      @if (loading()) {
        <p aria-busy="true" class="text-sm text-muted-foreground">Loading task runs...</p>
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
                      <span
                        class="inline-flex items-center gap-1 rounded-sm border border-border px-2 py-0.5 font-semibold uppercase"
                      >
                        <span aria-hidden="true">{{ statusIcon(task.status) }}</span>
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
                <pre
                  class="m-0 max-h-60 overflow-auto rounded-md border border-border bg-background p-3 text-xs"
                ><code>{{ t.last_diff || '(no diff captured)' }}</code></pre>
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

  protected readonly statusOptions = STATUS_OPTIONS;
  protected readonly statusFilter = signal<string>('all');
  protected readonly loading = signal(false);
  protected readonly errorMsg = signal<string | null>(null);
  protected readonly tasks = signal<TaskRun[]>([]);
  protected readonly selectedTask = signal<TaskRun | null>(null);

  protected statusIcon(status: string): string {
    switch (status) {
      case 'passed':
        return '✓';
      case 'escalated':
        return '▲';
      case 'running':
        return '●';
      default:
        return '○';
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
