import { Component, OnInit, inject } from '@angular/core';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkButtonComponent } from '../../components/ui/button.component';
import { LkCardComponent } from '../../components/ui/card.component';

@Component({
  selector: 'app-history-page',
  imports: [LkCardComponent, LkButtonComponent],
  template: `
    <div class="space-y-4">
      <header class="flex items-center justify-between">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">History</h1>
          <p class="text-xs text-[var(--muted-foreground)]">Local SQLite thread archive</p>
        </div>
        <lk-button variant="outline" size="sm" (click)="store.refreshThreads()">Refresh</lk-button>
      </header>

      <div class="grid gap-3">
        @for (t of store.threads(); track t.id) {
          <lk-card [heading]="t.title || t.id">
            <div class="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--muted-foreground)]">
              <span>Source: {{ t.source }} · Status: {{ t.status }}</span>
              <span>Tokens: {{ t.token_usage_total }}</span>
            </div>
          </lk-card>
        } @empty {
          <lk-card heading="No conversations yet">
            <p class="text-sm text-[var(--muted-foreground)]">Run a chat turn or CLI exec to populate history.</p>
          </lk-card>
        }
      </div>
    </div>
  `,
})
export class HistoryPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);

  ngOnInit(): void {
    void this.store.refreshThreads();
  }
}
