import { Component, inject } from '@angular/core';
import { LucideActivity, LucideTrash2 } from '@lucide/angular';
import { LkBadge } from '../../../components/ui/badge';
import { LkButton } from '../../../components/ui/button';
import { WorkspaceStoreService } from '../../../core/state/workspace-store.service';

@Component({
  selector: 'app-chat-trace-panel',
  imports: [LucideActivity, LucideTrash2, LkBadge, LkButton],
  host: {
    class: 'flex min-h-0 flex-1 flex-col overflow-hidden bg-background',
  },
  template: `
    <div class="flex shrink-0 items-center justify-between border-b border-border px-4 py-2.5">
      <div class="flex items-center gap-2 text-sm font-medium">
        <svg lucideActivity class="size-4 text-primary" aria-hidden="true" />
        <span>Execution Trace</span>
        <span lkBadge variant="secondary">{{ store.taskTraces().length }}</span>
      </div>
      <button
        lkButton
        type="button"
        variant="ghost"
        size="sm"
        [disabled]="store.taskTraces().length === 0"
        (click)="store.clearTraces()"
      >
        <svg lucideTrash2 class="size-3.5" aria-hidden="true" />
        Clear
      </button>
    </div>

    <div class="flex-1 overflow-y-auto p-4">
      <div class="mx-auto max-w-3xl space-y-2">
        @for (entry of store.taskTraces(); track $index) {
          <article class="flex items-start gap-3 rounded-lg border border-border bg-card p-3 text-xs">
            <span
              lkBadge
              [variant]="entry.phase === 'verify' ? 'default' : entry.phase === 'tool' ? 'secondary' : 'outline'"
              class="shrink-0 uppercase"
            >
              {{ entry.phase }}
            </span>
            <div class="min-w-0 flex-1 space-y-1">
              <div class="flex items-center justify-between gap-2 text-muted-foreground">
                <span class="font-mono">{{ entry.task_id }}</span>
                <div class="flex items-center gap-2 tabular-nums">
                  @if (entry.token_usage !== undefined) {
                    <span>{{ entry.token_usage }} tok</span>
                  }
                  <time>{{ entry.timestamp }}</time>
                </div>
              </div>
              @if (entry.log_line) {
                <pre class="whitespace-pre-wrap font-mono text-foreground">{{ entry.log_line }}</pre>
              }
            </div>
          </article>
        } @empty {
          <div class="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
            Live <code>task.stream</code> phases (<code>context</code>, <code>reason</code>, <code>tool</code>, <code>verify</code>) will appear here during agent runs.
          </div>
        }
      </div>
    </div>
  `,
})
export class ChatTracePanelComponent {
  protected readonly store = inject(WorkspaceStoreService);
}
