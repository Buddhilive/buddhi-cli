import { booleanAttribute, Component, computed, Directive, inject, input, model } from '@angular/core';
import {
  LucideBrain,
  LucideChevronDown,
  LucideCircle,
  LucideCircleCheckBig,
  LucideLoaderCircle,
} from '@lucide/angular';
import { cn } from '../../../lib/utils/cn';
import { LK_COLLAPSIBLE, LkCollapsibleContent } from '../collapsible';

export type ChainOfThoughtStepStatus = 'complete' | 'active' | 'pending';

/**
 * Collapsible multi-step agent chain-of-thought reasoning container.
 */
@Component({
  selector: 'lk-chain-of-thought',
  providers: [{ provide: LK_COLLAPSIBLE, useExisting: LkChainOfThought }],
  host: {
    'data-slot': 'chain-of-thought',
    '[attr.data-state]': 'open() ? "open" : "closed"',
    '[class]': 'hostClass()',
  },
  template: `<ng-content />`,
})
export class LkChainOfThought {
  readonly open = model<boolean>(false);
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('not-prose mb-4 block max-w-prose space-y-2', this.class()),
  );

  toggle(): void {
    if (this.disabled()) return;
    this.open.update((prev) => !prev);
  }
}

/**
 * Trigger header for `LkChainOfThought`.
 */
@Component({
  selector: 'lk-chain-of-thought-header',
  imports: [LucideBrain, LucideChevronDown],
  template: `
    <button
      type="button"
      data-slot="chain-of-thought-trigger"
      [class]="triggerClass()"
      [attr.aria-expanded]="collapsible.open()"
      [attr.data-state]="collapsible.open() ? 'open' : 'closed'"
      (click)="collapsible.toggle()"
    >
      <svg lucideBrain class="size-4 shrink-0" aria-hidden="true" />
      <span class="flex-1 text-left font-medium">
        <ng-content>Chain of Thought</ng-content>
      </span>
      <svg lucideChevronDown
       
        class="size-4 shrink-0 transition-transform duration-200"
        [class.rotate-180]="collapsible.open()"
        aria-hidden="true"
      />
    </button>
  `,
})
export class LkChainOfThoughtHeader {
  protected readonly collapsible = inject(LK_COLLAPSIBLE);

  readonly class = input<string>('');
  protected readonly triggerClass = computed(() =>
    cn(
      'flex w-full items-center gap-2 rounded-md py-1 text-sm text-muted-foreground transition-colors hover:text-foreground',
      this.class(),
    ),
  );
}

/**
 * Collapsible content container holding `LkChainOfThoughtStep` rows.
 */
@Component({
  selector: 'lk-chain-of-thought-content',
  imports: [LkCollapsibleContent],
  template: `
    <lk-collapsible-content [class]="contentClass()">
      <div class="mt-2 space-y-3">
        <ng-content />
      </div>
    </lk-collapsible-content>
  `,
})
export class LkChainOfThoughtContent {
  readonly class = input<string>('');
  protected readonly contentClass = computed(() => cn('block', this.class()));
}

/**
 * Individual step inside `LkChainOfThoughtContent` with status icon and vertical connector line.
 */
@Component({
  selector: 'lk-chain-of-thought-step',
  imports: [LucideCircle, LucideCircleCheckBig, LucideLoaderCircle],
  host: {
    'data-slot': 'chain-of-thought-step',
    '[attr.data-status]': 'status()',
    '[class]': 'hostClass()',
  },
  template: `
    <div class="relative mt-0.5 flex flex-col items-center">
      <span class="flex size-5 shrink-0 items-center justify-center rounded-full bg-background">
        @switch (status()) {
          @case ('active') {
            <svg lucideLoaderCircle class="size-3.5 animate-spin text-foreground" aria-hidden="true" />
          }
          @case ('pending') {
            <svg lucideCircle class="size-3 text-muted-foreground/50" aria-hidden="true" />
          }
          @default {
            <svg lucideCircleCheckBig class="size-3.5 text-muted-foreground" aria-hidden="true" />
          }
        }
      </span>
      <div class="mt-1 h-full w-px bg-border" aria-hidden="true"></div>
    </div>
    <div class="min-w-0 flex-1 space-y-1.5 pb-2">
      <div class="text-sm font-medium text-foreground">{{ label() }}</div>
      @if (description()) {
        <div class="text-xs text-muted-foreground">{{ description() }}</div>
      }
      <ng-content />
    </div>
  `,
})
export class LkChainOfThoughtStep {

  readonly label = input.required<string>();
  readonly description = input<string | undefined>(undefined);
  readonly status = input<ChainOfThoughtStepStatus>('complete');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'flex gap-2.5 text-sm data-[status=pending]:text-muted-foreground/60',
      this.class(),
    ),
  );
}

/**
 * Flex-wrap container for search result chips inside a reasoning step.
 */
@Directive({
  selector: 'lk-chain-of-thought-search-results, [lkChainOfThoughtSearchResults]',
  host: {
    'data-slot': 'chain-of-thought-search-results',
    '[class]': 'hostClass()',
  },
})
export class LkChainOfThoughtSearchResults {
  readonly class = input<string>('');
  protected readonly hostClass = computed(() =>
    cn('flex flex-wrap items-center gap-1.5', this.class()),
  );
}

/**
 * Compact source pill inside `LkChainOfThoughtSearchResults`.
 */
@Directive({
  selector: 'lk-chain-of-thought-search-result, [lkChainOfThoughtSearchResult]',
  host: {
    'data-slot': 'chain-of-thought-search-result',
    '[class]': 'hostClass()',
  },
})
export class LkChainOfThoughtSearchResult {
  readonly class = input<string>('');
  protected readonly hostClass = computed(() =>
    cn(
      'inline-flex items-center gap-1 rounded-md border border-border bg-secondary px-2 py-0.5 text-xs font-normal text-secondary-foreground',
      this.class(),
    ),
  );
}

/**
 * Framed visual asset container inside a `LkChainOfThoughtStep`.
 */
@Component({
  selector: 'lk-chain-of-thought-image',
  host: {
    'data-slot': 'chain-of-thought-image',
    '[class]': 'hostClass()',
  },
  template: `
    <div class="relative flex max-h-88 items-center justify-center overflow-hidden rounded-lg border border-border bg-muted/40 p-2">
      <ng-content />
    </div>
    @if (caption()) {
      <p class="text-xs text-muted-foreground">{{ caption() }}</p>
    }
  `,
})
export class LkChainOfThoughtImage {
  readonly caption = input<string | undefined>(undefined);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() => cn('mt-2 flex flex-col gap-1.5', this.class()));
}
