import {
  booleanAttribute,
  Component,
  computed,
  Directive,
  effect,
  ElementRef,
  inject,
  InjectionToken,
  input,
  model,
  type OnDestroy,
  signal,
  viewChild,
} from '@angular/core';
import { LucideX } from '@lucide/angular';
import { cn } from '../../../lib/utils/cn';
import {
  isDialogBackdropClick,
  type LkModalContext,
  syncDialogOpenState,
} from '../../../lib/utils/dialog-controller';
import { LkButton } from '../button';

let nextDialogId = 0;

export const LK_DIALOG_CONTEXT = new InjectionToken<LkModalContext>('LK_DIALOG_CONTEXT');

/**
 * Root state coordinator for a modal `LkDialog`.
 */
@Component({
  selector: 'lk-dialog',
  template: `<ng-content />`,
  providers: [
    {
      provide: LK_DIALOG_CONTEXT,
      useFactory: () => inject(LkDialog).context,
    },
  ],
  host: {
    'data-slot': 'dialog',
  },
})
export class LkDialog {
  readonly open = model<boolean>(false);

  private readonly uid = ++nextDialogId;
  private readonly triggerEl = signal<HTMLElement | null>(null);
  private readonly _hasTitle = signal(false);
  private readonly _hasDescription = signal(false);

  readonly context: LkModalContext = {
    open: this.open.asReadonly(),
    titleId: computed(() => `lk-dialog-title-${this.uid}`),
    descriptionId: computed(() => `lk-dialog-desc-${this.uid}`),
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
 * Trigger directive that opens the parent `LkDialog` and registers focus restoration.
 */
@Directive({
  selector: '[lkDialogTrigger]',
  host: {
    'data-slot': 'dialog-trigger',
    'aria-haspopup': 'dialog',
    '[attr.aria-expanded]': 'ctx.open()',
    '[attr.type]': 'isNativeButton ? (type() ?? "button") : null',
    '(click)': 'onClick($event)',
  },
})
export class LkDialogTrigger {
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  protected readonly ctx = inject(LK_DIALOG_CONTEXT);
  protected readonly isNativeButton = this.el.nativeElement.tagName === 'BUTTON';
  readonly type = input<'button' | 'submit' | 'reset' | undefined>(undefined);

  protected onClick(event: MouseEvent): void {
    this.ctx.registerTrigger(event.currentTarget as HTMLElement);
    this.ctx.setOpen(true);
  }
}

/**
 * Close button/trigger directive inside `LkDialog`.
 */
@Directive({
  selector: '[lkDialogClose]',
  host: {
    'data-slot': 'dialog-close',
    '[attr.type]': 'isNativeButton ? (type() ?? "button") : null',
    '(click)': 'ctx.setOpen(false)',
  },
})
export class LkDialogClose {
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  protected readonly ctx = inject(LK_DIALOG_CONTEXT);
  protected readonly isNativeButton = this.el.nativeElement.tagName === 'BUTTON';
  readonly type = input<'button' | 'submit' | 'reset' | undefined>(undefined);
}

/**
 * Native `<dialog>` top-layer modal surface for `LkDialog`.
 */
@Component({
  selector: 'lk-dialog-content',
  imports: [LucideX],
  template: `
    <dialog
      #dialogEl
      data-slot="dialog-content"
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
            data-slot="dialog-close"
            aria-label="Close"
            (click)="ctx.setOpen(false)"
            class="absolute top-4 right-4 rounded-xs opacity-70 ring-offset-background transition-opacity hover:opacity-100 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:outline-hidden disabled:pointer-events-none [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4"
          >
            <svg lucideX class="size-4" aria-hidden="true" />
            <span class="sr-only">Close</span>
          </button>
        }
      }
    </dialog>
  `,
  host: {
    'data-slot': 'dialog-portal',
  },
})
export class LkDialogContent implements OnDestroy {
  protected readonly ctx = inject(LK_DIALOG_CONTEXT);

  readonly showCloseButton = input(true, { transform: booleanAttribute });
  readonly closeOnBackdrop = input(true, { transform: booleanAttribute });
  readonly class = input<string>('');

  private readonly dialogRef = viewChild<ElementRef<HTMLDialogElement>>('dialogEl');
  private readonly wasOpen = signal(false);

  protected readonly dialogClasses = computed(() =>
    cn(
      'fixed top-1/2 left-1/2 m-0 grid w-full max-w-[calc(100%-2rem)] -translate-x-1/2 -translate-y-1/2 gap-4 rounded-lg border border-border bg-background p-6 text-foreground shadow-lg outline-none duration-200 backdrop:bg-black/50 sm:max-w-lg [&:not([open])]:hidden open:animate-in open:fade-in-0 open:zoom-in-95',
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
 * Header layout container for `LkDialogContent`.
 */
@Component({
  selector: 'lk-dialog-header',
  template: `<ng-content />`,
  host: {
    'data-slot': 'dialog-header',
    '[class]': 'hostClasses()',
  },
})
export class LkDialogHeader {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('flex flex-col gap-2 text-center sm:text-left', this.class()),
  );
}

/**
 * Footer layout container for `LkDialogContent`, with an optional built-in close button.
 */
@Component({
  selector: 'lk-dialog-footer',
  imports: [LkButton],
  template: `
    <ng-content />
    @if (showCloseButton()) {
      <button type="button" lkButton variant="outline" (click)="ctx.setOpen(false)">
        Close
      </button>
    }
  `,
  host: {
    'data-slot': 'dialog-footer',
    '[class]': 'hostClasses()',
  },
})
export class LkDialogFooter {
  protected readonly ctx = inject(LK_DIALOG_CONTEXT);
  readonly showCloseButton = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn('flex flex-col-reverse gap-2 sm:flex-row sm:justify-end', this.class()),
  );
}

/**
 * Accessible heading for `LkDialogContent`.
 */
@Component({
  selector: 'lk-dialog-title',
  template: `<ng-content />`,
  host: {
    'data-slot': 'dialog-title',
    '[attr.id]': 'ctx.titleId()',
    '[class]': 'hostClasses()',
  },
})
export class LkDialogTitle implements OnDestroy {
  protected readonly ctx = inject(LK_DIALOG_CONTEXT);
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn('text-lg leading-none font-semibold', this.class()),
  );

  constructor() {
    this.ctx.registerTitle(true);
  }

  ngOnDestroy(): void {
    this.ctx.registerTitle(false);
  }
}

/**
 * Accessible description for `LkDialogContent`.
 */
@Component({
  selector: 'lk-dialog-description',
  template: `<ng-content />`,
  host: {
    'data-slot': 'dialog-description',
    '[attr.id]': 'ctx.descriptionId()',
    '[class]': 'hostClasses()',
  },
})
export class LkDialogDescription implements OnDestroy {
  protected readonly ctx = inject(LK_DIALOG_CONTEXT);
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
