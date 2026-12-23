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

let nextTooltipId = 0;

export interface LkTooltipProviderConfig {
  readonly delayDuration: Signal<number>;
}

export const LK_TOOLTIP_PROVIDER_CONFIG = new InjectionToken<LkTooltipProviderConfig>(
  'LK_TOOLTIP_PROVIDER_CONFIG',
);

export interface LkTooltipContext {
  readonly open: Signal<boolean>;
  readonly tooltipId: Signal<string>;
  readonly triggerEl: Signal<HTMLElement | null>;
  readonly registerTrigger: (el: HTMLElement | null) => void;
  readonly scheduleOpen: () => void;
  readonly scheduleClose: () => void;
  readonly cancelClose: () => void;
  readonly closeImmediate: () => void;
}

export const LK_TOOLTIP_CONTEXT = new InjectionToken<LkTooltipContext>('LK_TOOLTIP_CONTEXT');

/**
 * Optional provider configuring default `delayDuration` for descendant `LkTooltip` instances.
 */
@Component({
  selector: 'lk-tooltip-provider',
  template: `<ng-content />`,
  providers: [
    {
      provide: LK_TOOLTIP_PROVIDER_CONFIG,
      useFactory: () => {
        const provider = inject(LkTooltipProvider);
        return { delayDuration: provider.delayDuration };
      },
    },
  ],
  host: {
    'data-slot': 'tooltip-provider',
  },
})
export class LkTooltipProvider {
  readonly delayDuration = input<number>(0);
}

/**
 * Root state coordinator for a WCAG 1.4.13 compliant `LkTooltip`.
 */
@Component({
  selector: 'lk-tooltip',
  template: `<ng-content />`,
  providers: [
    {
      provide: LK_TOOLTIP_CONTEXT,
      useFactory: () => inject(LkTooltip).context,
    },
  ],
  host: {
    'data-slot': 'tooltip',
  },
})
export class LkTooltip implements OnDestroy {
  private readonly providerConfig = inject(LK_TOOLTIP_PROVIDER_CONFIG, { optional: true });

  readonly open = model<boolean>(false);
  readonly delayDuration = input<number | undefined>(undefined);
  readonly trigger = input<HTMLElement | null>(null);

  private readonly uid = ++nextTooltipId;
  private readonly triggerEl = signal<HTMLElement | null>(null);
  private openTimer: ReturnType<typeof setTimeout> | null = null;
  private closeTimer: ReturnType<typeof setTimeout> | null = null;

  private readonly effectiveDelay = computed(
    () => this.delayDuration() ?? this.providerConfig?.delayDuration() ?? 0,
  );

  constructor() {
    effect(() => {
      const external = this.trigger();
      if (external) {
        this.triggerEl.set(external);
      }
    });
  }

  readonly context: LkTooltipContext = {
    open: this.open.asReadonly(),
    tooltipId: computed(() => `lk-tooltip-${this.uid}`),
    triggerEl: this.triggerEl.asReadonly(),
    registerTrigger: (el: HTMLElement | null) => this.triggerEl.set(el),
    scheduleOpen: () => {
      this.clearCloseTimer();
      this.clearOpenTimer();
      const delay = this.effectiveDelay();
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
      this.closeTimer = setTimeout(() => {
        this.closeTimer = null;
        this.open.set(false);
      }, 100);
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
 * Focusable trigger directive that opens `LkTooltip` on hover/focus and dismisses on `Escape`.
 */
@Directive({
  selector: '[lkTooltipTrigger]',
  host: {
    'data-slot': 'tooltip-trigger',
    '[attr.aria-describedby]': 'ctx.open() ? ctx.tooltipId() : null',
    '(mouseenter)': 'ctx.scheduleOpen()',
    '(mouseleave)': 'ctx.scheduleClose()',
    '(focus)': 'ctx.scheduleOpen()',
    '(blur)': 'ctx.closeImmediate()',
    '(keydown.escape)': 'onEscape($event)',
  },
})
export class LkTooltipTrigger {
  protected readonly ctx = inject(LK_TOOLTIP_CONTEXT);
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
 * Floating `@angular/cdk/overlay` tooltip content with `role="tooltip"` and arrow indicator.
 */
@Component({
  selector: 'lk-tooltip-content',
  template: `
    <ng-template #portalTpl>
      <div
        role="tooltip"
        data-slot="tooltip-content"
        [attr.id]="ctx.tooltipId()"
        [attr.data-state]="ctx.open() ? 'open' : 'closed'"
        [attr.data-side]="side()"
        [class]="contentClasses()"
        (mouseenter)="ctx.cancelClose()"
        (mouseleave)="ctx.scheduleClose()"
      >
        <ng-content />
        <span
          data-slot="tooltip-arrow"
          aria-hidden="true"
          class="pointer-events-none absolute -z-10 size-2.5 rotate-45 rounded-[2px] bg-foreground"
          [class]="arrowClasses()"
        ></span>
      </div>
    </ng-template>
  `,
})
export class LkTooltipContent implements OnDestroy {
  protected readonly ctx = inject(LK_TOOLTIP_CONTEXT);
  private readonly overlay = inject(Overlay);
  private readonly vcr = inject(ViewContainerRef);
  private readonly platformId = inject(PLATFORM_ID);
  private readonly destroyRef = inject(DestroyRef);

  readonly side = input<OverlaySide>('top');
  readonly align = input<OverlayAlign>('center');
  readonly sideOffset = input<number>(6);
  readonly class = input<string>('');

  private readonly portalTpl = viewChild.required<TemplateRef<unknown>>('portalTpl');
  private overlayRef: OverlayRef | null = null;

  protected readonly contentClasses = computed(() =>
    cn(
      'relative z-50 w-fit rounded-md bg-foreground px-3 py-1.5 text-xs text-balance text-background shadow-sm animate-in fade-in-0 zoom-in-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2',
      this.class(),
    ),
  );

  protected readonly arrowClasses = computed(() => {
    const s = this.side();
    if (s === 'top') return '-bottom-1 left-1/2 -translate-x-1/2';
    if (s === 'bottom') return '-top-1 left-1/2 -translate-x-1/2';
    if (s === 'left') return '-right-1 top-1/2 -translate-y-1/2';
    return '-left-1 top-1/2 -translate-y-1/2';
  });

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

  private detachOverlay(): void {
    if (this.overlayRef?.hasAttached()) {
      this.overlayRef.detach();
    }
  }

  private disposeOverlay(): void {
    this.overlayRef?.dispose();
    this.overlayRef = null;
  }
}
