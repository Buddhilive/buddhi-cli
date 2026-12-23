import { Overlay, type OverlayRef } from '@angular/cdk/overlay';
import { TemplatePortal } from '@angular/cdk/portal';
import { isPlatformBrowser } from '@angular/common';
import {
  Component,
  computed,
  DestroyRef,
  Directive,
  effect,
  ElementRef,
  inject,
  InjectionToken,
  input,
  model,
  type OnDestroy,
  PLATFORM_ID,
  signal,
  type Signal,
  type TemplateRef,
  viewChild,
  ViewContainerRef,
} from '@angular/core';
import { cn } from '../../../lib/utils/cn';
import {
  buildConnectedPositions,
  type OverlayAlign,
  type OverlaySide,
} from '../../../lib/utils/overlay-positions';

export interface LkHoverCardContext {
  readonly open: Signal<boolean>;
  readonly triggerEl: Signal<HTMLElement | null>;
  readonly registerTrigger: (el: HTMLElement | null) => void;
  readonly scheduleOpen: () => void;
  readonly scheduleClose: () => void;
  readonly cancelClose: () => void;
  readonly closeImmediate: () => void;
}

export const LK_HOVER_CARD_CONTEXT = new InjectionToken<LkHoverCardContext>(
  'LK_HOVER_CARD_CONTEXT',
);

/**
 * Root state coordinator for a delayed preview `LkHoverCard`.
 */
@Component({
  selector: 'lk-hover-card',
  template: `<ng-content />`,
  providers: [
    {
      provide: LK_HOVER_CARD_CONTEXT,
      useFactory: () => inject(LkHoverCard).context,
    },
  ],
  host: {
    'data-slot': 'hover-card',
  },
})
export class LkHoverCard implements OnDestroy {
  readonly open = model<boolean>(false);
  readonly openDelay = input<number>(700);
  readonly closeDelay = input<number>(300);

  private readonly triggerEl = signal<HTMLElement | null>(null);
  private openTimer: ReturnType<typeof setTimeout> | null = null;
  private closeTimer: ReturnType<typeof setTimeout> | null = null;

  readonly context: LkHoverCardContext = {
    open: this.open.asReadonly(),
    triggerEl: this.triggerEl.asReadonly(),
    registerTrigger: (el: HTMLElement | null) => this.triggerEl.set(el),
    scheduleOpen: () => {
      this.clearCloseTimer();
      this.clearOpenTimer();
      const delay = this.openDelay();
      if (delay <= 0) {
        this.open.set(true);
        return;
      }
      this.openTimer = setTimeout(() => {
        this.openTimer = null;
        this.open.set(true);
      }, delay);
    },
    scheduleClose: () => {
      this.clearOpenTimer();
      this.clearCloseTimer();
      const delay = this.closeDelay();
      if (delay <= 0) {
        this.open.set(false);
        return;
      }
      this.closeTimer = setTimeout(() => {
        this.closeTimer = null;
        this.open.set(false);
      }, delay);
    },
    cancelClose: () => {
      this.clearCloseTimer();
    },
    closeImmediate: () => {
      this.clearOpenTimer();
      this.clearCloseTimer();
      this.open.set(false);
    },
  };

  ngOnDestroy(): void {
    this.clearOpenTimer();
    this.clearCloseTimer();
  }

  private clearOpenTimer(): void {
    if (this.openTimer !== null) {
      clearTimeout(this.openTimer);
      this.openTimer = null;
    }
  }

  private clearCloseTimer(): void {
    if (this.closeTimer !== null) {
      clearTimeout(this.closeTimer);
      this.closeTimer = null;
    }
  }
}

/**
 * Trigger directive for `LkHoverCard` supporting hover and keyboard focus.
 */
@Directive({
  selector: '[lkHoverCardTrigger]',
  host: {
    'data-slot': 'hover-card-trigger',
    '(mouseenter)': 'ctx.scheduleOpen()',
    '(mouseleave)': 'ctx.scheduleClose()',
    '(focus)': 'ctx.scheduleOpen()',
    '(blur)': 'ctx.scheduleClose()',
    '(keydown.escape)': 'onEscape($event)',
  },
})
export class LkHoverCardTrigger {
  protected readonly ctx = inject(LK_HOVER_CARD_CONTEXT);
  private readonly el = inject(ElementRef<HTMLElement>);

  constructor() {
    this.ctx.registerTrigger(this.el.nativeElement);
  }

  protected onEscape(event: Event): void {
    if (this.ctx.open()) {
      event.stopPropagation();
      this.ctx.closeImmediate();
    }
  }
}

/**
 * Floating `@angular/cdk/overlay` preview card for `LkHoverCard`.
 */
@Component({
  selector: 'lk-hover-card-content',
  template: `
    <ng-template #portalTpl>
      <div
        data-slot="hover-card-content"
        [attr.data-state]="ctx.open() ? 'open' : 'closed'"
        [attr.data-side]="side()"
        [class]="contentClasses()"
        (mouseenter)="onPointerEnter()"
        (mouseleave)="onPointerLeave()"
        (focusin)="ctx.cancelClose()"
        (focusout)="onFocusOut($event)"
      >
        <ng-content />
      </div>
    </ng-template>
  `,
})
export class LkHoverCardContent implements OnDestroy {
  protected readonly ctx = inject(LK_HOVER_CARD_CONTEXT);
  private readonly overlay = inject(Overlay);
  private readonly vcr = inject(ViewContainerRef);
  private readonly platformId = inject(PLATFORM_ID);
  private readonly destroyRef = inject(DestroyRef);

  readonly align = input<OverlayAlign>('center');
  readonly side = input<OverlaySide>('bottom');
  readonly sideOffset = input<number>(4);
  readonly class = input<string>('');

  private readonly portalTpl = viewChild.required<TemplateRef<unknown>>('portalTpl');
  private overlayRef: OverlayRef | null = null;
  private isPointerInside = false;

  protected readonly contentClasses = computed(() =>
    cn(
      'z-50 w-64 rounded-md border border-border bg-popover p-4 text-popover-foreground shadow-md outline-hidden animate-in fade-in-0 zoom-in-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2',
      this.class(),
    ),
  );

  constructor() {
    effect(() => {
      const isOpen = this.ctx.open();
      if (!isPlatformBrowser(this.platformId)) return;

      if (isOpen) {
        this.attachOverlay();
      } else {
        this.detachOverlay();
      }
    });

    this.destroyRef.onDestroy(() => this.disposeOverlay());
  }

  ngOnDestroy(): void {
    this.disposeOverlay();
  }

  private attachOverlay(): void {
    const anchor = this.ctx.triggerEl();
    if (!anchor) return;

    if (!this.overlayRef) {
      const positionStrategy = this.overlay
        .position()
        .flexibleConnectedTo(anchor)
        .withPositions(buildConnectedPositions(this.side(), this.align(), this.sideOffset()));

      this.overlayRef = this.overlay.create({
        positionStrategy,
        scrollStrategy: this.overlay.scrollStrategies.reposition(),
        hasBackdrop: false,
      });

      this.overlayRef.keydownEvents().subscribe((event) => {
        if (event.key === 'Escape') {
          this.ctx.closeImmediate();
        }
      });
    } else {
      const positionStrategy = this.overlay
        .position()
        .flexibleConnectedTo(anchor)
        .withPositions(buildConnectedPositions(this.side(), this.align(), this.sideOffset()));
      this.overlayRef.updatePositionStrategy(positionStrategy);
    }

    if (!this.overlayRef.hasAttached()) {
      this.overlayRef.attach(new TemplatePortal(this.portalTpl(), this.vcr));
    }
  }

  protected onPointerEnter(): void {
    this.isPointerInside = true;
    this.ctx.cancelClose();
  }

  protected onPointerLeave(): void {
    this.isPointerInside = false;
    this.ctx.scheduleClose();
  }

  protected onFocusOut(event: FocusEvent): void {
    if (this.isPointerInside) return;
    const container = event.currentTarget as HTMLElement | null;
    const next = event.relatedTarget as Node | null;
    if (container && next && container.contains(next)) return;
    this.ctx.scheduleClose();
  }

  private detachOverlay(): void {
    this.isPointerInside = false;
    if (this.overlayRef?.hasAttached()) {
      this.overlayRef.detach();
    }
  }

  private disposeOverlay(): void {
    this.isPointerInside = false;
    this.overlayRef?.dispose();
    this.overlayRef = null;
  }
}
