import { Component, computed, effect, inject, input, signal } from '@angular/core';
import { Router } from '@angular/router';
import {
  LucideChevronDown,
  LucidePanelRightClose,
  LucidePanelRightOpen,
  LucideSparkles,
  LucideTerminal,
  LucideWrench,
} from '@lucide/angular';
import { LkBadge } from '../../components/ui/badge';
import { LkBubble, LkBubbleContent } from '../../components/ui/bubble';
import { LkButton } from '../../components/ui/button';
import {
  LkCollapsible,
  LkCollapsibleContent,
  LkCollapsibleTrigger,
} from '../../components/ui/collapsible';
import {
  LkConversation,
  LkConversationContent,
  LkConversationEmptyState,
  LkConversationScrollButton,
} from '../../components/ui/conversation';
import {
  LkSheet,
  LkSheetContent,
  LkSheetDescription,
  LkSheetHeader,
  LkSheetTitle,
} from '../../components/ui/sheet';
import { LkSpinner } from '../../components/ui/spinner';
import { LkTabs, LkTabsContent, LkTabsList, LkTabsTrigger } from '../../components/ui/tabs';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import type { TurnItemRecord } from '../../core/rpc/rpc.types';
import { A11yAnnouncerService } from '../../core/state/a11y-announcer.service';
import { MarkdownRenderService } from '../../core/state/markdown-render.service';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { MobileService } from '../../services/mobile.service';
import { AppHeaderComponent } from '../shell/app-header.component';
import { ChatGoalRailComponent } from './components/chat-goal-rail.component';
import { ChatPromptInputComponent } from './components/chat-prompt-input.component';
import { ChatTracePanelComponent } from './components/chat-trace-panel.component';
import { ReviewInspectorComponent } from './components/review-inspector.component';

interface TimelineMessage {
  id: string;
  kind: 'user' | 'assistant' | 'reasoning' | 'tool_call' | 'tool_result';
  text: string;
  toolName?: string;
  status?: string;
  streaming?: boolean;
}

@Component({
  selector: 'app-chat-page',
  imports: [
    LucideChevronDown,
    LucidePanelRightClose,
    LucidePanelRightOpen,
    LucideSparkles,
    LucideTerminal,
    LucideWrench,
    AppHeaderComponent,
    ChatGoalRailComponent,
    ChatPromptInputComponent,
    ChatTracePanelComponent,
    ReviewInspectorComponent,
    LkBadge,
    LkBubble,
    LkBubbleContent,
    LkButton,
    LkCollapsible,
    LkCollapsibleContent,
    LkCollapsibleTrigger,
    LkConversation,
    LkConversationContent,
    LkConversationEmptyState,
    LkConversationScrollButton,
    LkSheet,
    LkSheetContent,
    LkSheetHeader,
    LkSheetTitle,
    LkSheetDescription,
    LkSpinner,
    LkTabs,
    LkTabsContent,
    LkTabsList,
    LkTabsTrigger,
  ],
  host: {
    class: 'flex h-full min-h-0 flex-1 flex-col bg-background text-foreground',
  },
  template: `
    <app-header [pageTitle]="headerTitle()">
      <button
        headerActions
        lkButton
        type="button"
        variant="outline"
        size="sm"
        class="h-7 gap-1.5 text-xs"
        [attr.aria-expanded]="inspectorOpen()"
        aria-controls="workspace-inspector"
        (click)="inspectorOpen.set(!inspectorOpen())"
      >
        @if (inspectorOpen()) {
          <svg lucidePanelRightClose class="size-3.5" aria-hidden="true" />
          <span class="hidden sm:inline">Hide Inspector</span>
        } @else {
          <svg lucidePanelRightOpen class="size-3.5" aria-hidden="true" />
          <span class="hidden sm:inline">Inspector</span>
        }
      </button>
    </app-header>

    <div class="flex min-h-0 flex-1 overflow-hidden">
      <div class="flex min-h-0 min-w-0 flex-1 flex-col">
        <lk-tabs
          [value]="activeTab()"
          (valueChange)="activeTab.set($event)"
          class="flex min-h-0 flex-1 flex-col gap-0"
        >
          <div class="flex shrink-0 items-center justify-between border-b border-border px-4">
            <lk-tabs-list variant="line" class="h-10" aria-label="Chat workspace views">
              <button lkTabsTrigger value="chat" class="px-3">Chat</button>
              <button lkTabsTrigger value="trace" class="gap-1.5 px-3">
                Trace
                @if (store.taskTraces().length > 0) {
                  <span lkBadge variant="secondary" class="px-1.5 text-[10px]">
                    {{ store.taskTraces().length }}
                  </span>
                }
              </button>
            </lk-tabs-list>
          </div>

          <lk-tabs-content value="chat" class="relative flex min-h-0 flex-1 flex-col overflow-hidden rounded-none">
            <div role="log" aria-label="Conversation messages" class="flex min-h-0 flex-1 flex-col overflow-hidden">
              <lk-conversation class="flex-1">
                <lk-conversation-content class="mx-auto w-full max-w-3xl gap-5 px-4 py-5">
                  @if (messages().length === 0) {
                    <lk-conversation-empty-state
                      class="min-h-64"
                      title="Start a local coding session"
                      description="Ask about this workspace, inspect diffs in the Review Inspector, or run /goal for verification-gated tasks."
                    />
                  } @else {
                    @for (msg of messages(); track msg.id) {
                      @switch (msg.kind) {
                        @case ('user') {
                          <div class="flex justify-end">
                            <lk-bubble variant="secondary" align="end" class="max-w-[85%]">
                              <lk-bubble-content class="px-3.5 py-2 whitespace-pre-wrap text-sm">
                                {{ msg.text }}
                              </lk-bubble-content>
                            </lk-bubble>
                          </div>
                        }
                        @case ('assistant') {
                          <article class="space-y-1.5" [attr.aria-busy]="msg.streaming ? 'true' : null">
                            <div class="flex items-center gap-2 text-xs font-medium text-primary-text">
                              <span>Buddhi</span>
                              @if (msg.streaming) {
                                <lk-spinner class="size-3" ariaLabel="Generating response" />
                              }
                            </div>
                            <div class="buddhi-prose" [innerHTML]="md.renderSafe(msg.text)"></div>
                          </article>
                        }
                        @case ('reasoning') {
                          <lk-collapsible [open]="false" class="rounded-lg border border-border bg-muted/40 px-3 py-2 text-xs">
                            <button
                              lkCollapsibleTrigger
                              type="button"
                              class="flex w-full items-center gap-2 text-left font-medium text-muted-foreground hover:text-foreground"
                            >
                              <svg lucideSparkles class="size-3.5" aria-hidden="true" />
                              <span class="flex-1">Reasoning</span>
                              <svg lucideChevronDown class="size-3.5" aria-hidden="true" />
                            </button>
                            <lk-collapsible-content class="mt-2 border-t border-border pt-2 whitespace-pre-wrap text-muted-foreground">
                              {{ msg.text }}
                            </lk-collapsible-content>
                          </lk-collapsible>
                        }
                        @case ('tool_call') {
                          <lk-collapsible [open]="false" class="rounded-lg border border-border bg-card px-3 py-2 text-xs">
                            <button
                              lkCollapsibleTrigger
                              type="button"
                              class="flex w-full items-center gap-2 text-left font-medium"
                            >
                              <svg lucideWrench class="size-3.5 text-primary" aria-hidden="true" />
                              <span class="font-mono">{{ msg.toolName || 'tool_call' }}</span>
                              @if (msg.status) {
                                <span lkBadge variant="outline" class="ml-auto text-[10px]">{{ msg.status }}</span>
                              }
                              <svg lucideChevronDown class="size-3.5 text-muted-foreground" aria-hidden="true" />
                            </button>
                            <lk-collapsible-content class="mt-2 border-t border-border pt-2">
                              <pre class="max-h-48 overflow-auto font-mono text-[11px] text-muted-foreground">{{ msg.text }}</pre>
                            </lk-collapsible-content>
                          </lk-collapsible>
                        }
                        @case ('tool_result') {
                          <lk-collapsible [open]="false" class="rounded-lg border border-border bg-muted/50 px-3 py-2 text-xs">
                            <button
                              lkCollapsibleTrigger
                              type="button"
                              class="flex w-full items-center gap-2 text-left font-medium text-muted-foreground"
                            >
                              <svg lucideTerminal class="size-3.5" aria-hidden="true" />
                              <span class="font-mono">{{ msg.toolName || 'tool_result' }}</span>
                              <span lkBadge variant="secondary" class="ml-auto text-[10px]">result</span>
                              <svg lucideChevronDown class="size-3.5" aria-hidden="true" />
                            </button>
                            <lk-collapsible-content class="mt-2 border-t border-border pt-2">
                              <pre class="max-h-48 overflow-auto font-mono text-[11px]">{{ msg.text }}</pre>
                            </lk-collapsible-content>
                          </lk-collapsible>
                        }
                      }
                    }
                  }
                </lk-conversation-content>
                <lk-conversation-scroll-button />
              </lk-conversation>
            </div>

            <div class="shrink-0 space-y-2 px-4 pt-2">
              <app-chat-goal-rail />
            </div>

            <app-chat-prompt-input
              [sending]="sending()"
              [usedTokens]="store.activeThread()?.token_usage_total ?? 0"
              (sendPrompt)="send($event)"
              (stop)="stopGenerating()"
              (slashNew)="startNewChat()"
            />
          </lk-tabs-content>

          <lk-tabs-content value="trace" class="flex min-h-0 flex-1 flex-col overflow-hidden rounded-none">
            <app-chat-trace-panel />
          </lk-tabs-content>
        </lk-tabs>
      </div>

      @if (!mobile.isMobile() && inspectorOpen()) {
        <aside id="workspace-inspector" aria-label="Workspace inspector" class="hidden w-80 shrink-0 lg:flex xl:w-96 flex-col">
          <app-review-inspector class="flex-1" />
        </aside>
      }
    </div>

    @if (mobile.isMobile()) {
      <lk-sheet [open]="inspectorOpen()" (openChange)="inspectorOpen.set($event)">
        <lk-sheet-content side="right" class="w-[92vw] max-w-md p-0">
          <lk-sheet-header class="sr-only">
            <lk-sheet-title>Review Inspector</lk-sheet-title>
            <lk-sheet-description>Workspace changes, files, terminal, and context.</lk-sheet-description>
          </lk-sheet-header>
          <app-review-inspector class="h-full border-l-0" />
        </lk-sheet-content>
      </lk-sheet>
    }
  `,
})
export class ChatPageComponent {
  readonly id = input<string | undefined>(undefined);

  protected readonly rpc = inject(RpcClientService);
  protected readonly store = inject(WorkspaceStoreService);
  protected readonly md = inject(MarkdownRenderService);
  protected readonly mobile = inject(MobileService);
  private readonly router = inject(Router);
  private readonly announcer = inject(A11yAnnouncerService);

  protected readonly activeTab = signal('chat');
  protected readonly messages = signal<TimelineMessage[]>([]);
  protected readonly sending = signal(false);
  protected readonly inspectorOpen = signal(true);
  protected readonly activeTurnId = signal<string | null>(null);
  private activeAssistantMsgId: string | null = null;

  protected readonly headerTitle = computed(() => {
    const active = this.store.activeThread();
    return active?.title || 'Chat Workspace';
  });

  constructor() {
    effect(() => {
      const routeId = this.id();
      if (routeId && routeId !== this.store.activeThreadId()) {
        this.store.activeThreadId.set(routeId);
        void this.store.refreshActiveGoal();
      } else if (!routeId && this.store.activeThreadId() !== null && !this.sending()) {
        // Keep selected thread if navigated from history without param
      }
    });

    effect(() => {
      const ev = this.rpc.lastEvent();
      if (!ev || ev.method !== 'item.delta' || !this.activeAssistantMsgId) return;
      const delta = typeof ev.params['delta'] === 'string' ? ev.params['delta'] : '';
      const turnId = typeof ev.params['turn_id'] === 'string' ? ev.params['turn_id'] : null;
      if (turnId) {
        this.activeTurnId.set(turnId);
      }
      if (!delta) return;
      const targetId = this.activeAssistantMsgId;
      this.messages.update((msgs) =>
        msgs.map((m) => (m.id === targetId ? { ...m, text: m.text + delta } : m)),
      );
    });

    effect(() => {
      const tid = this.store.activeThreadId();
      this.rpc.resyncRequired();
      if (tid && this.rpc.connected() && !this.sending()) {
        void this.loadThreadMessages(tid);
      } else if (!tid && !this.sending()) {
        this.messages.set([]);
      }
    });
  }

  private async loadThreadMessages(threadId: string): Promise<void> {
    try {
      const res = await this.rpc.call<{ items: TurnItemRecord[] }>('thread/get', {
        thread_id: threadId,
      });
      const loaded: TimelineMessage[] = [];
      for (const item of res.items ?? []) {
        if (item.item_type === 'user_message') {
          loaded.push({ id: item.id, kind: 'user', text: item.content_text ?? '' });
        } else if (item.item_type === 'assistant_message') {
          loaded.push({ id: item.id, kind: 'assistant', text: item.content_text ?? '' });
        } else if (item.item_type === 'reasoning') {
          loaded.push({ id: item.id, kind: 'reasoning', text: item.content_text ?? '' });
        } else if (item.item_type === 'tool_call') {
          loaded.push({
            id: item.id,
            kind: 'tool_call',
            toolName: item.tool_name ?? undefined,
            status: item.status,
            text: item.content_text || JSON.stringify(item.payload ?? {}, null, 2),
          });
        } else if (item.item_type === 'tool_result') {
          loaded.push({
            id: item.id,
            kind: 'tool_result',
            toolName: item.tool_name ?? undefined,
            status: item.status,
            text: item.content_text || JSON.stringify(item.payload ?? {}, null, 2),
          });
        }
      }
      this.messages.set(loaded);
    } catch {
      // Ignore if thread is not yet persisted
    }
  }

  protected startNewChat(): void {
    this.store.activeThreadId.set(null);
    this.store.activeGoal.set(null);
    this.store.clearTraces();
    this.messages.set([]);
    void this.router.navigate(['/chat']);
  }

  protected async send(prompt: string): Promise<void> {
    if (!prompt.trim()) return;
    this.messages.update((m) => [...m, { id: `u-${Date.now()}`, kind: 'user', text: prompt }]);
    this.sending.set(true);
    this.announcer.announce('Generating response.');
    try {
      let threadId = this.store.activeThreadId();
      if (!threadId && this.rpc.connected()) {
        const created = await this.rpc.call<{ id: string }>('thread/create', {
          title: prompt.slice(0, 60),
          source: 'web',
        });
        threadId = created.id;
        this.store.activeThreadId.set(threadId);
        void this.store.refreshThreads();
        void this.router.navigate(['/chat', threadId], { replaceUrl: true });
      }
      if (this.rpc.connected() && threadId) {
        const assistantId = `a-${Date.now()}`;
        this.activeAssistantMsgId = assistantId;
        this.messages.update((m) => [
          ...m,
          { id: assistantId, kind: 'assistant', text: '', streaming: true },
        ]);
        const res = await this.rpc.call<{ final_text?: string; turn_id?: string }>('turn/start', {
          thread_id: threadId,
          prompt,
        });
        this.messages.update((msgs) =>
          msgs.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  text: m.text || res.final_text || '(Completed)',
                  streaming: false,
                }
              : m,
          ),
        );
        void this.store.refreshThreads();
        void this.store.refreshActiveGoal();
        this.announcer.announce('Response ready.');
      } else {
        this.messages.update((m) => [
          ...m,
          {
            id: `a-${Date.now()}`,
            kind: 'assistant',
            text: 'Daemon is not connected. Launch via `buddhi web` to authenticate.',
          },
        ]);
        this.announcer.announce('Daemon is not connected.');
      }
    } finally {
      this.activeAssistantMsgId = null;
      this.activeTurnId.set(null);
      this.sending.set(false);
    }
  }

  protected async stopGenerating(): Promise<void> {
    const turnId = this.activeTurnId();
    if (!this.rpc.connected() || !turnId) return;
    await this.rpc.call('turn/interrupt', { turn_id: turnId });
    this.announcer.announce('Generation stopped.');
  }
}
