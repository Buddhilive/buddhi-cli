import { Component, computed, input } from '@angular/core';
import { cn, cva, type VariantProps } from '../../../lib/utils/cn';

export const alertVariants = cva(
  'relative grid w-full grid-cols-[0_1fr] items-start gap-y-0.5 rounded-lg border px-4 py-3 text-sm has-[>svg,>lk-icon,>lucide-icon]:grid-cols-[calc(var(--spacing)*4)_1fr] has-[>svg,>lk-icon,>lucide-icon]:gap-x-3 [&>svg]:size-4 [&>svg]:translate-y-0.5 [&>svg]:text-current [&>lk-icon]:translate-y-0.5 [&>lk-icon]:text-current [&>lucide-icon]:inline-flex [&>lucide-icon]:size-4 [&>lucide-icon]:translate-y-0.5 [&>lucide-icon]:text-current [&>lucide-icon>svg]:size-4',
  {
    variants: {
      variant: {
        default: 'bg-card text-card-foreground',
        destructive:
          'bg-card text-destructive *:data-[slot=alert-description]:text-destructive/90 [&>svg]:text-current [&>lk-icon]:text-current [&>lucide-icon]:text-current',
      },
    },
    defaultVariants: {
      variant: 'default',
    },
  },
);

export type AlertVariant = NonNullable<VariantProps<typeof alertVariants>['variant']>;

/**
 * Displays a callout for user attention with `role="alert"`.
 */
@Component({
  selector: 'lk-alert, [lkAlert]',
  template: `<ng-content />`,
  host: {
    '[attr.role]': 'variant() === "destructive" ? "alert" : "status"',
    'data-slot': 'alert',
    '[attr.data-variant]': 'variant()',
    '[class]': 'hostClasses()',
  },
})
export class LkAlert {
  readonly variant = input<AlertVariant>('default');
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(alertVariants({ variant: this.variant() }), this.class()),
  );
}

/**
 * Heading slot for `LkAlert`.
 */
@Component({
  selector: 'lk-alert-title, [lkAlertTitle]',
  template: `<ng-content />`,
  host: {
    'data-slot': 'alert-title',
    '[class]': 'hostClasses()',
  },
})
export class LkAlertTitle {
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn('col-start-2 line-clamp-1 min-h-4 font-medium tracking-tight', this.class()),
  );
}

/**
 * Supporting description slot for `LkAlert`.
 */
@Component({
  selector: 'lk-alert-description, [lkAlertDescription]',
  template: `<ng-content />`,
  host: {
    'data-slot': 'alert-description',
    '[class]': 'hostClasses()',
  },
})
export class LkAlertDescription {
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(
      'col-start-2 grid justify-items-start gap-1 text-sm text-muted-foreground [&_p]:leading-relaxed',
      this.class(),
    ),
  );
}
