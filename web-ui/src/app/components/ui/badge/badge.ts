import { Component, computed, input } from '@angular/core';
import { cn, cva, type VariantProps } from '../../../lib/utils/cn';

export const badgeVariants = cva(
  'inline-flex w-fit shrink-0 items-center justify-center gap-1 overflow-hidden rounded-full border border-transparent px-2 py-0.5 text-xs font-medium whitespace-nowrap transition-[color,box-shadow] [&>svg]:pointer-events-none [&>svg]:size-3',
  {
    variants: {
      variant: {
        default: 'bg-primary text-primary-foreground',
        secondary: 'bg-secondary text-secondary-foreground',
        destructive: 'bg-destructive text-destructive-foreground',
        outline: 'border-border text-foreground',
        accent: 'bg-accent text-accent-foreground',
        ghost: 'text-muted-foreground',
      },
    },
    defaultVariants: {
      variant: 'default',
    },
  },
);

export type BadgeVariant = NonNullable<VariantProps<typeof badgeVariants>['variant']>;

@Component({
  selector: 'lk-badge, [lkBadge]',
  host: {
    '[class]': 'hostClasses()',
    'data-slot': 'badge',
    '[attr.data-variant]': 'variant()',
  },
  template: '<ng-content />',
})
export class LkBadge {
  readonly variant = input<BadgeVariant>('default');
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(badgeVariants({ variant: this.variant() }), this.class()),
  );
}
