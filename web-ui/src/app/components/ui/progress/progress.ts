import { Component, computed, input } from '@angular/core';
import { cn } from '../../../lib/utils/cn';

/**
 * Native `<progress>`-backed progress bar with clamped percentage indicator.
 */
@Component({
  selector: 'lk-progress',
  template: `
    <progress
      class="sr-only"
      aria-hidden="true"
      tabindex="-1"
      [attr.value]="isIndeterminate() ? null : clampedValue()"
      [attr.max]="safeMax()"
    ></progress>
    <div
      data-slot="progress-indicator"
      class="h-full w-full flex-1 bg-primary transition-all"
      [style.transform]="indicatorTransform()"
    ></div>
  `,
  host: {
    role: 'progressbar',
    'data-slot': 'progress',
    'aria-valuemin': '0',
    '[attr.aria-valuemax]': 'safeMax()',
    '[attr.aria-valuenow]': 'isIndeterminate() ? null : clampedValue()',
    '[attr.data-state]': 'isIndeterminate() ? "indeterminate" : "determinate"',
    '[class]': 'hostClasses()',
  },
})
export class LkProgress {
  readonly value = input<number | null | undefined>(0);
  readonly max = input<number>(100);
  readonly class = input<string>('');

  protected readonly safeMax = computed(() => {
    const m = this.max();
    return Number.isFinite(m) && m > 0 ? m : 100;
  });

  protected readonly isIndeterminate = computed(() => {
    const v = this.value();
    return v === null || v === undefined || Number.isNaN(v);
  });

  protected readonly clampedValue = computed(() => {
    const v = this.value();
    if (v === null || v === undefined || Number.isNaN(v)) return 0;
    return Math.min(this.safeMax(), Math.max(0, v));
  });

  protected readonly percentage = computed(() => {
    if (this.isIndeterminate()) return 0;
    return (this.clampedValue() / this.safeMax()) * 100;
  });

  protected readonly indicatorTransform = computed(() => {
    const remaining = 100 - this.percentage();
    return remaining === 0 ? 'translateX(0%)' : `translateX(-${remaining}%)`;
  });

  protected readonly hostClasses = computed(() =>
    cn('relative block h-2 w-full overflow-hidden rounded-full bg-primary/20', this.class()),
  );
}
