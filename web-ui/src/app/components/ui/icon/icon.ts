import { Component, computed, input } from '@angular/core';
import { LucideDynamicIcon, type LucideIconInput } from '@lucide/angular';
import { cn, cva, type VariantProps } from '../../../lib/utils/cn';

export const iconVariants = cva('inline-flex shrink-0 items-center justify-center', {
  variants: {
    size: {
      xs: 'size-3.5',
      sm: 'size-4',
      md: 'size-5',
      lg: 'size-6',
      xl: 'size-8',
    },
  },
  defaultVariants: {
    size: 'sm',
  },
});

export type IconSize = NonNullable<VariantProps<typeof iconVariants>['size']>;

const ICON_PIXEL_SIZE: Record<IconSize, number> = {
  xs: 14,
  sm: 16,
  md: 20,
  lg: 24,
  xl: 32,
};

/**
 * Accessible wrapper around `@lucide/angular` icons.
 * Defaults to decorative (`aria-hidden="true"`) unless a non-empty `label` is provided.
 */
@Component({
  selector: 'lk-icon',
  imports: [LucideDynamicIcon],
  host: {
    '[class]': 'hostClasses()',
    '[attr.role]': 'hasLabel() ? "img" : null',
    '[attr.aria-label]': 'hasLabel() ? trimmedLabel() : null',
    '[attr.aria-hidden]': 'hasLabel() ? null : "true"',
  },
  template: `
    <svg
      [lucideIcon]="icon()"
      [size]="pixelSize()"
      [strokeWidth]="strokeWidth()"
      [nonScalingStroke]="absoluteStrokeWidth()"
      aria-hidden="true"
      focusable="false"
    />
  `,
})
export class LkIcon {
  readonly icon = input.required<LucideIconInput>();
  readonly size = input<IconSize>('sm');
  readonly strokeWidth = input<number>(2);
  readonly absoluteStrokeWidth = input<boolean>(false);
  readonly label = input<string | null>(null);
  readonly class = input<string>('');

  protected readonly trimmedLabel = computed(() => this.label()?.trim() ?? '');
  protected readonly hasLabel = computed(() => this.trimmedLabel().length > 0);
  protected readonly pixelSize = computed(() => ICON_PIXEL_SIZE[this.size()]);
  protected readonly hostClasses = computed(() =>
    cn(iconVariants({ size: this.size() }), this.class()),
  );
}
