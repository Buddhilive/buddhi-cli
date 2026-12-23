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
import { cn } from '../../../lib/utils/cn';
import { type LkModalContext, syncDialogOpenState } from '../../../lib/utils/dialog-controller';
import { buttonVariants, type ButtonSize, type ButtonVariant } from '../button';

let nextAlertDialogId = 0;

export type AlertDialogSize = 'default' | 'sm';

export const LK_ALERT_DIALOG_CONTEXT = new InjectionToken<LkModalContext>(
  'LK_ALERT_DIALOG_CONTEXT',
);

/**
 * Root state coordinator for a non-backdrop-dismissible `LkAlertDialog`.
 */
@Component({
  selector: 'lk-alert-dialog',
  template: `<ng-content />`,
  providers: [
    {
      provide: LK_ALERT_DIALOG_CONTEXT,
      useFactory: () => inject(LkAlertDialog).context,
    },
  ],
  host: {
    'data-slot': 'alert-dialog',
  },
})
export class LkAlertDialog {
  readonly open = model<boolean>(false);

  private readonly uid = ++nextAlertDialogId;
  private readonly triggerEl = signal<HTMLElement | null>(null);
  private readonly _hasTitle = signal(false);
  private readonly _hasDescription = signal(false);

  readonly context: LkModalContext = {
    open: this.open.asReadonly(),
    titleId: computed(() => `lk-alert-dialog-title-${this.uid}`),
    descriptionId: computed(() => `lk-alert-dialog-desc-${this.uid}`),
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
 * Trigger directive that opens the parent `LkAlertDialog`.
 */
@Directive({
  selector: '[lkAlertDialogTrigger]',
  host: {
    'data-slot': 'alert-dialog-trigger',
    'aria-haspopup': 'dialog',
    '[attr.aria-expanded]': 'ctx.open()',
    '(click)': 'onClick($event)',
  },
})
export class LkAlertDialogTrigger {
  protected readonly ctx = inject(LK_ALERT_DIALOG_CONTEXT);

  protected onClick(event: MouseEvent): void {
    this.ctx.registerTrigger(event.currentTarget as HTMLElement);
    this.ctx.setOpen(true);
  }
}

/**
 * Native `<dialog role="alertdialog">` modal surface that blocks backdrop dismissal.
 */
@Component({
  selector: 'lk-alert-dialog-content',
  template: `
    <dialog
      #dialogEl
      role="alertdialog"
      data-slot="alert-dialog-content"
      [attr.data-size]="size()"
      [attr.data-state]="ctx.open() ? 'open' : 'closed'"
      [attr.aria-labelledby]="ctx.hasTitle() ? ctx.titleId() : null"
      [attr.aria-describedby]="ctx.hasDescription() ? ctx.descriptionId() : null"
      [class]="dialogClasses()"
      (cancel)="onCancel($event)"
    >
      @if (ctx.open()) {
        <ng-content />
      }
    </dialog>
  `,
  host: {
    'data-slot': 'alert-dialog-portal',
  },
})
export class LkAlertDialogContent implements OnDestroy {
  protected readonly ctx = inject(LK_ALERT_DIALOG_CONTEXT);

  readonly size = input<AlertDialogSize>('default');
  readonly class = input<string>('');

  private readonly dialogRef = viewChild<ElementRef<HTMLDialogElement>>('dialogEl');
  private readonly wasOpen = signal(false);

  protected readonly dialogClasses = computed(() =>
    cn(
      'group/alert-dialog-content fixed top-1/2 left-1/2 m-0 grid w-full max-w-[calc(100%-2rem)] -translate-x-1/2 -translate-y-1/2 gap-4 rounded-lg border border-border bg-background p-6 text-foreground shadow-lg outline-none duration-200 backdrop:bg-black/50 data-[size=sm]:max-w-xs data-[size=default]:sm:max-w-lg [&:not([open])]:hidden open:animate-in open:fade-in-0 open:zoom-in-95',
      this.class(),
    ),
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

  protected onCancel(event: Event): void {
    event.preventDefault();
  }
}

/**
 * Optional media/icon container for `LkAlertDialogHeader`.
 */
@Component({
  selector: 'lk-alert-dialog-media',
  template: `<ng-content />`,
  host: {
    'data-slot': 'alert-dialog-media',
    '[class]': 'hostClasses()',
  },
})
export class LkAlertDialogMedia {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      "mb-2 inline-flex size-16 items-center justify-center rounded-md bg-muted sm:group-data-[size=default]/alert-dialog-content:row-span-2 *:[svg:not([class*='size-'])]:size-8",
      this.class(),
    ),
  );
}

/**
 * Header layout container for `LkAlertDialogContent`.
 */
@Component({
  selector: 'lk-alert-dialog-header',
  template: `<ng-content />`,
  host: {
    'data-slot': 'alert-dialog-header',
    '[class]': 'hostClasses()',
  },
})
export class LkAlertDialogHeader {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      'grid grid-rows-[auto_1fr] place-items-center gap-1.5 text-center has-data-[slot=alert-dialog-media]:grid-rows-[auto_auto_1fr] has-data-[slot=alert-dialog-media]:gap-x-6 sm:group-data-[size=default]/alert-dialog-content:place-items-start sm:group-data-[size=default]/alert-dialog-content:text-left sm:group-data-[size=default]/alert-dialog-content:has-data-[slot=alert-dialog-media]:grid-rows-[auto_1fr]',
      this.class(),
    ),
  );
}

/**
 * Footer action container for `LkAlertDialogContent`.
 */
@Component({
  selector: 'lk-alert-dialog-footer',
  template: `<ng-content />`,
  host: {
    'data-slot': 'alert-dialog-footer',
    '[class]': 'hostClasses()',
  },
})
export class LkAlertDialogFooter {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      'flex flex-col-reverse gap-2 group-data-[size=sm]/alert-dialog-content:grid group-data-[size=sm]/alert-dialog-content:grid-cols-2 sm:flex-row sm:justify-end',
      this.class(),
    ),
  );
}

/**
 * Accessible heading for `LkAlertDialogContent`.
 */
@Component({
  selector: 'lk-alert-dialog-title',
  template: `<ng-content />`,
  host: {
    'data-slot': 'alert-dialog-title',
    '[attr.id]': 'ctx.titleId()',
    '[class]': 'hostClasses()',
  },
})
export class LkAlertDialogTitle implements OnDestroy {
  protected readonly ctx = inject(LK_ALERT_DIALOG_CONTEXT);
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(
      'text-lg font-semibold sm:group-data-[size=default]/alert-dialog-content:group-has-data-[slot=alert-dialog-media]/alert-dialog-content:col-start-2',
      this.class(),
    ),
  );

  constructor() {
    this.ctx.registerTitle(true);
  }

  ngOnDestroy(): void {
    this.ctx.registerTitle(false);
  }
}

/**
 * Accessible description for `LkAlertDialogContent`.
 */
@Component({
  selector: 'lk-alert-dialog-description',
  template: `<ng-content />`,
  host: {
    'data-slot': 'alert-dialog-description',
    '[attr.id]': 'ctx.descriptionId()',
    '[class]': 'hostClasses()',
  },
})
export class LkAlertDialogDescription implements OnDestroy {
  protected readonly ctx = inject(LK_ALERT_DIALOG_CONTEXT);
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

/**
 * Confirmation action button inside `LkAlertDialogFooter`.
 */
@Directive({
  selector: 'button[lkAlertDialogAction]',
  host: {
    'data-slot': 'alert-dialog-action',
    '[class]': 'hostClasses()',
    '(click)': 'onClick()',
  },
})
export class LkAlertDialogAction {
  private readonly ctx = inject(LK_ALERT_DIALOG_CONTEXT);

  readonly variant = input<ButtonVariant>('default');
  readonly size = input<ButtonSize>('default');
  readonly preventClose = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(buttonVariants({ variant: this.variant(), size: this.size() }), this.class()),
  );

  protected onClick(): void {
    if (!this.preventClose()) {
      this.ctx.setOpen(false);
    }
  }
}

/**
 * Cancel button inside `LkAlertDialogFooter` (defaults to `outline` button variant).
 */
@Directive({
  selector: 'button[lkAlertDialogCancel]',
  host: {
    'data-slot': 'alert-dialog-cancel',
    '[class]': 'hostClasses()',
    '(click)': 'ctx.setOpen(false)',
  },
})
export class LkAlertDialogCancel {
  protected readonly ctx = inject(LK_ALERT_DIALOG_CONTEXT);

  readonly variant = input<ButtonVariant>('outline');
  readonly size = input<ButtonSize>('default');
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(buttonVariants({ variant: this.variant(), size: this.size() }), this.class()),
  );
}
