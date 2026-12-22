import { Component, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import type { TurnItemRecord } from '../../core/rpc/rpc.types';
import { A11yAnnouncerService } from '../../core/state/a11y-announcer.service';
import { MarkdownRenderService } from '../../core/state/markdown-render.service';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkBadgeComponent } from '../../components/ui/badge.component';
import { LkButtonComponent } from '../../components/ui/button.component';
import { LkCardComponent } from '../../components/ui/card.component';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  streaming?: boolean;
}

@Component({
  selector: 'app-chat-page',
  imports: [FormsModule, LkCardComponent, LkButtonComponent, LkBadgeComponent],
  template: `
    <div class="flex h-full flex-col gap-4">
      <header class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">Chat Workspace</h1>
          <p class="text-xs text-[var(--muted-foreground)]">Local LiteRT-LM runtime (Gemma 4 E4B)</p>
        </div>
        <div class="flex items-center gap-2">
          <lk-badge [tone]="rpc.connected() ? 'accent' : 'danger'">
            {{ rpc.connected() ? 'Daemon connected' : 'Disconnected' }}
          </lk-badge>
          <lk-button
            variant="outline"
            size="sm"
            [ariaExpanded]="inspectorOpen()"
            ariaControls="workspace-inspector"
            (click)="inspectorOpen.set(!inspectorOpen())"
          >
            {{ inspectorOpen() ? 'Hide Inspector' : 'Show Inspector' }}
          </lk-button>
        </div>
      </header>

      <div class="grid min-h-0 flex-1 grid-cols-1 gap-4 lg:grid-cols-12">
        <div class="flex min-h-0 flex-col gap-3" [class.lg:col-span-8]="inspectorOpen()" [class.lg:col-span-12]="!inspectorOpen()">
          <div
            role="log"
            aria-label="Conversation messages"
            class="flex-1 space-y-3 overflow-y-auto rounded-xl border bg-[var(--card)] p-4"
          >
            @if (messages().length === 0) {
              <p class="text-sm text-[var(--muted-foreground)]">
                Start a local coding session. Use <code>@file</code> to attach context or <code>/goal</code> to verify tasks.
              </p>
            } @else {
              @for (msg of messages(); track msg.id) {
                <article class="space-y-1" [attr.aria-busy]="msg.streaming ? 'true' : null">
                  <div class="text-xs font-semibold text-[var(--primary-text)]">
                    {{ msg.role === 'user' ? 'You' : 'Buddhi' }}
                  </div>
                  @if (msg.role === 'assistant') {
                    <div class="prose prose-sm max-w-none text-sm" [innerHTML]="md.renderSafe(msg.text)"></div>
                  } @else {
                    <div class="whitespace-pre-wrap text-sm">{{ msg.text }}</div>
                  }
                </article>
              }
            }
          </div>

          <form class="flex gap-2" (ngSubmit)="send()">
            <label for="chat-prompt" class="sr-only">Prompt</label>
            <textarea
              id="chat-prompt"
              name="prompt"
              [(ngModel)]="promptText"
              rows="2"
              placeholder="Ask Buddhi about your workspace..."
              class="flex-1 rounded-lg border bg-[var(--input)] p-2 text-sm text-[var(--foreground)]"
            ></textarea>
            @if (sending()) {
              <lk-button type="button" variant="destructive" (click)="stopGenerating()">
                Stop generating
              </lk-button>
            } @else {
              <lk-button type="submit" variant="primary" [disabled]="!promptText.trim()">
                Send
              </lk-button>
            }
          </form>
        </div>

        @if (inspectorOpen()) {
          <aside id="workspace-inspector" aria-label="Workspace inspector" class="space-y-3 lg:col-span-4">
            <lk-card heading="Git Diff / Status">
              <lk-button variant="outline" size="sm" (click)="loadStatus()">Refresh status</lk-button>
              <pre class="mt-2 max-h-48 overflow-auto rounded bg-[var(--muted)] p-2 text-xs">{{ gitStatusText() || 'Click refresh to inspect workspace status.' }}</pre>
            </lk-card>
            <lk-card heading=".agents/ Active Context">
              <p class="text-xs text-[var(--muted-foreground)]">
                Skills: {{ store.skills().length }} · Rules: {{ store.rules().length }} · MCP: {{ store.mcpServers().length }}
              </p>
            </lk-card>
          </aside>
        }
      </div>
    </div>
  `,
})
export class ChatPageComponent {
  protected readonly rpc = inject(RpcClientService);
  protected readonly store = inject(WorkspaceStoreService);
  protected readonly md = inject(MarkdownRenderService);
  private readonly announcer = inject(A11yAnnouncerService);

  protected readonly messages = signal<ChatMessage[]>([]);
  protected readonly sending = signal(false);
  protected readonly inspectorOpen = signal(true);
  protected readonly gitStatusText = signal('');
  protected readonly activeTurnId = signal<string | null>(null);
  protected promptText = '';
  private activeAssistantMsgId: string | null = null;

  constructor() {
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
        msgs.map((m) => (m.id === targetId ? { ...m, text: m.text + delta } : m))
      );
    });

    effect(() => {
      const tid = this.store.activeThreadId();
      this.rpc.resyncRequired();
      if (tid && this.rpc.connected() && !this.sending()) {
        void this.loadThreadMessages(tid);
      }
    });
  }

  private async loadThreadMessages(threadId: string): Promise<void> {
    try {
      const res = await this.rpc.call<{ items: TurnItemRecord[] }>('thread/get', {
        thread_id: threadId,
      });
      const loaded: ChatMessage[] = (res.items ?? [])
        .filter((i) => i.item_type === 'user_message' || i.item_type === 'assistant_message')
        .map((i) => ({
          id: i.id,
          role: i.item_type === 'user_message' ? 'user' : 'assistant',
          text: i.content_text ?? '',
        }));
      this.messages.set(loaded);
    } catch {
      // Ignore if thread is not yet persisted
    }
  }

  protected async send(): Promise<void> {
    const prompt = this.promptText.trim();
    if (!prompt) return;
    this.promptText = '';
    this.messages.update((m) => [...m, { id: `u-${Date.now()}`, role: 'user', text: prompt }]);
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
      }
      if (this.rpc.connected() && threadId) {
        const assistantId = `a-${Date.now()}`;
        this.activeAssistantMsgId = assistantId;
        this.messages.update((m) => [
          ...m,
          { id: assistantId, role: 'assistant', text: '', streaming: true },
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
              : m
          )
        );
        this.announcer.announce('Response ready.');
      } else {
        this.messages.update((m) => [
          ...m,
          {
            id: `a-${Date.now()}`,
            role: 'assistant',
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

  protected async loadStatus(): Promise<void> {
    if (!this.rpc.connected()) return;
    const res = await this.rpc.call<{ stdout?: string; stderr?: string }>('git/status');
    this.gitStatusText.set(res.stdout || res.stderr || 'Clean working tree.');
  }
}
