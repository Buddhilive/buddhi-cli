import { computed, Directive, input } from '@angular/core';
import { cn } from '../../../lib/utils/cn';

export type CardSize = 'default' | 'sm';

@Directive({
  selector: 'lk-card, [lkCard]',
  host: {
    'data-slot': 'card',
    '[attr.data-size]': 'size()',
    '[class]': 'hostClass()',
  },
})
export class LkCard {
  readonly size = input<CardSize>('default');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'flex flex-col gap-6 rounded-xl border border-border bg-card py-6 text-card-foreground shadow-sm data-[size=sm]:gap-4 data-[size=sm]:py-4',
      this.class(),
    ),
  );
}

@Directive({
  selector: 'lk-card-header, [lkCardHeader]',
  host: {
    'data-slot': 'card-header',
    '[class]': 'hostClass()',
  },
})
export class LkCardHeader {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('grid auto-rows-min items-start gap-1.5 px-6 [.border-b]:pb-4', this.class()),
  );
}

@Directive({
  selector: 'lk-card-title, [lkCardTitle]',
  host: {
    'data-slot': 'card-title',
    '[class]': 'hostClass()',
  },
})
export class LkCardTitle {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() => cn('leading-none font-semibold', this.class()));
}

@Directive({
  selector: 'lk-card-description, [lkCardDescription]',
  host: {
    'data-slot': 'card-description',
    '[class]': 'hostClass()',
  },
})
export class LkCardDescription {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('text-sm text-muted-foreground', this.class()),
  );
}

@Directive({
  selector: 'lk-card-content, [lkCardContent]',
  host: {
    'data-slot': 'card-content',
    '[class]': 'hostClass()',
  },
})
export class LkCardContent {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() => cn('px-6', this.class()));
}

@Directive({
  selector: 'lk-card-footer, [lkCardFooter]',
  host: {
    'data-slot': 'card-footer',
    '[class]': 'hostClass()',
  },
})
export class LkCardFooter {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('flex items-center px-6 [.border-t]:pt-4', this.class()),
  );
}
