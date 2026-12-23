import { Component, computed, input } from '@angular/core';
import { LucideLoaderCircle } from '@lucide/angular';
import { cn } from '../../../lib/utils/cn';

/**
 * Accessible loading spinner with `role="status"` and reduced-motion support.
 */
@Component({
  selector: 'lk-spinner',
  imports: [LucideLoaderCircle],
  host: {
    '[class]': 'hostClasses()',
    role: 'status',
    '[attr.aria-label]': 'ariaLabel()',
  },
  template: `
    <svg lucideLoaderCircle
     
      class="size-full"
      aria-hidden="true"
      focusable="false"
    />
  `,
})
export class LkSpinner {

  readonly ariaLabel = input<string>('Loading');
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn('inline-flex size-4 shrink-0 motion-safe:animate-spin', this.class()),
  );
}
