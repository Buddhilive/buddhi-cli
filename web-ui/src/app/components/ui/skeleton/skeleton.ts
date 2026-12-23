import { Component, computed, input } from '@angular/core';
import { cn } from '../../../lib/utils/cn';

/**
 * Placeholder loading block hidden from the accessibility tree (`aria-hidden="true"`).
 */
@Component({
  selector: 'lk-skeleton',
  host: {
    '[class]': 'hostClasses()',
    'data-slot': 'skeleton',
    'aria-hidden': 'true',
  },
  template: '',
})
export class LkSkeleton {
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn('block motion-safe:animate-pulse rounded-md bg-accent', this.class()),
  );
}
