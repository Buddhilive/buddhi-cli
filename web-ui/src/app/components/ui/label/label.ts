import { computed, Directive, input } from '@angular/core';
import { cn } from '../../../lib/utils/cn';

/**
 * Accessible label directive for native `<label lkLabel>` elements.
 */
@Directive({
  selector: 'label[lkLabel]',
  host: {
    '[class]': 'hostClasses()',
    'data-slot': 'label',
  },
})
export class LkLabel {
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(
      'flex items-center gap-2 text-sm leading-none font-medium select-none group-data-[disabled=true]:pointer-events-none group-data-[disabled=true]:opacity-50 peer-disabled:cursor-not-allowed peer-disabled:opacity-50',
      this.class(),
    ),
  );
}
