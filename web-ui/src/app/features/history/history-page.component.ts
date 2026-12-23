import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import { Component, OnInit, PLATFORM_ID, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { LucideDownload, LucideMessageSquare, LucideRefreshCw, LucideTrash2 } from '@lucide/angular';
import {
  LkAlertDialog,
  LkAlertDialogAction,
  LkAlertDialogCancel,
  LkAlertDialogContent,
  LkAlertDialogDescription,
  LkAlertDialogFooter,
  LkAlertDialogHeader,
  LkAlertDialogTitle,
} from '../../components/ui/alert-dialog';
import { LkBadge } from '../../components/ui/badge';
import { LkButton } from '../../components/ui/button';
import {
  LkCard,
  LkCardContent,
  LkCardDescription,
  LkCardHeader,
  LkCardTitle,
} from '../../components/ui/card';
import { messagesToMarkdown } from '../../components/ui/conversation';
import { LkInput } from '../../components/ui/input';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import type { ThreadSummary, TurnItemRecord } from '../../core/rpc/rpc.types';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkToastService } from '../../services/toast.service';
import { AppHeaderComponent } from '../shell/app-header.component';

@Component({
  selector: 'app-history-page',
  imports: [
    LucideDownload,
    LucideMessageSquare,
    LucideRefreshCw,
    LucideTrash2,
    AppHeaderComponent,
    LkAlertDialog,
    LkAlertDialogContent,
    LkAlertDialogHeader,
    LkAlertDialogTitle,
    LkAlertDialogDescription,
    LkAlertDialogFooter,
    LkAlertDialogCancel,
    LkAlertDialogAction,
    LkBadge,
    LkButton,
    LkCard,
    LkCardHeader,
    LkCardTitle,
    LkCardDescription,
    LkCardContent,
    LkInput,
  ],
  host: {
    class: 'flex h-full min-h-0 flex-col bg-background text-foreground',
  },
  template: `
    <app-header pageTitle="History" />

    <div class="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
      <div class="mx-auto flex max-w-4xl flex-col gap-6">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div class="space-y-1">
            <h1 class="text-2xl font-semibold tracking-tight">History</h1>
            <p class="text-sm text-muted-foreground">Local SQLite thread archive.</p>
          </div>
          <div class="flex items-center gap-2">
            <label for="history-search" class="sr-only">Search history</label>
            <input
              lkInput
              id="history-search"
              type="search"
              placeholder="Search threads..."
              class="h-8 w-52 text-xs"
              [value]="query()"
              (input)="query.set($any($event.target).value)"
            />
            <button lkButton type="button" variant="outline" size="sm" (click)="store.refreshThreads()">
              <svg lucideRefreshCw class="size-4" aria-hidden="true" />
              Refresh
            </button>
          </div>
        </div>

        <div class="grid gap-3">
          @for (t of filteredThreads(); track t.id) {
            <section lkCard>
              <div lkCardHeader class="pb-3">
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <h2 lkCardTitle class="text-base">{{ t.title || t.id }}</h2>
                  <div class="flex gap-1.5">
                    <span lkBadge variant="outline">{{ t.source }}</span>
                    <span lkBadge variant="secondary">{{ t.status }}</span>
                  </div>
                </div>
                <p lkCardDescription class="font-mono text-xs tabular-nums">
                  {{ t.token_usage_total }} tokens · {{ t.updated_at }}
                </p>
              </div>
              <div lkCardContent class="flex flex-wrap gap-2">
                <button lkButton type="button" size="sm" (click)="openThread(t.id)">
                  <svg lucideMessageSquare class="size-3.5" aria-hidden="true" />
                  Open
                </button>
                <button lkButton type="button" variant="outline" size="sm" (click)="exportThread(t)">
                  <svg lucideDownload class="size-3.5" aria-hidden="true" />
                  Export MD
                </button>
                <button lkButton type="button" variant="destructive" size="sm" (click)="requestDelete(t)">
                  <svg lucideTrash2 class="size-3.5" aria-hidden="true" />
                  Delete
                </button>
              </div>
            </section>
          } @empty {
            <section lkCard>
              <div lkCardHeader>
                <h2 lkCardTitle>No conversations found</h2>
                <p lkCardDescription>Run a chat turn or CLI exec to populate local history.</p>
              </div>
            </section>
          }
        </div>
      </div>
    </div>

    <lk-alert-dialog [open]="deleteOpen()" (openChange)="deleteOpen.set($event)">
      <lk-alert-dialog-content>
        <lk-alert-dialog-header>
          <h2 lkAlertDialogTitle>Delete conversation?</h2>
          <p lkAlertDialogDescription>
            This permanently deletes <strong>{{ deleteTarget()?.title || deleteTarget()?.id }}</strong>.
          </p>
        </lk-alert-dialog-header>
        <lk-alert-dialog-footer>
          <button lkAlertDialogCancel type="button">Cancel</button>
          <button lkAlertDialogAction type="button" variant="destructive" (click)="confirmDelete()">
            Delete
          </button>
        </lk-alert-dialog-footer>
      </lk-alert-dialog-content>
    </lk-alert-dialog>
  `,
})
export class HistoryPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);
  private readonly router = inject(Router);
  private readonly toast = inject(LkToastService);
  private readonly doc = inject(DOCUMENT);
  private readonly isBrowser = isPlatformBrowser(inject(PLATFORM_ID));

  protected readonly query = signal('');
  protected readonly deleteOpen = signal(false);
  protected readonly deleteTarget = signal<ThreadSummary | null>(null);

  protected readonly filteredThreads = computed(() => {
    const q = this.query().trim().toLowerCase();
    const list = this.store.threads();
    if (!q) return list;
    return list.filter((t) => (t.title || t.id).toLowerCase().includes(q));
  });

  ngOnInit(): void {
    void this.store.refreshThreads();
  }

  protected openThread(threadId: string): void {
    this.store.activeThreadId.set(threadId);
    void this.router.navigate(['/chat', threadId]);
  }

  protected requestDelete(thread: ThreadSummary): void {
    this.deleteTarget.set(thread);
    this.deleteOpen.set(true);
  }

  protected async confirmDelete(): Promise<void> {
    const target = this.deleteTarget();
    this.deleteOpen.set(false);
    if (!target || !this.rpc.connected()) return;
    await this.rpc.call('thread/delete', { thread_id: target.id });
    if (this.store.activeThreadId() === target.id) {
      this.store.activeThreadId.set(null);
    }
    await this.store.refreshThreads();
    this.toast.success('Conversation deleted');
  }

  protected async exportThread(thread: ThreadSummary): Promise<void> {
    if (!this.isBrowser || !this.rpc.connected()) return;
    const res = await this.rpc.call<{ items: TurnItemRecord[] }>('thread/get', {
      thread_id: thread.id,
    });
    const exportable = (res.items ?? [])
      .filter((i) => i.item_type === 'user_message' || i.item_type === 'assistant_message')
      .map((i) => ({
        role: i.item_type === 'user_message' ? 'User' : 'Assistant',
        content: i.content_text ?? '',
        timestamp: i.created_at,
      }));
    const markdown = messagesToMarkdown(exportable);
    if (!markdown) {
      this.toast.info('Nothing to export yet');
      return;
    }
    const blob = new Blob([markdown], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = this.doc.createElement('a');
    link.href = url;
    link.download = `${thread.id}-transcript.md`;
    link.click();
    URL.revokeObjectURL(url);
  }
}
