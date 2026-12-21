import { Component, computed, input } from '@angular/core';
import { cn } from '../../../lib/utils/cn';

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
    cn('block motion-safe:animate-pulse rounded-md bg-muted', this.class()),
  );
}
