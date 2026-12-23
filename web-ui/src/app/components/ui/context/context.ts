import {
  Component,
  computed,
  Directive,
  inject,
  InjectionToken,
  input,
  model,
  type OnDestroy,
  signal,
} from '@angular/core';
import { cn } from '../../../lib/utils/cn';
import { buttonVariants } from '../button';
import {
  LK_HOVER_CARD_CONTEXT,
  LkHoverCardContent,
  type LkHoverCardContext,
  LkHoverCardTrigger,
} from '../hover-card';
import { LkProgress } from '../progress';

export interface LanguageModelUsage {
  readonly inputTokens?: number;
  readonly outputTokens?: number;
  readonly reasoningTokens?: number;
  readonly cachedInputTokens?: number;
  readonly totalTokens?: number;
}

export interface LkContextTokenState {
  readonly usedTokens: () => number;
  readonly maxTokens: () => number;
  readonly usage: () => LanguageModelUsage | undefined;
  readonly modelId: () => string | undefined;
  readonly costUsd: () => number | undefined;
  readonly percentage: () => number;
}

export const LK_CONTEXT_TOKEN = new InjectionToken<LkContextTokenState>('LK_CONTEXT_TOKEN');

export function formatCompactTokens(tokens: number): string {
  return new Intl.NumberFormat('en-US', {
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(tokens);
}

/**
 * Context window and token usage gauge (`LkContext`) with hover breakdown popover.
 */
@Component({
  selector: 'lk-context',
  providers: [
    {
      provide: LK_CONTEXT_TOKEN,
      useFactory: () => inject(LkContext).state,
    },
    {
      provide: LK_HOVER_CARD_CONTEXT,
      useFactory: () => inject(LkContext).hoverContext,
    },
  ],
  host: {
    'data-slot': 'context',
    class: 'inline-block',
  },
  template: `<ng-content />`,
})
export class LkContext implements OnDestroy {
  readonly usedTokens = input<number>(0);
  readonly maxTokens = input<number>(128000);
  readonly usage = input<LanguageModelUsage | undefined>(undefined);
  readonly modelId = input<string | undefined>(undefined);
  readonly costUsd = input<number | undefined>(undefined);
  readonly open = model<boolean>(false);
  readonly openDelay = input<number>(0);
  readonly closeDelay = input<number>(250);

  private readonly triggerEl = signal<HTMLElement | null>(null);
  private openTimer: ReturnType<typeof setTimeout> | null = null;
  private closeTimer: ReturnType<typeof setTimeout> | null = null;

  readonly percentage = computed(() => {
    const max = Math.max(1, this.maxTokens());
    return Math.min(1, Math.max(0, this.usedTokens() / max));
  });

  readonly state: LkContextTokenState = {
    usedTokens: () => this.usedTokens(),
    maxTokens: () => this.maxTokens(),
    usage: () => this.usage(),
    modelId: () => this.modelId(),
    costUsd: () => this.costUsd(),
    percentage: () => this.percentage(),
  };

  readonly hoverContext: LkHoverCardContext = {
    open: this.open.asReadonly(),
    triggerEl: this.triggerEl.asReadonly(),
    registerTrigger: (el: HTMLElement | null) => this.triggerEl.set(el),
    scheduleOpen: () => {
      this.clearCloseTimer();
      this.clearOpenTimer();
      const delay = this.openDelay();
      if (delay <= 0) {
        this.open.set(true);
        return;
      }
      this.openTimer = setTimeout(() => {
        this.openTimer = null;
        this.open.set(true);
      }, delay);
    },
    scheduleClose: () => {
      this.clearOpenTimer();
      this.clearCloseTimer();
      const delay = this.closeDelay();
      if (delay <= 0) {
        this.open.set(false);
        return;
      }
      this.closeTimer = setTimeout(() => {
        this.closeTimer = null;
        this.open.set(false);
      }, delay);
    },
    cancelClose: () => this.clearCloseTimer(),
    closeImmediate: () => {
      this.clearOpenTimer();
      this.clearCloseTimer();
      this.open.set(false);
    },
  };

  ngOnDestroy(): void {
    this.clearOpenTimer();
    this.clearCloseTimer();
  }

  private clearOpenTimer(): void {
    if (this.openTimer !== null) {
      clearTimeout(this.openTimer);
      this.openTimer = null;
    }
  }

  private clearCloseTimer(): void {
    if (this.closeTimer !== null) {
      clearTimeout(this.closeTimer);
      this.closeTimer = null;
    }
  }
}

@Component({
  selector: 'button[lkContextTrigger], lk-context-trigger',
  hostDirectives: [LkHoverCardTrigger],
  host: {
    'data-slot': 'context-trigger',
    type: 'button',
    '[attr.aria-label]': '"Context usage: " + formattedPercent()',
    '[class]': 'hostClass()',
  },
  template: `
    <ng-content>
      <span class="font-mono text-xs font-medium text-muted-foreground tabular-nums">
        {{ formattedPercent() }}
      </span>
      <svg
        viewBox="0 0 24 24"
        width="18"
        height="18"
        aria-hidden="true"
        class="-rotate-90"
      >
        <circle
          cx="12"
          cy="12"
          r="9"
          fill="none"
          stroke="currentColor"
          stroke-width="2.5"
          class="text-muted-foreground/25"
        />
        <circle
          cx="12"
          cy="12"
          r="9"
          fill="none"
          stroke="currentColor"
          stroke-width="2.5"
          stroke-linecap="round"
          class="text-primary transition-all duration-300"
          [attr.stroke-dasharray]="circumference"
          [attr.stroke-dashoffset]="dashOffset()"
        />
      </svg>
    </ng-content>
  `,
})
export class LkContextTrigger {
  protected readonly ctx = inject(LK_CONTEXT_TOKEN);
  readonly class = input<string>('');

  protected readonly circumference = 2 * Math.PI * 9;
  protected readonly dashOffset = computed(
    () => this.circumference * (1 - this.ctx.percentage()),
  );
  protected readonly formattedPercent = computed(() =>
    new Intl.NumberFormat('en-US', {
      style: 'percent',
      maximumFractionDigits: 1,
    }).format(this.ctx.percentage()),
  );

  protected readonly hostClass = computed(() =>
    cn(buttonVariants({ variant: 'ghost', size: 'sm' }), 'h-7 gap-1.5 px-2', this.class()),
  );
}

@Component({
  selector: 'lk-context-content',
  imports: [LkHoverCardContent],
  template: `
    <lk-hover-card-content [class]="contentClass()" align="end">
      <ng-content />
    </lk-hover-card-content>
  `,
})
export class LkContextContent {
  readonly class = input<string>('');
  protected readonly contentClass = computed(() =>
    cn('w-64 divide-y overflow-hidden p-0', this.class()),
  );
}

@Component({
  selector: 'lk-context-content-header',
  imports: [LkProgress],
  host: {
    'data-slot': 'context-content-header',
    '[class]': 'hostClass()',
  },
  template: `
    <ng-content>
      <div class="flex items-center justify-between gap-3 text-xs">
        <span class="font-medium tabular-nums">{{ percentText() }}</span>
        <span class="font-mono text-muted-foreground tabular-nums">
          {{ usedText() }} / {{ maxText() }}
        </span>
      </div>
      <lk-progress [value]="ctx.percentage() * 100" [max]="100" class="h-1.5" />
    </ng-content>
  `,
})
export class LkContextContentHeader {
  protected readonly ctx = inject(LK_CONTEXT_TOKEN);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('block w-full space-y-2 p-3', this.class()),
  );

  protected readonly percentText = computed(() =>
    new Intl.NumberFormat('en-US', {
      style: 'percent',
      maximumFractionDigits: 1,
    }).format(this.ctx.percentage()),
  );
  protected readonly usedText = computed(() => formatCompactTokens(this.ctx.usedTokens()));
  protected readonly maxText = computed(() => formatCompactTokens(this.ctx.maxTokens()));
}

@Directive({
  selector: 'lk-context-content-body, [lkContextContentBody]',
  host: {
    'data-slot': 'context-content-body',
    '[class]': 'hostClass()',
  },
})
export class LkContextContentBody {
  readonly class = input<string>('');
  protected readonly hostClass = computed(() => cn('block space-y-1.5 p-3', this.class()));
}

@Component({
  selector: 'lk-context-content-footer',
  host: {
    'data-slot': 'context-content-footer',
    '[class]': 'hostClass()',
  },
  template: `
    <ng-content>
      <span class="text-muted-foreground">Total cost</span>
      <span class="font-mono font-medium tabular-nums">{{ formattedCost() }}</span>
    </ng-content>
  `,
})
export class LkContextContentFooter {
  protected readonly ctx = inject(LK_CONTEXT_TOKEN);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'flex w-full items-center justify-between gap-3 bg-secondary/50 px-3 py-2 text-xs',
      this.class(),
    ),
  );

  protected readonly formattedCost = computed(() => {
    const cost = this.ctx.costUsd();
    if (cost === undefined) return '—';
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 4,
      maximumFractionDigits: 4,
    }).format(cost);
  });
}

@Component({
  selector: 'lk-context-input-usage',
  host: {
    'data-slot': 'context-input-usage',
    '[class]': 'hostClass()',
  },
  template: `
    @if (tokens() > 0) {
      <span class="text-muted-foreground">Input</span>
      <span class="font-mono tabular-nums">{{ formatted() }}</span>
    }
  `,
})
export class LkContextInputUsage {
  protected readonly ctx = inject(LK_CONTEXT_TOKEN);
  readonly class = input<string>('');
  protected readonly tokens = computed(() => this.ctx.usage()?.inputTokens ?? 0);
  protected readonly formatted = computed(() => formatCompactTokens(this.tokens()));
  protected readonly hostClass = computed(() =>
    cn('flex items-center justify-between text-xs', this.tokens() === 0 && 'hidden', this.class()),
  );
}

@Component({
  selector: 'lk-context-output-usage',
  host: {
    'data-slot': 'context-output-usage',
    '[class]': 'hostClass()',
  },
  template: `
    @if (tokens() > 0) {
      <span class="text-muted-foreground">Output</span>
      <span class="font-mono tabular-nums">{{ formatted() }}</span>
    }
  `,
})
export class LkContextOutputUsage {
  protected readonly ctx = inject(LK_CONTEXT_TOKEN);
  readonly class = input<string>('');
  protected readonly tokens = computed(() => this.ctx.usage()?.outputTokens ?? 0);
  protected readonly formatted = computed(() => formatCompactTokens(this.tokens()));
  protected readonly hostClass = computed(() =>
    cn('flex items-center justify-between text-xs', this.tokens() === 0 && 'hidden', this.class()),
  );
}

@Component({
  selector: 'lk-context-reasoning-usage',
  host: {
    'data-slot': 'context-reasoning-usage',
    '[class]': 'hostClass()',
  },
  template: `
    @if (tokens() > 0) {
      <span class="text-muted-foreground">Reasoning</span>
      <span class="font-mono tabular-nums">{{ formatted() }}</span>
    }
  `,
})
export class LkContextReasoningUsage {
  protected readonly ctx = inject(LK_CONTEXT_TOKEN);
  readonly class = input<string>('');
  protected readonly tokens = computed(() => this.ctx.usage()?.reasoningTokens ?? 0);
  protected readonly formatted = computed(() => formatCompactTokens(this.tokens()));
  protected readonly hostClass = computed(() =>
    cn('flex items-center justify-between text-xs', this.tokens() === 0 && 'hidden', this.class()),
  );
}

@Component({
  selector: 'lk-context-cache-usage',
  host: {
    'data-slot': 'context-cache-usage',
    '[class]': 'hostClass()',
  },
  template: `
    @if (tokens() > 0) {
      <span class="text-muted-foreground">Cached</span>
      <span class="font-mono tabular-nums">{{ formatted() }}</span>
    }
  `,
})
export class LkContextCacheUsage {
  protected readonly ctx = inject(LK_CONTEXT_TOKEN);
  readonly class = input<string>('');
  protected readonly tokens = computed(() => this.ctx.usage()?.cachedInputTokens ?? 0);
  protected readonly formatted = computed(() => formatCompactTokens(this.tokens()));
  protected readonly hostClass = computed(() =>
    cn('flex items-center justify-between text-xs', this.tokens() === 0 && 'hidden', this.class()),
  );
}
