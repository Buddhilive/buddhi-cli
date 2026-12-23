import {
  booleanAttribute,
  Component,
  computed,
  Directive,
  effect,
  type ElementRef,
  inject,
  InjectionToken,
  input,
  model,
  type OnDestroy,
  signal,
  viewChild,
} from '@angular/core';
import { LucideX } from '@lucide/angular';
import { cn, cva, type VariantProps } from '../../../lib/utils/cn';
import {
  isDialogBackdropClick,
  type LkModalContext,
  syncDialogOpenState,
} from '../../../lib/utils/dialog-controller';

let nextSheetId = 0;

export const sheetSideVariants = cva(
  'fixed m-0 flex flex-col gap-4 bg-background p-0 text-foreground shadow-lg outline-none transition ease-in-out duration-300 backdrop:bg-black/50 [&:not([open])]:hidden open:animate-in',
  {
    variants: {
      side: {
        right:
          'inset-y-0 right-0 left-auto h-full max-h-none w-3/4 border-l border-border sm:max-w-sm open:slide-in-from-right',
        left: 'inset-y-0 left-0 right-auto h-full max-h-none w-3/4 border-r border-border sm:max-w-sm open:slide-in-from-left',
        top: 'inset-x-0 top-0 bottom-auto h-auto w-full max-w-none border-b border-border open:slide-in-from-top',
        bottom:
          'inset-x-0 bottom-0 top-auto h-auto w-full max-w-none border-t border-border open:slide-in-from-bottom',
      },
    },
    defaultVariants: {
      side: 'right',
    },
  },
);

export type SheetSide = NonNullable<VariantProps<typeof sheetSideVariants>['side']>;

export const LK_SHEET_CONTEXT = new InjectionToken<LkModalContext>('LK_SHEET_CONTEXT');

/**
 * Root state coordinator for an edge-anchored `LkSheet`.
 */
@Component({
  selector: 'lk-sheet',
  template: `<ng-content />`,
  providers: [
    {
      provide: LK_SHEET_CONTEXT,
      useFactory: () => inject(LkSheet).context,
    },
  ],
  host: {
    'data-slot': 'sheet',
  },
})
export class LkSheet {
  readonly open = model<boolean>(false);

  private readonly uid = ++nextSheetId;
  private readonly triggerEl = signal<HTMLElement | null>(null);
  private readonly _hasTitle = signal(false);
  private readonly _hasDescription = signal(false);

  readonly context: LkModalContext = {
    open: this.open.asReadonly(),
    titleId: computed(() => `lk-sheet-title-${this.uid}`),
    descriptionId: computed(() => `lk-sheet-desc-${this.uid}`),
    hasTitle: this._hasTitle.asReadonly(),
    hasDescription: this._hasDescription.asReadonly(),
    setOpen: (value: boolean) => this.open.set(value),
    registerTrigger: (el: HTMLElement | null) => this.triggerEl.set(el),
    registerTitle: (present: boolean) => this._hasTitle.set(present),
    registerDescription: (present: boolean) => this._hasDescription.set(present),
    restoreFocus: () => {
      const el = this.triggerEl();
      if (el && typeof el.focus === 'function' && el.isConnected) {
        el.focus();
      }
    },
  };
}

/**
 * Trigger directive that opens the parent `LkSheet`.
 */
@Directive({
  selector: '[lkSheetTrigger]',
  host: {
    'data-slot': 'sheet-trigger',
    'aria-haspopup': 'dialog',
    '[attr.aria-expanded]': 'ctx.open()',
    '(click)': 'onClick($event)',
  },
})
export class LkSheetTrigger {
  protected readonly ctx = inject(LK_SHEET_CONTEXT);

  protected onClick(event: MouseEvent): void {
    this.ctx.registerTrigger(event.currentTarget as HTMLElement);
    this.ctx.setOpen(true);
  }
}

/**
 * Close directive for `LkSheet`.
 */
@Directive({
  selector: '[lkSheetClose]',
  host: {
    'data-slot': 'sheet-close',
    '(click)': 'ctx.setOpen(false)',
  },
})
export class LkSheetClose {
  protected readonly ctx = inject(LK_SHEET_CONTEXT);
}

/**
 * Native `<dialog>` slide-out panel for `LkSheet`.
 */
@Component({
  selector: 'lk-sheet-content',
  imports: [LucideX],
  template: `
    <dialog
      #dialogEl
      data-slot="sheet-content"
      [attr.data-side]="side()"
      [attr.data-state]="ctx.open() ? 'open' : 'closed'"
      [attr.aria-labelledby]="ctx.hasTitle() ? ctx.titleId() : null"
      [attr.aria-describedby]="ctx.hasDescription() ? ctx.descriptionId() : null"
      [class]="dialogClasses()"
      (click)="onBackdropClick($event)"
      (cancel)="onCancel($event)"
    >
      @if (ctx.open()) {
        <ng-content />
        @if (showCloseButton()) {
          <button
            type="button"
            data-slot="sheet-close"
            aria-label="Close"
            (click)="ctx.setOpen(false)"
            class="absolute top-4 right-4 rounded-xs opacity-70 ring-offset-background transition-opacity hover:opacity-100 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:outline-hidden disabled:pointer-events-none"
          >
            <svg lucideX class="size-4" aria-hidden="true" />
            <span class="sr-only">Close</span>
          </button>
        }
      }
    </dialog>
  `,
  host: {
    'data-slot': 'sheet-portal',
  },
})
export class LkSheetContent implements OnDestroy {
  protected readonly ctx = inject(LK_SHEET_CONTEXT);

  readonly side = input<SheetSide>('right');
  readonly showCloseButton = input(true, { transform: booleanAttribute });
  readonly closeOnBackdrop = input(true, { transform: booleanAttribute });
  readonly class = input<string>('');

  private readonly dialogRef = viewChild<ElementRef<HTMLDialogElement>>('dialogEl');
  private readonly wasOpen = signal(false);

  protected readonly dialogClasses = computed(() =>
    cn(sheetSideVariants({ side: this.side() }), this.class()),
  );

  constructor() {
    effect(() => {
      const dialog = this.dialogRef()?.nativeElement;
      const isOpen = this.ctx.open();
      syncDialogOpenState(dialog, isOpen, this.ctx.restoreFocus, this.wasOpen);
    });
  }

  ngOnDestroy(): void {
    const dialog = this.dialogRef()?.nativeElement;
    if (dialog && this.wasOpen()) {
      syncDialogOpenState(dialog, false, () => {}, this.wasOpen);
    }
  }

  protected onBackdropClick(event: MouseEvent): void {
    if (!this.closeOnBackdrop()) return;
    if (isDialogBackdropClick(this.dialogRef()?.nativeElement, event)) {
      this.ctx.setOpen(false);
    }
  }

  protected onCancel(event: Event): void {
    event.preventDefault();
    this.ctx.setOpen(false);
  }
}

/**
 * Header layout container for `LkSheetContent`.
 */
@Component({
  selector: 'lk-sheet-header',
  template: `<ng-content />`,
  host: {
    'data-slot': 'sheet-header',
    '[class]': 'hostClasses()',
  },
})
export class LkSheetHeader {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() => cn('flex flex-col gap-1.5 p-4', this.class()));
}

/**
 * Footer layout container for `LkSheetContent`.
 */
@Component({
  selector: 'lk-sheet-footer',
  template: `<ng-content />`,
  host: {
    'data-slot': 'sheet-footer',
    '[class]': 'hostClasses()',
  },
})
export class LkSheetFooter {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('mt-auto flex flex-col gap-2 p-4', this.class()),
  );
}

/**
 * Accessible heading for `LkSheetContent`.
 */
@Component({
  selector: 'lk-sheet-title',
  template: `<ng-content />`,
  host: {
    'data-slot': 'sheet-title',
    '[attr.id]': 'ctx.titleId()',
    '[class]': 'hostClasses()',
  },
})
export class LkSheetTitle implements OnDestroy {
  protected readonly ctx = inject(LK_SHEET_CONTEXT);
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('font-semibold text-foreground', this.class()),
  );

  constructor() {
    this.ctx.registerTitle(true);
  }

  ngOnDestroy(): void {
    this.ctx.registerTitle(false);
  }
}

/**
 * Accessible description for `LkSheetContent`.
 */
@Component({
  selector: 'lk-sheet-description',
  template: `<ng-content />`,
  host: {
    'data-slot': 'sheet-description',
    '[attr.id]': 'ctx.descriptionId()',
    '[class]': 'hostClasses()',
  },
})
export class LkSheetDescription implements OnDestroy {
  protected readonly ctx = inject(LK_SHEET_CONTEXT);
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('text-sm text-muted-foreground', this.class()),
  );

  constructor() {
    this.ctx.registerDescription(true);
  }

  ngOnDestroy(): void {
    this.ctx.registerDescription(false);
  }
}
