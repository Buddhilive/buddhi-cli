import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import { Component, OnInit, PLATFORM_ID, inject, signal, viewChild } from '@angular/core';
import { Router, RouterOutlet } from '@angular/router';
import { ApprovalDialogComponent } from './components/approval-dialog.component';
import {
  LkAlertDialog,
  LkAlertDialogAction,
  LkAlertDialogCancel,
  LkAlertDialogContent,
  LkAlertDialogDescription,
  LkAlertDialogFooter,
  LkAlertDialogHeader,
  LkAlertDialogTitle,
} from './components/ui/alert-dialog';
import { messagesToMarkdown } from './components/ui/conversation';
import { LkSidebarInset, LkSidebarProvider } from './components/ui/sidebar';
import { LkToaster } from './components/ui/sonner';
import { TicketAuthService } from './core/auth/ticket-auth.service';
import { RpcClientService } from './core/rpc/rpc-client.service';
import type { ThreadSummary, TurnItemRecord } from './core/rpc/rpc.types';
import { A11yAnnouncerService } from './core/state/a11y-announcer.service';
import { ThemeService } from './core/state/theme.service';
import { WorkspaceStoreService } from './core/state/workspace-store.service';
import { AppSidebarComponent } from './features/shell/app-sidebar.component';
import { LkToastService } from './services/toast.service';

@Component({
  selector: 'app-root',
  imports: [
    RouterOutlet,
    ApprovalDialogComponent,
    AppSidebarComponent,
    LkAlertDialog,
    LkAlertDialogContent,
    LkAlertDialogHeader,
    LkAlertDialogTitle,
    LkAlertDialogDescription,
    LkAlertDialogFooter,
    LkAlertDialogCancel,
    LkAlertDialogAction,
    LkSidebarProvider,
    LkSidebarInset,
    LkToaster,
  ],
  host: {
    class: 'block h-svh w-full min-w-0',
  },
  templateUrl: './app.html',
})
export class App implements OnInit {
  protected readonly theme = inject(ThemeService);
  protected readonly announcer = inject(A11yAnnouncerService);
  protected readonly store = inject(WorkspaceStoreService);
  private readonly auth = inject(TicketAuthService);
  private readonly rpc = inject(RpcClientService);
  private readonly router = inject(Router);
  private readonly toast = inject(LkToastService);
  private readonly doc = inject(DOCUMENT);
  private readonly isBrowser = isPlatformBrowser(inject(PLATFORM_ID));
  private readonly sidebarProvider = viewChild(LkSidebarProvider);

  protected readonly deleteDialogOpen = signal(false);
  protected readonly deleteTarget = signal<ThreadSummary | null>(null);

  async ngOnInit(): Promise<void> {
    if (!this.isBrowser) return;
    await this.auth.subscribeDesktopEvents((token, baseUrl) => {
      this.rpc.connect(token, baseUrl || undefined);
    });
    const token = await this.auth.exchangeTicket();
    if (token) {
      this.rpc.connect(token, this.auth.daemonBaseUrl() || undefined);
    }
  }

  protected onNewChat(): void {
    this.store.activeThreadId.set(null);
    this.store.activeGoal.set(null);
    this.store.clearTraces();
    void this.router.navigate(['/chat']);
    this.closeMobileSidebar();
  }

  protected onSelectThread(threadId: string): void {
    this.store.activeThreadId.set(threadId);
    void this.store.refreshActiveGoal();
    this.closeMobileSidebar();
  }

  protected openDeleteDialog(thread: ThreadSummary): void {
    this.deleteTarget.set(thread);
    this.deleteDialogOpen.set(true);
  }

  protected async confirmDeleteThread(): Promise<void> {
    const target = this.deleteTarget();
    this.deleteDialogOpen.set(false);
    if (!target || !this.rpc.connected()) return;
    try {
      await this.rpc.call('thread/delete', { thread_id: target.id });
      if (this.store.activeThreadId() === target.id) {
        this.store.activeThreadId.set(null);
        this.store.activeGoal.set(null);
        void this.router.navigate(['/chat'], { replaceUrl: true });
      }
      await this.store.refreshThreads();
      this.toast.success('Conversation deleted');
    } catch {
      this.toast.error('Failed to delete conversation');
    }
  }

  protected async onExportThread(thread: ThreadSummary): Promise<void> {
    if (!this.isBrowser || !this.rpc.connected()) return;
    try {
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
    } catch {
      this.toast.error('Failed to export conversation');
    }
  }

  protected closeMobileSidebar(): void {
    this.sidebarProvider()?.sidebar.setOpenMobile(false);
  }
}
