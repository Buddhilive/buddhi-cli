import { booleanAttribute, Component, computed, Directive, ElementRef, inject, input } from '@angular/core';
import { cn, cva, type VariantProps } from '../../../lib/utils/cn';
import { LK_FIELD_CONTEXT } from '../../../lib/utils/field-context';
import { buttonVariants, type ButtonVariant } from '../button/button';

export const inputGroupAddonVariants = cva(
  "flex h-auto cursor-text items-center justify-center gap-2 py-1.5 text-sm font-medium text-muted-foreground select-none group-data-[disabled=true]/input-group:opacity-50 [&>kbd]:rounded-[calc(var(--radius)-5px)] [&>svg:not([class*='size-'])]:size-4",
  {
    variants: {
      align: {
        'inline-start': 'order-first pl-3 has-[>button]:ml-[-0.45rem] has-[>kbd]:ml-[-0.35rem]',
        'inline-end': 'order-last pr-3 has-[>button]:mr-[-0.45rem] has-[>kbd]:mr-[-0.35rem]',
        'block-start':
          'order-first w-full justify-start px-3 pt-3 group-has-[>input]/input-group:pt-2.5 [.border-b]:pb-3',
        'block-end':
          'order-last w-full justify-start px-3 pb-3 group-has-[>input]/input-group:pb-2.5 [.border-t]:pt-3',
      },
    },
    defaultVariants: {
      align: 'inline-start',
    },
  },
);

export type InputGroupAddonAlign = NonNullable<
  VariantProps<typeof inputGroupAddonVariants>['align']
>;

export const inputGroupButtonVariants = cva('flex items-center gap-2 text-sm shadow-none', {
  variants: {
    size: {
      xs: "h-6 gap-1 rounded-[calc(var(--radius)-5px)] px-2 has-[>svg]:px-2 [&>svg:not([class*='size-'])]:size-3.5",
      sm: 'h-8 gap-1.5 rounded-md px-2.5 has-[>svg]:px-2.5',
      'icon-xs': 'size-6 rounded-[calc(var(--radius)-5px)] p-0 has-[>svg]:p-0',
      'icon-sm': 'size-8 p-0 has-[>svg]:p-0',
    },
  },
  defaultVariants: {
    size: 'xs',
  },
});

export type InputGroupButtonSize = NonNullable<
  VariantProps<typeof inputGroupButtonVariants>['size']
>;

@Component({
  selector: 'lk-input-group',
  host: {
    role: 'group',
    'data-slot': 'input-group',
    '[attr.data-disabled]': 'disabled() ? "true" : null',
    '[class]': 'hostClasses()',
  },
  template: `<ng-content />`,
})
export class LkInputGroup {
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(
      'group/input-group relative flex w-full items-center rounded-md border border-input shadow-xs transition-[color,box-shadow] outline-none dark:bg-input/30',
      'h-9 min-w-0 has-[>textarea]:h-auto',
      'has-[>[data-align=inline-start]]:[&>input]:pl-2',
      'has-[>[data-align=inline-end]]:[&>input]:pr-2',
      'has-[>[data-align=block-start]]:h-auto has-[>[data-align=block-start]]:flex-col has-[>[data-align=block-start]]:[&>input]:pb-3',
      'has-[>[data-align=block-end]]:h-auto has-[>[data-align=block-end]]:flex-col has-[>[data-align=block-end]]:[&>input]:pt-3',
      'has-[[data-slot=input-group-control]:focus-visible]:border-ring has-[[data-slot=input-group-control]:focus-visible]:ring-[3px] has-[[data-slot=input-group-control]:focus-visible]:ring-ring/50',
      'has-[[data-slot][aria-invalid=true]]:border-destructive has-[[data-slot][aria-invalid=true]]:ring-destructive/20 dark:has-[[data-slot][aria-invalid=true]]:ring-destructive/40',
      this.class(),
    ),
  );
}

@Directive({
  selector: 'lk-input-group-addon, [lkInputGroupAddon]',
  host: {
    role: 'group',
    'data-slot': 'input-group-addon',
    '[attr.data-align]': 'align()',
    '[class]': 'hostClasses()',
    '(click)': 'onClick($event)',
  },
})
export class LkInputGroupAddon {
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly align = input<InputGroupAddonAlign>('inline-start');
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(inputGroupAddonVariants({ align: this.align() }), this.class()),
  );

  protected onClick(event: MouseEvent): void {
    const target = event.target as HTMLElement | null;
    if (target?.closest('button')) return;
    const control = this.el.nativeElement.parentElement?.querySelector<HTMLElement>(
      '[data-slot="input-group-control"]',
    );
    control?.focus();
  }
}

@Directive({
  selector: 'button[lkInputGroupButton]',
  host: {
    '[attr.data-size]': 'size()',
    '[class]': 'hostClasses()',
  },
})
export class LkInputGroupButton {
  readonly variant = input<ButtonVariant>('ghost');
  readonly size = input<InputGroupButtonSize>('xs');
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(
      buttonVariants({ variant: this.variant(), size: 'default' }),
      inputGroupButtonVariants({ size: this.size() }),
      this.class(),
    ),
  );
}

@Directive({
  selector: 'span[lkInputGroupText], lk-input-group-text',
  host: {
    '[class]': 'hostClasses()',
  },
})
export class LkInputGroupText {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      "flex items-center gap-2 text-sm text-muted-foreground [&_svg]:pointer-events-none [&_svg:not([class*='size-'])]:size-4",
      this.class(),
    ),
  );
}

@Directive({
  selector: 'input[lkInputGroupInput]',
  host: {
    'data-slot': 'input-group-control',
    '[attr.id]': 'resolvedId()',
    '[attr.aria-describedby]': 'resolvedDescribedBy()',
    '[attr.aria-invalid]': 'resolvedInvalid() ? "true" : null',
    '[class]': 'hostClasses()',
  },
})
export class LkInputGroupInput {
  private readonly fieldCtx = inject(LK_FIELD_CONTEXT, { optional: true });
  readonly id = input<string | undefined>(undefined);
  readonly invalid = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly resolvedId = computed(() => this.id() ?? this.fieldCtx?.controlId() ?? null);
  protected readonly resolvedDescribedBy = computed(() => this.fieldCtx?.describedBy() ?? null);
  protected readonly resolvedInvalid = computed(
    () => this.invalid() || (this.fieldCtx?.invalid() ?? false),
  );

  protected readonly hostClasses = computed(() =>
    cn(
      'h-full w-full min-w-0 flex-1 rounded-none border-0 bg-transparent px-3 py-1 text-base shadow-none outline-none selection:bg-primary selection:text-primary-foreground placeholder:text-muted-foreground focus-visible:ring-0 disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50 md:text-sm dark:bg-transparent',
      this.class(),
    ),
  );
}

@Directive({
  selector: 'textarea[lkInputGroupTextarea]',
  host: {
    'data-slot': 'input-group-control',
    '[attr.id]': 'resolvedId()',
    '[attr.aria-describedby]': 'resolvedDescribedBy()',
    '[attr.aria-invalid]': 'resolvedInvalid() ? "true" : null',
    '[class]': 'hostClasses()',
  },
})
export class LkInputGroupTextarea {
  private readonly fieldCtx = inject(LK_FIELD_CONTEXT, { optional: true });
  readonly id = input<string | undefined>(undefined);
  readonly invalid = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly resolvedId = computed(() => this.id() ?? this.fieldCtx?.controlId() ?? null);
  protected readonly resolvedDescribedBy = computed(() => this.fieldCtx?.describedBy() ?? null);
  protected readonly resolvedInvalid = computed(
    () => this.invalid() || (this.fieldCtx?.invalid() ?? false),
  );

  protected readonly hostClasses = computed(() =>
    cn(
      'flex field-sizing-content min-h-16 w-full flex-1 resize-none rounded-none border-0 bg-transparent px-3 py-3 text-base shadow-none outline-none placeholder:text-muted-foreground focus-visible:ring-0 disabled:cursor-not-allowed disabled:opacity-50 md:text-sm dark:bg-transparent',
      this.class(),
    ),
  );
}
