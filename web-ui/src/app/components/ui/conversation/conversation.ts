import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import {
  booleanAttribute,
  Component,
  computed,
  Directive,
  inject,
  input,
  output,
  PLATFORM_ID,
} from '@angular/core';
import { LucideArrowDown, LucideDownload, LucideMessageSquare } from '@lucide/angular';
import { cn } from '../../../lib/utils/cn';
import { buttonVariants, type ButtonSize, type ButtonVariant } from '../button';
import {
  LkMessageScroller,
  LkMessageScrollerContent,
  LkMessageScrollerViewport,
} from '../message-scroller/message-scroller';
import { LkMessageScrollerController } from '../message-scroller/message-scroller.service';

export interface ConversationMessageExport {
  readonly role: string;
  readonly content: string;
  readonly timestamp?: string;
}

/**
 * Formats a conversation message array into clean Markdown for export.
 */
export function messagesToMarkdown(messages: readonly ConversationMessageExport[]): string {
  return messages
    .map((m) => {
      const heading = m.timestamp ? `### ${m.role} (${m.timestamp})` : `### ${m.role}`;
      return `${heading}\n\n${m.content}`;
    })
    .join('\n\n---\n\n');
}

/**
 * Top-level AI conversation viewport wrapping `LkMessageScroller` with sticky auto-scroll
 * and accessible log semantics.
 */
@Component({
  selector: 'lk-conversation',
  imports: [LkMessageScroller, LkMessageScrollerViewport],
  providers: [LkMessageScrollerController],
  host: {
    'data-slot': 'conversation',
    role: 'log',
    'aria-live': 'polite',
    'aria-relevant': 'additions',
    '[class]': 'hostClass()',
  },
  template: `
    <lk-message-scroller
      class="size-full"
      [autoScroll]="autoScroll()"
      [defaultScrollPosition]="defaultScrollPosition()"
    >
      <lk-message-scroller-viewport class="p-4">
        <ng-content />
      </lk-message-scroller-viewport>
      <ng-content select="lk-conversation-scroll-button, [lkConversationScrollButton]" />
      <ng-content select="lk-conversation-download, [lkConversationDownload]" />
    </lk-message-scroller>
  `,
})
export class LkConversation {
  readonly controller = inject(LkMessageScrollerController);
  readonly autoScroll = input(true, { transform: booleanAttribute });
  readonly defaultScrollPosition = input<'start' | 'end' | 'last-anchor'>('end');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('relative flex size-full min-h-0 flex-1 flex-col overflow-hidden', this.class()),
  );
}

/**
 * Content wrapper inside `LkConversation` coordinating message turn spacing.
 */
@Directive({
  selector: 'lk-conversation-content, [lkConversationContent]',
  hostDirectives: [LkMessageScrollerContent],
  host: {
    'data-slot': 'conversation-content',
    '[class]': 'hostClass()',
  },
})
export class LkConversationContent {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('flex flex-col gap-6 p-2', this.class()),
  );
}

/**
 * Empty state placeholder shown when a conversation has no messages yet.
 */
@Component({
  selector: 'lk-conversation-empty-state',
  imports: [LucideMessageSquare],
  host: {
    'data-slot': 'conversation-empty-state',
    '[class]': 'hostClass()',
  },
  template: `
    <div
      class="flex size-11 items-center justify-center rounded-xl border border-border bg-muted/50 text-muted-foreground"
      aria-hidden="true"
    >
      <ng-content select="[lkConversationEmptyIcon]">
        <svg lucideMessageSquare class="size-5" />
      </ng-content>
    </div>
    <div class="space-y-1">
      @if (title()) {
        <h3 class="text-sm font-medium text-foreground">{{ title() }}</h3>
      }
      @if (description()) {
        <p class="max-w-sm text-sm text-muted-foreground">{{ description() }}</p>
      }
    </div>
    <ng-content />
  `,
})
export class LkConversationEmptyState {
  readonly title = input<string>('No messages yet');
  readonly description = input<string>('Start a conversation to see messages appear here.');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'flex size-full min-h-48 flex-col items-center justify-center gap-3 p-8 text-center',
      this.class(),
    ),
  );
}

/**
 * Floating button that returns the conversation scroll viewport to the latest message.
 */
@Component({
  selector: 'lk-conversation-scroll-button, button[lkConversationScrollButton]',
  imports: [LucideArrowDown],
  host: {
    'data-slot': 'conversation-scroll-button',
    '[attr.type]': '"button"',
    '[attr.data-active]': 'isActive() ? "true" : "false"',
    '[attr.aria-hidden]': 'isActive() ? null : "true"',
    '[attr.tabindex]': 'isActive() ? null : -1',
    '[class]': 'hostClass()',
    '(click)': 'scrollToBottom()',
  },
  template: `
    <ng-content>
      <svg lucideArrowDown class="size-4" aria-hidden="true" />
      <span class="sr-only">Scroll to bottom</span>
    </ng-content>
  `,
})
export class LkConversationScrollButton {
  private readonly controller = inject(LkMessageScrollerController, { optional: true });

  readonly variant = input<ButtonVariant>('outline');
  readonly size = input<ButtonSize>('icon-sm');
  readonly class = input<string>('');

  protected readonly isActive = computed(() => this.controller?.scrollable().end ?? false);

  protected readonly hostClass = computed(() =>
    cn(
      buttonVariants({ variant: this.variant(), size: this.size() }),
      'absolute bottom-4 left-1/2 z-10 -translate-x-1/2 rounded-full bg-background/95 shadow-sm backdrop-blur-xs transition-all duration-200 data-[active=false]:pointer-events-none data-[active=false]:translate-y-2 data-[active=false]:opacity-0 data-[active=true]:translate-y-0 data-[active=true]:opacity-100',
      this.class(),
    ),
  );

  protected scrollToBottom(): void {
    this.controller?.scrollToEnd({ behavior: 'smooth' });
  }
}

/**
 * Action button to download the active conversation transcript as Markdown.
 */
@Component({
  selector: 'lk-conversation-download, button[lkConversationDownload]',
  imports: [LucideDownload],
  host: {
    'data-slot': 'conversation-download',
    type: 'button',
    'aria-label': 'Download conversation',
    '[class]': 'hostClass()',
    '(click)': 'download()',
  },
  template: `
    <ng-content>
      <svg lucideDownload class="size-4" aria-hidden="true" />
      <span class="sr-only">Download conversation</span>
    </ng-content>
  `,
})
export class LkConversationDownload {
  private readonly doc = inject(DOCUMENT);
  private readonly isBrowser = isPlatformBrowser(inject(PLATFORM_ID));

  readonly messages = input<readonly ConversationMessageExport[]>([]);
  readonly filename = input<string>('conversation.md');
  readonly variant = input<ButtonVariant>('outline');
  readonly size = input<ButtonSize>('icon-sm');
  readonly class = input<string>('');

  readonly downloaded = output<string>();

  protected readonly hostClass = computed(() =>
    cn(
      buttonVariants({ variant: this.variant(), size: this.size() }),
      'absolute top-3 right-3 z-10 rounded-full bg-background/95 backdrop-blur-xs',
      this.class(),
    ),
  );

  protected download(): void {
    const markdown = messagesToMarkdown(this.messages());
    this.downloaded.emit(markdown);
    if (!this.isBrowser) return;

    const blob = new Blob([markdown], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = this.doc.createElement('a');
    link.href = url;
    link.download = this.filename();
    link.click();
    URL.revokeObjectURL(url);
  }
}
