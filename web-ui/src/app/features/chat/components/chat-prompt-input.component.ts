import { Component, computed, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  LucideArrowUp,
  LucideCpu,
  LucideSquare,
  LucideTerminal,
} from '@lucide/angular';
import { LkBadge } from '../../../components/ui/badge';
import { LkButton } from '../../../components/ui/button';
import {
  LkDropdownMenuContent,
  LkDropdownMenuItem,
  LkDropdownMenuTrigger,
} from '../../../components/ui/dropdown-menu';
import { LkProgress } from '../../../components/ui/progress';
import { RpcClientService } from '../../../core/rpc/rpc-client.service';
import type { ModelEntry } from '../../../core/rpc/rpc.types';
import { WorkspaceStoreService } from '../../../core/state/workspace-store.service';

const SLASH_COMMANDS = [
  { cmd: '/goal ', label: '/goal', hint: 'Start a verification-gated goal' },
  { cmd: '/review', label: '/review', hint: 'Review workspace changes' },
  { cmd: '/new', label: '/new', hint: 'Start a new conversation' },
];

@Component({
  selector: 'app-chat-prompt-input',
  imports: [
    FormsModule,
    LucideArrowUp,
    LucideCpu,
    LucideSquare,
    LucideTerminal,
    LkBadge,
    LkButton,
    LkDropdownMenuContent,
    LkDropdownMenuItem,
    LkDropdownMenuTrigger,
    LkProgress,
  ],
  template: `
    <footer class="shrink-0 border-t border-border/60 bg-background/95 px-4 pt-2.5 pb-4">
      <div class="mx-auto flex w-full max-w-3xl flex-col gap-2">
        @if (showSlashMenu()) {
          <div
            role="group"
            aria-label="Slash commands"
            class="flex flex-wrap gap-1.5 rounded-lg border border-border bg-card p-1.5 shadow-xs"
          >
            @for (item of SLASH_COMMANDS; track item.label) {
              <button
                lkButton
                type="button"
                variant="ghost"
                size="sm"
                class="h-7 gap-1.5 text-xs"
                (click)="applySlash(item.cmd)"
              >
                <svg lucideTerminal class="size-3 text-primary" aria-hidden="true" />
                <span class="font-mono font-medium">{{ item.label }}</span>
                <span class="text-muted-foreground">{{ item.hint }}</span>
              </button>
            }
          </div>
        }

        <form
          class="rounded-xl border border-input bg-card shadow-xs transition-colors focus-within:border-ring focus-within:ring-2 focus-within:ring-ring/20"
          (ngSubmit)="submit()"
        >
          <label for="chat-prompt" class="sr-only">Prompt</label>
          <textarea
            id="chat-prompt"
            name="prompt"
            [(ngModel)]="draft"
            rows="2"
            placeholder="Ask BuddhiAI CLI, use /goal for verified tasks, or @file for context... (Enter to send, Shift+Enter for newline)"
            class="w-full resize-none bg-transparent px-3.5 pt-3 pb-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none"
            (keydown)="onKeydown($event)"
          ></textarea>

          <div class="flex flex-wrap items-center justify-between gap-2 border-t border-border/60 px-2.5 py-2">
            <div class="flex flex-wrap items-center gap-1.5">
              <button
                lkButton
                type="button"
                variant="ghost"
                size="sm"
                class="h-7 gap-1.5 text-xs text-muted-foreground"
                [lkDropdownMenuTrigger]="modelMenu"
                (click)="loadModels()"
              >
                <svg lucideCpu class="size-3.5" aria-hidden="true" />
                <span class="max-w-40 truncate font-mono">{{ store.activeModelName() }}</span>
              </button>
              <ng-template #modelMenu>
                <lk-dropdown-menu-content class="min-w-56">
                  @for (m of models(); track m.name) {
                    <button
                      lkDropdownMenuItem
                      type="button"
                      (click)="selectModel(m.name)"
                    >
                      <span class="truncate font-mono text-xs">{{ m.name }}</span>
                    </button>
                  } @empty {
                    <div class="px-2 py-1.5 text-xs text-muted-foreground">No local models found</div>
                  }
                </lk-dropdown-menu-content>
              </ng-template>

              <div class="hidden items-center gap-2 px-1 sm:flex">
                <lk-progress [value]="budgetPercent()" class="h-1.5 w-16" />
                <span
                  lkBadge
                  [variant]="budgetPercent() >= 70 ? 'destructive' : 'outline'"
                  class="text-[11px] tabular-nums"
                >
                  {{ usedTokens() }} / {{ contextBudget() }} tok
                </span>
              </div>
            </div>

            <div class="flex items-center gap-1.5">
              @if (sending()) {
                <button
                  lkButton
                  type="button"
                  variant="destructive"
                  size="sm"
                  (click)="stop.emit()"
                >
                  <svg lucideSquare class="size-3" aria-hidden="true" />
                  Stop generating
                </button>
              } @else {
                <button
                  lkButton
                  type="submit"
                  size="sm"
                  [disabled]="!draft.trim()"
                >
                  <svg lucideArrowUp class="size-3.5" aria-hidden="true" />
                  Send
                </button>
              }
            </div>
          </div>
        </form>
      </div>
    </footer>
  `,
})
export class ChatPromptInputComponent {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);

  readonly sending = input(false);
  readonly usedTokens = input(0);
  readonly sendPrompt = output<string>();
  readonly stop = output<void>();
  readonly slashNew = output<void>();

  protected readonly SLASH_COMMANDS = SLASH_COMMANDS;
  protected readonly models = signal<ModelEntry[]>([]);
  protected draft = '';

  protected readonly contextBudget = computed(() => this.store.systemInfo()?.context_budget ?? 8000);
  protected readonly budgetPercent = computed(() =>
    Math.min(100, Math.round((this.usedTokens() / Math.max(1, this.contextBudget())) * 100)),
  );
  protected readonly showSlashMenu = computed(() => this.draft.startsWith('/'));

  protected onKeydown(event: KeyboardEvent): void {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      this.submit();
    }
  }

  protected applySlash(cmd: string): void {
    if (cmd === '/new') {
      this.draft = '';
      this.slashNew.emit();
      return;
    }
    this.draft = cmd;
  }

  protected submit(): void {
    const text = this.draft.trim();
    if (!text || this.sending()) return;
    if (text === '/new') {
      this.draft = '';
      this.slashNew.emit();
      return;
    }
    this.draft = '';
    this.sendPrompt.emit(text);
  }

  protected async loadModels(): Promise<void> {
    if (!this.rpc.connected()) return;
    try {
      const res = await this.rpc.call<{ models: Array<ModelEntry | string> }>('model/list');
      this.models.set(
        (res.models ?? []).map((entry) =>
          typeof entry === 'string'
            ? { name: entry }
            : { name: String(entry.name || entry.raw || 'unknown'), size: entry.size, backend: entry.backend },
        ),
      );
    } catch {
      // Ignore error
    }
  }

  protected async selectModel(name: string): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('model/use', { model: name });
    this.store.activeModelName.set(name);
  }
}
