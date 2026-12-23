import { Component, computed, input } from '@angular/core';
import { cn } from '../../../lib/utils/cn';

/**
 * Animated shimmer text surface for streaming or pending AI status labels.
 * Respects `prefers-reduced-motion` via the `.shimmer` CSS rule.
 */
@Component({
  selector: 'lk-shimmer, [lkShimmer]',
  host: {
    'data-slot': 'shimmer',
    '[class]': 'hostClass()',
    '[style.animation-duration]': 'durationStyle()',
    '[style.--shimmer-duration]': 'durationStyle()',
  },
  template: `<ng-content />`,
})
export class LkShimmer {
  readonly duration = input<number>(2);
  readonly class = input<string>('');

  protected readonly durationStyle = computed(() => `${Math.max(0.4, this.duration())}s`);
  protected readonly hostClass = computed(() =>
    cn('shimmer inline-block font-medium', this.class()),
  );
}
