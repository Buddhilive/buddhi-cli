import { booleanAttribute, computed, Directive, inject, input } from '@angular/core';
import { cn } from '../../../lib/utils/cn';
import { LK_FIELD_CONTEXT } from '../../../lib/utils/field-context';

/**
 * Native-first input directive for `<input lkInput>`.
 * Inherits Angular Signal Forms (`[formField]`) and Reactive Forms (`formControl`) directly.
 */
@Directive({
  selector: 'input[lkInput]',
  host: {
    'data-slot': 'input',
    '[class]': 'hostClasses()',
    '[attr.id]': 'resolvedId()',
    '[attr.aria-describedby]': 'resolvedDescribedBy()',
    '[attr.aria-invalid]': 'resolvedInvalid() ? "true" : null',
  },
})
export class LkInput {
  private readonly fieldCtx = inject(LK_FIELD_CONTEXT, { optional: true });

  readonly id = input<string | undefined>(undefined);
  readonly ariaDescribedBy = input<string | undefined>(undefined, { alias: 'aria-describedby' });
  readonly invalid = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly resolvedId = computed(() => this.id() ?? this.fieldCtx?.controlId() ?? null);
  protected readonly resolvedDescribedBy = computed(
    () => this.ariaDescribedBy() ?? this.fieldCtx?.describedBy() ?? null,
  );
  protected readonly resolvedInvalid = computed(
    () => this.invalid() || (this.fieldCtx?.invalid() ?? false),
  );

  protected readonly hostClasses = computed(() =>
    cn(
      'h-9 w-full min-w-0 rounded-md border border-input bg-transparent px-3 py-1 text-base shadow-xs transition-[color,box-shadow] outline-none selection:bg-primary selection:text-primary-foreground file:inline-flex file:h-7 file:border-0 file:bg-transparent file:text-sm file:font-medium file:text-foreground placeholder:text-muted-foreground disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50 md:text-sm dark:bg-input/30',
      'focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50',
      'aria-invalid:border-destructive aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40',
      this.class(),
    ),
  );
}
