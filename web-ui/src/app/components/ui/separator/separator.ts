import { Component, computed, input } from '@angular/core';
import { cn } from '../../../lib/utils/cn';

export type SeparatorOrientation = 'horizontal' | 'vertical';

/**
 * Visually or semantically separates content horizontally or vertically.
 * When `decorative` is true (default), exposes `role="none"`; otherwise `role="separator"` with `aria-orientation`.
 */
@Component({
  selector: 'lk-separator',
  host: {
    '[class]': 'hostClasses()',
    'data-slot': 'separator',
    '[attr.data-orientation]': 'orientation()',
    '[attr.role]': 'decorative() ? "none" : "separator"',
    '[attr.aria-orientation]': 'decorative() ? null : orientation()',
  },
  template: '',
})
export class LkSeparator {
  readonly orientation = input<SeparatorOrientation>('horizontal');
  readonly decorative = input<boolean>(true);
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(
      'block shrink-0 bg-border',
      this.orientation() === 'horizontal' ? 'h-px w-full' : 'h-full w-px',
      this.class(),
    ),
  );
}
