import {
  booleanAttribute,
  Component,
  computed,
  DestroyRef,
  effect,
  inject,
  InjectionToken,
  input,
  model,
  type OnInit,
  signal,
} from '@angular/core';
import { LucideBrain, LucideChevronDown } from '@lucide/angular';
import { cn } from '../../../lib/utils/cn';
import {
  LK_COLLAPSIBLE,
  LkCollapsibleContent,
} from '../collapsible';
import { LkMessageResponse } from '../message/message';
import { LkShimmer } from '../shimmer';

export interface LkReasoningContext {
  readonly isStreaming: () => boolean;
  readonly open: () => boolean;
  readonly duration: () => number | undefined;
}

export const LK_REASONING_CONTEXT = new InjectionToken<LkReasoningContext>('LK_REASONING_CONTEXT');

/**
 * Streaming-aware collapsible reasoning block that automatically opens while thinking
 * and collapses with elapsed thinking duration once streaming finishes.
 */
@Component({
  selector: 'lk-reasoning',
  providers: [
    { provide: LK_COLLAPSIBLE, useExisting: LkReasoning },
    {
      provide: LK_REASONING_CONTEXT,
      useFactory: () => inject(LkReasoning).context,
    },
  ],
  host: {
    'data-slot': 'reasoning',
    '[attr.data-state]': 'open() ? "open" : "closed"',
    '[attr.data-streaming]': 'isStreaming() ? "true" : null',
    '[class]': 'hostClass()',
  },
  template: `<ng-content />`,
})
export class LkReasoning implements OnInit {
  private readonly destroyRef = inject(DestroyRef);

  readonly isStreaming = input(false, { transform: booleanAttribute });
  readonly open = model<boolean>(true);
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly defaultOpen = input(true, { transform: booleanAttribute });
  readonly duration = input<number | undefined>(undefined);
  readonly autoCloseDelay = input<number>(1000);
  readonly class = input<string>('');

  private readonly measuredDuration = signal<number | undefined>(undefined);
  private startedAt: number | null = null;
  private hasAutoClosed = false;
  private autoCloseTimer: ReturnType<typeof setTimeout> | null = null;

  protected readonly hostClass = computed(() => cn('not-prose mb-4 block w-full', this.class()));

  readonly resolvedDuration = computed(() => this.duration() ?? this.measuredDuration());

  readonly context: LkReasoningContext = {
    isStreaming: () => this.isStreaming(),
    open: () => this.open(),
    duration: () => this.resolvedDuration(),
  };

  constructor() {
    effect(() => {
      const streaming = this.isStreaming();
      if (streaming) {
        this.clearTimer();
        this.open.set(true);
        if (this.startedAt === null) {
          this.startedAt = Date.now();
        }
      } else if (this.startedAt !== null) {
        const seconds = Math.max(1, Math.ceil((Date.now() - this.startedAt) / 1000));
        this.measuredDuration.set(seconds);
        this.startedAt = null;
        if (this.defaultOpen() && !this.hasAutoClosed && this.autoCloseDelay() >= 0) {
          this.hasAutoClosed = true;
          this.autoCloseTimer = setTimeout(() => {
            this.autoCloseTimer = null;
            this.open.set(false);
          }, this.autoCloseDelay());
        }
      }
    });

    this.destroyRef.onDestroy(() => this.clearTimer());
  }

  ngOnInit(): void {
    if (!this.defaultOpen() && !this.isStreaming()) {
      this.open.set(false);
    }
  }

  toggle(): void {
    if (this.disabled()) return;
    this.open.update((prev) => !prev);
  }

  private clearTimer(): void {
    if (this.autoCloseTimer !== null) {
      clearTimeout(this.autoCloseTimer);
      this.autoCloseTimer = null;
    }
  }
}

/**
 * Clickable reasoning summary header displaying active thinking shimmer or final duration.
 */
@Component({
  selector: 'lk-reasoning-trigger',
  imports: [LucideBrain, LucideChevronDown, LkShimmer],
  template: `
    <button
      type="button"
      data-slot="reasoning-trigger"
      [class]="triggerClass()"
      [attr.aria-expanded]="collapsible.open()"
      [attr.data-state]="collapsible.open() ? 'open' : 'closed'"
      (click)="collapsible.toggle()"
    >
      <svg lucideBrain class="size-4 shrink-0" aria-hidden="true" />
      <span class="min-w-0 flex-1 text-left">
        <ng-content>
          @if (ctx.isStreaming()) {
            <lk-shimmer>Thinking...</lk-shimmer>
          } @else if (ctx.duration(); as secs) {
            <span>Thought for {{ secs }} {{ secs === 1 ? 'second' : 'seconds' }}</span>
          } @else {
            <span>Thought for a few seconds</span>
          }
        </ng-content>
      </span>
      <svg lucideChevronDown
       
        class="size-4 shrink-0 transition-transform duration-200"
        [class.rotate-180]="ctx.open()"
        aria-hidden="true"
      />
    </button>
  `,
})
export class LkReasoningTrigger {
  protected readonly ctx = inject(LK_REASONING_CONTEXT);
  protected readonly collapsible = inject(LK_COLLAPSIBLE);

  readonly class = input<string>('');
  protected readonly triggerClass = computed(() =>
    cn(
      'flex w-full items-center gap-2 rounded-md py-1 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground',
      this.class(),
    ),
  );
}

/**
 * Collapsible markdown-formatted reasoning content area.
 */
@Component({
  selector: 'lk-reasoning-content',
  imports: [LkCollapsibleContent, LkMessageResponse],
  template: `
    <lk-collapsible-content [class]="contentClass()">
      <div class="mt-2 border-l border-border pl-4 text-xs text-muted-foreground">
        @if (content()) {
          <lk-message-response [content]="content()" [streaming]="ctx.isStreaming()" />
        }
        <ng-content />
      </div>
    </lk-collapsible-content>
  `,
})
export class LkReasoningContent {
  protected readonly ctx = inject(LK_REASONING_CONTEXT);
  readonly content = input<string>('');
  readonly class = input<string>('');

  protected readonly contentClass = computed(() => cn('block text-sm', this.class()));
}
