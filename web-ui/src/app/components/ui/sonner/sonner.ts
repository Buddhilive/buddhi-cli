import { isPlatformBrowser } from '@angular/common';
import {
  booleanAttribute,
  Component,
  computed,
  effect,
  type ElementRef,
  inject,
  input,
  type OnDestroy,
  PLATFORM_ID,
  signal,
  viewChild,
} from '@angular/core';
import {
  LucideCircleCheck,
  LucideInfo,
  LucideLoaderCircle,
  LucideOctagonX,
  LucideTriangleExclamationPoint,
  LucideX,
} from '@lucide/angular';
import {
  LkToastService,
  type ToastItem,
  type ToastPosition,
} from '../../../services/toast.service';
import { cn, cva } from '../../../lib/utils/cn';
import { LkButton } from '../button';

export const toasterPositionVariants = cva(
  'pointer-events-none fixed z-50 m-0 flex max-w-sm flex-col gap-2 border-0 bg-transparent p-4 outline-none',
  {
    variants: {
      position: {
        'top-left': 'top-0 left-0 right-auto bottom-auto items-start',
        'top-center': 'top-0 left-1/2 right-auto bottom-auto -translate-x-1/2 items-center',
        'top-right': 'top-0 right-0 left-auto bottom-auto items-end',
        'bottom-left': 'bottom-0 left-0 right-auto top-auto items-start',
        'bottom-center': 'bottom-0 left-1/2 right-auto top-auto -translate-x-1/2 items-center',
        'bottom-right': 'bottom-0 right-0 left-auto top-auto items-end',
      },
    },
    defaultVariants: {
      position: 'bottom-right',
    },
  },
);

/**
 * Top-layer toast host (`[popover="manual"]` with graceful fallback) powered by `LkToastService`.
 */
@Component({
  selector: 'lk-toaster',
  imports: [LucideCircleCheck, LucideInfo, LucideLoaderCircle, LucideOctagonX, LucideTriangleExclamationPoint, LucideX, LkButton],
  template: `
    <div class="sr-only" role="status" data-slot="toaster-live-status">
      {{ latestStatusMessage() }}
    </div>
    <div class="sr-only" role="alert" data-slot="toaster-live-alert">
      {{ latestAlertMessage() }}
    </div>
    <div class="sr-only" aria-live="polite" aria-atomic="true">
      @if (latestStatusToast(); as t) {
        {{ t.title }} {{ t.description ?? '' }}
      }
    </div>
    <section
      #toasterEl
      data-slot="toaster"
      aria-label="Notifications"
      [attr.popover]="supportsPopover ? 'manual' : null"
      [attr.data-position]="position()"
      [class]="containerClasses()"
      (mouseenter)="onPauseTimers()"
      (mouseleave)="onResumeTimers()"
      (focusin)="onPauseTimers()"
      (focusout)="onResumeTimers()"
    >
      @for (toast of visibleToastList(); track toast.id) {
        <div
          data-slot="toast"
          [attr.data-type]="toast.type"
          [attr.role]="toast.type === 'error' || toast.type === 'warning' ? 'alert' : 'status'"
          tabindex="0"
          class="pointer-events-auto relative flex w-80 items-start gap-3 rounded-lg border border-border bg-popover p-4 text-popover-foreground shadow-lg transition-transform duration-200 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
          [style.transform]="swipeTransform(toast.id)"
          (keydown.escape)="dismissToast(toast.id)"
          (pointerdown)="onPointerDown($event, toast)"
          (pointermove)="onPointerMove($event, toast.id)"
          (pointerup)="onPointerUp(toast.id)"
          (pointercancel)="onPointerCancel(toast.id)"
        >
          @switch (toast.type) {
            @case ('success') {
              <svg lucideCircleCheck class="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            }
            @case ('info') {
              <svg lucideInfo class="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            }
            @case ('warning') {
              <svg lucideTriangleExclamationPoint class="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            }
            @case ('error') {
              <svg lucideOctagonX
               
                class="mt-0.5 size-4 shrink-0 text-destructive"
                aria-hidden="true"
              />
            }
            @case ('loading') {
              <svg lucideLoaderCircle
               
                class="mt-0.5 size-4 shrink-0 animate-spin"
                aria-hidden="true"
              />
            }
          }

          <div class="grid flex-1 gap-1 text-sm">
            <div data-slot="toast-title" class="font-medium leading-none">{{ toast.title }}</div>
            @if (toast.description) {
              <div data-slot="toast-description" class="text-xs text-muted-foreground">
                {{ toast.description }}
              </div>
            }
            @if (toast.action || toast.cancel) {
              <div class="mt-2 flex items-center gap-2">
                @if (toast.action; as act) {
                  <button
                    type="button"
                    lkButton
                    size="xs"
                    (click)="onActionClick(toast.id, act.onClick, $event)"
                  >
                    {{ act.label }}
                  </button>
                }
                @if (toast.cancel; as cancelAct) {
                  <button
                    type="button"
                    lkButton
                    variant="outline"
                    size="xs"
                    (click)="onActionClick(toast.id, cancelAct.onClick, $event)"
                  >
                    {{ cancelAct.label }}
                  </button>
                }
              </div>
            }
          </div>

          @if (closeButton() && toast.dismissible) {
            <button
              type="button"
              data-slot="toast-close"
              aria-label="Close toast"
              (click)="dismissToast(toast.id)"
              class="rounded-xs opacity-70 transition-opacity hover:opacity-100 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
            >
              <svg lucideX class="size-3.5" aria-hidden="true" />
              <span class="sr-only">Close toast</span>
            </button>
          }
        </div>
      }
    </section>
  `,
})
export class LkToaster implements OnDestroy {
  private readonly toastService = inject(LkToastService);
  private readonly platformId = inject(PLATFORM_ID);


  readonly position = input<ToastPosition>('bottom-right');
  readonly visibleToasts = input<number>(3);
  readonly closeButton = input(true, { transform: booleanAttribute });
  readonly duration = input<number | undefined>(undefined);
  readonly class = input<string>('');

  private readonly toasterRef = viewChild<ElementRef<HTMLElement>>('toasterEl');
  private readonly timers = new Map<string, ReturnType<typeof setTimeout>>();
  private readonly paused = signal(false);
  private readonly swipeOffsets = signal<Record<string, number>>({});
  private activeSwipeId: string | null = null;
  private swipeStartX = 0;

  protected readonly supportsPopover =
    isPlatformBrowser(this.platformId) && typeof HTMLElement.prototype.showPopover === 'function';

  protected readonly visibleToastList = computed(() => {
    const all = this.toastService.toasts();
    const limit = Math.max(1, this.visibleToasts());
    return all.slice(-limit);
  });

  protected readonly latestStatusToast = computed(() => {
    const all = this.toastService.toasts();
    return all.length > 0 ? all[all.length - 1] : null;
  });

  protected readonly latestStatusMessage = computed(() => {
    const list = this.toastService.toasts().filter((t) => t.type !== 'error' && t.type !== 'warning');
    const last = list[list.length - 1];
    return last ? (last.description ? `${last.title}. ${last.description}` : last.title) : '';
  });

  protected readonly latestAlertMessage = computed(() => {
    const list = this.toastService.toasts().filter((t) => t.type === 'error' || t.type === 'warning');
    const last = list[list.length - 1];
    return last ? (last.description ? `${last.title}. ${last.description}` : last.title) : '';
  });

  protected readonly containerClasses = computed(() =>
    cn(toasterPositionVariants({ position: this.position() }), this.class()),
  );

  constructor() {
    effect(() => {
      const list = this.visibleToastList();
      const hostEl = this.toasterRef()?.nativeElement;

      if (this.supportsPopover && hostEl) {
        try {
          if (list.length > 0 && !hostEl.matches(':popover-open')) {
            hostEl.showPopover();
          } else if (list.length === 0 && hostEl.matches(':popover-open')) {
            hostEl.hidePopover();
          }
        } catch {
          // Ignore environments where popover state transitions throw
        }
      }

      this.syncTimers(list);
    });
  }

  ngOnDestroy(): void {
    this.clearAllTimers();
  }

  protected dismissToast(id: string): void {
    this.clearTimer(id);
    this.toastService.dismiss(id);
  }

  protected onActionClick(
    id: string,
    handler: (event: MouseEvent) => void,
    event: MouseEvent,
  ): void {
    handler(event);
    this.dismissToast(id);
  }

  protected onPauseTimers(): void {
    this.paused.set(true);
    this.clearAllTimers();
  }

  protected onResumeTimers(): void {
    this.paused.set(false);
    this.syncTimers(this.visibleToastList());
  }

  protected swipeTransform(id: string): string | null {
    const x = this.swipeOffsets()[id];
    return x ? `translate3d(${x}px, 0, 0)` : null;
  }

  protected onPointerDown(event: PointerEvent, toast: ToastItem): void {
    if (!toast.dismissible || event.button !== 0) return;
    if ((event.target as HTMLElement | null)?.closest('button')) return;
    this.activeSwipeId = toast.id;
    this.swipeStartX = event.clientX;
  }

  protected onPointerMove(event: PointerEvent, id: string): void {
    if (this.activeSwipeId !== id) return;
    const deltaX = event.clientX - this.swipeStartX;
    this.swipeOffsets.update((prev) => ({ ...prev, [id]: deltaX }));
  }

  protected onPointerUp(id: string): void {
    if (this.activeSwipeId !== id) return;
    this.activeSwipeId = null;
    const deltaX = this.swipeOffsets()[id] ?? 0;
    this.clearSwipeOffset(id);
    if (Math.abs(deltaX) >= 80) {
      this.dismissToast(id);
    }
  }

  protected onPointerCancel(id: string): void {
    if (this.activeSwipeId !== id) return;
    this.activeSwipeId = null;
    this.clearSwipeOffset(id);
  }

  private clearSwipeOffset(id: string): void {
    this.swipeOffsets.update((prev) => {
      const next = { ...prev };
      delete next[id];
      return next;
    });
  }

  private syncTimers(list: readonly ToastItem[]): void {
    const activeIds = new Set(list.map((t) => t.id));
    for (const [id] of this.timers) {
      if (!activeIds.has(id)) {
        this.clearTimer(id);
      }
    }

    if (this.paused()) return;

    for (const toast of list) {
      const effectiveDuration =
        toast.action || toast.cancel ? toast.duration : (this.duration() ?? toast.duration);
      if (!Number.isFinite(effectiveDuration) || effectiveDuration <= 0) continue;
      if (!this.timers.has(toast.id)) {
        const timer = setTimeout(() => {
          this.timers.delete(toast.id);
          this.toastService.dismiss(toast.id);
        }, effectiveDuration);
        this.timers.set(toast.id, timer);
      }
    }
  }

  private clearTimer(id: string): void {
    const existing = this.timers.get(id);
    if (existing !== undefined) {
      clearTimeout(existing);
      this.timers.delete(id);
    }
  }

  private clearAllTimers(): void {
    for (const timer of this.timers.values()) {
      clearTimeout(timer);
    }
    this.timers.clear();
  }
}
