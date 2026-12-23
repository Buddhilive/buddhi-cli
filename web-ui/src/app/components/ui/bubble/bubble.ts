import { computed, Directive, input } from '@angular/core';
import { cn, cva, type VariantProps } from '../../../lib/utils/cn';

export const bubbleVariants = cva(
  'group/bubble relative flex w-fit max-w-[80%] min-w-0 flex-col gap-1 group-data-[align=end]/message:self-end data-[align=end]:self-end data-[variant=ghost]:max-w-full',
  {
    variants: {
      variant: {
        default:
          '*:data-[slot=bubble-content]:bg-primary *:data-[slot=bubble-content]:text-primary-foreground [&>[data-slot=bubble-content]:is(button,a):hover]:bg-primary/80',
        secondary:
          '*:data-[slot=bubble-content]:bg-secondary *:data-[slot=bubble-content]:text-secondary-foreground [&>[data-slot=bubble-content]:is(button,a):hover]:bg-[color-mix(in_oklch,var(--secondary),var(--foreground)_5%)]',
        muted:
          '*:data-[slot=bubble-content]:bg-muted [&>[data-slot=bubble-content]:is(button,a):hover]:bg-[color-mix(in_oklch,var(--muted),var(--foreground)_5%)]',
        tinted:
          '*:data-[slot=bubble-content]:bg-[oklch(from_var(--primary)_0.93_calc(c*0.4)_h)] *:data-[slot=bubble-content]:text-foreground dark:*:data-[slot=bubble-content]:bg-[oklch(from_var(--primary)_0.3_calc(c*0.4)_h)] [&>[data-slot=bubble-content]:is(button,a):hover]:bg-[oklch(from_var(--primary)_0.88_calc(c*0.5)_h)] dark:[&>[data-slot=bubble-content]:is(button,a):hover]:bg-[oklch(from_var(--primary)_0.35_calc(c*0.5)_h)]',
        outline:
          '*:data-[slot=bubble-content]:border-border *:data-[slot=bubble-content]:bg-background [&>[data-slot=bubble-content]:is(button,a):hover]:bg-muted [&>[data-slot=bubble-content]:is(button,a):hover]:text-foreground dark:[&>[data-slot=bubble-content]:is(button,a):hover]:bg-input/30',
        ghost:
          'border-none *:data-[slot=bubble-content]:rounded-none *:data-[slot=bubble-content]:bg-transparent *:data-[slot=bubble-content]:p-0 [&>[data-slot=bubble-content]:is(button,a):hover]:bg-muted [&>[data-slot=bubble-content]:is(button,a):hover]:text-foreground dark:[&>[data-slot=bubble-content]:is(button,a):hover]:bg-muted/50',
        destructive:
          '*:data-[slot=bubble-content]:bg-destructive/10 *:data-[slot=bubble-content]:text-destructive dark:*:data-[slot=bubble-content]:bg-destructive/20 [&>[data-slot=bubble-content]:is(button,a):hover]:bg-destructive/20 dark:[&>[data-slot=bubble-content]:is(button,a):hover]:bg-destructive/30',
      },
    },
    defaultVariants: {
      variant: 'default',
    },
  },
);

export const bubbleReactionsVariants = cva(
  'absolute z-10 flex w-fit shrink-0 items-center justify-center gap-1 rounded-full bg-muted px-1.5 py-0.5 text-sm ring-3 ring-card has-[button]:p-0',
  {
    variants: {
      side: {
        top: 'top-0 -translate-y-3/4',
        bottom: 'bottom-0 translate-y-3/4',
      },
      align: {
        start: 'left-3',
        end: 'right-3',
      },
    },
    defaultVariants: {
      side: 'bottom',
      align: 'end',
    },
  },
);

export type BubbleVariant = NonNullable<VariantProps<typeof bubbleVariants>['variant']>;
export type BubbleAlign = 'start' | 'end';
export type BubbleReactionsSide = NonNullable<
  VariantProps<typeof bubbleReactionsVariants>['side']
>;

/**
 * Vertical stack of consecutive chat bubbles within a message turn.
 */
@Directive({
  selector: 'lk-bubble-group, [lkBubbleGroup]',
  host: {
    'data-slot': 'bubble-group',
    '[class]': 'hostClass()',
  },
})
export class LkBubbleGroup {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('flex min-w-0 flex-col gap-2', this.class()),
  );
}

/**
 * Chat bubble container supporting semantic variants and `start`/`end` alignment.
 */
@Directive({
  selector: 'lk-bubble, [lkBubble]',
  host: {
    'data-slot': 'bubble',
    '[attr.data-variant]': 'variant()',
    '[attr.data-align]': 'align()',
    '[class]': 'hostClass()',
  },
})
export class LkBubble {
  readonly variant = input<BubbleVariant>('default');
  readonly align = input<BubbleAlign>('start');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(bubbleVariants({ variant: this.variant() }), this.class()),
  );
}

/**
 * Inner surface of a chat bubble. Supports `div`, `<button lkBubbleContent>`, or `<a lkBubbleContent>`.
 */
@Directive({
  selector: 'lk-bubble-content, [lkBubbleContent]',
  host: {
    'data-slot': 'bubble-content',
    '[class]': 'hostClass()',
  },
})
export class LkBubbleContent {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'w-fit max-w-full min-w-0 overflow-hidden rounded-xl border border-transparent px-3 py-2 text-sm leading-relaxed wrap-break-word group-data-[align=end]/bubble:self-end [button]:text-left [button,a]:transition-colors [button,a]:outline-none [button,a]:focus-visible:border-ring [button,a]:focus-visible:ring-3 [button,a]:focus-visible:ring-ring/50',
      this.class(),
    ),
  );
}

/**
 * Floating reaction pill anchored to a corner of `LkBubble`.
 */
@Directive({
  selector: 'lk-bubble-reactions, [lkBubbleReactions]',
  host: {
    'data-slot': 'bubble-reactions',
    '[attr.data-side]': 'side()',
    '[attr.data-align]': 'align()',
    '[class]': 'hostClass()',
  },
})
export class LkBubbleReactions {
  readonly side = input<BubbleReactionsSide>('bottom');
  readonly align = input<BubbleAlign>('end');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(bubbleReactionsVariants({ side: this.side(), align: this.align() }), this.class()),
  );
}
