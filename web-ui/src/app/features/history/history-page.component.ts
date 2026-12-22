import { Component, OnInit, inject } from '@angular/core';
import { Router } from '@angular/router';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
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
              <span>Source: {{ t.source }} · Status: {{ t.status }} · Tokens: {{ t.token_usage_total }}</span>
              <div class="flex gap-2">
                <lk-button variant="primary" size="sm" (click)="openThread(t.id)">Open</lk-button>
                <lk-button variant="destructive" size="sm" (click)="deleteThread(t.id)">Delete</lk-button>
              </div>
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
  private readonly rpc = inject(RpcClientService);
  private readonly router = inject(Router);

  ngOnInit(): void {
    void this.store.refreshThreads();
  }

  protected openThread(threadId: string): void {
    this.store.activeThreadId.set(threadId);
    void this.router.navigate(['/chat']);
  }

  protected async deleteThread(threadId: string): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('thread/delete', { thread_id: threadId });
    if (this.store.activeThreadId() === threadId) {
      this.store.activeThreadId.set(null);
    }
    await this.store.refreshThreads();
  }
}
