import {
  afterNextRender,
  booleanAttribute,
  Component,
  computed,
  DestroyRef,
  Directive,
  effect,
  ElementRef,
  inject,
  input,
  numberAttribute,
} from '@angular/core';
import { LucideArrowDown } from '@lucide/angular';
import { cn } from '../../../lib/utils/cn';
import { type ButtonSize, type ButtonVariant, buttonVariants } from '../button';
import { LkMessageScrollerController } from './message-scroller.service';
import {
  DEFAULT_SCROLL_EDGE_THRESHOLD,
  DEFAULT_SCROLL_MARGIN,
  DEFAULT_SCROLL_PREVIOUS_ITEM_PEEK,
  type MessageScrollerButtonDirection,
  type MessageScrollerDefaultScrollPosition,
} from './message-scroller-types';

function syncControllerInputs(
  controller: LkMessageScrollerController,
  {
    autoScroll,
    defaultScrollPosition,
    preserveScrollOnPrepend,
    scrollEdgeThreshold,
    scrollPreviousItemPeek,
    scrollMargin,
  }: {
    autoScroll: boolean;
    defaultScrollPosition: MessageScrollerDefaultScrollPosition;
    preserveScrollOnPrepend: boolean;
    scrollEdgeThreshold: number;
    scrollPreviousItemPeek: number;
    scrollMargin: number;
  },
): void {
  controller.autoScroll.set(autoScroll);
  controller.defaultScrollPosition.set(defaultScrollPosition);
  controller.preserveScrollOnPrepend.set(preserveScrollOnPrepend);
  controller.scrollEdgeThreshold.set(scrollEdgeThreshold);
  controller.scrollPreviousItemPeek.set(scrollPreviousItemPeek);
  controller.scrollMargin.set(scrollMargin);
}

/**
 * Optional outer provider sharing `LkMessageScrollerController` across sibling controls.
 */
@Directive({
  selector: 'lk-message-scroller-provider, [lkMessageScrollerProvider]',
  providers: [LkMessageScrollerController],
  host: {
    'data-slot': 'message-scroller-provider',
  },
})
export class LkMessageScrollerProvider {
  readonly controller = inject(LkMessageScrollerController);

  readonly autoScroll = input(false, { transform: booleanAttribute });
  readonly defaultScrollPosition = input<MessageScrollerDefaultScrollPosition>('end');
  readonly preserveScrollOnPrepend = input(false, { transform: booleanAttribute });
  readonly scrollEdgeThreshold = input(DEFAULT_SCROLL_EDGE_THRESHOLD, {
    transform: numberAttribute,
  });
  readonly scrollPreviousItemPeek = input(DEFAULT_SCROLL_PREVIOUS_ITEM_PEEK, {
    transform: numberAttribute,
  });
  readonly scrollMargin = input(DEFAULT_SCROLL_MARGIN, { transform: numberAttribute });

  constructor() {
    effect(() => {
      syncControllerInputs(this.controller, {
        autoScroll: this.autoScroll(),
        defaultScrollPosition: this.defaultScrollPosition(),
        preserveScrollOnPrepend: this.preserveScrollOnPrepend(),
        scrollEdgeThreshold: this.scrollEdgeThreshold(),
        scrollPreviousItemPeek: this.scrollPreviousItemPeek(),
        scrollMargin: this.scrollMargin(),
      });
    });
  }
}

/**
 * Root container for an auto-scrolling chat transcript.
 */
@Directive({
  selector: 'lk-message-scroller, [lkMessageScroller]',
  providers: [
    {
      provide: LkMessageScrollerController,
      useFactory: () =>
        inject(LkMessageScrollerProvider, { optional: true })?.controller ??
        inject(LkMessageScrollerController, { optional: true, skipSelf: true }) ??
        new LkMessageScrollerController(),
    },
  ],
  host: {
    'data-slot': 'message-scroller',
    '[class]': 'hostClass()',
  },
})
export class LkMessageScroller {
  readonly controller = inject(LkMessageScrollerController);
  private readonly outerProvider = inject(LkMessageScrollerProvider, { optional: true });
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);

  readonly autoScroll = input(false, { transform: booleanAttribute });
  readonly defaultScrollPosition = input<MessageScrollerDefaultScrollPosition>('end');
  readonly preserveScrollOnPrepend = input(false, { transform: booleanAttribute });
  readonly scrollEdgeThreshold = input(DEFAULT_SCROLL_EDGE_THRESHOLD, {
    transform: numberAttribute,
  });
  readonly scrollPreviousItemPeek = input(DEFAULT_SCROLL_PREVIOUS_ITEM_PEEK, {
    transform: numberAttribute,
  });
  readonly scrollMargin = input(DEFAULT_SCROLL_MARGIN, { transform: numberAttribute });
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('group/message-scroller relative flex size-full min-h-0 flex-col overflow-hidden', this.class()),
  );

  constructor() {
    this.controller.registerRoot(this.elementRef.nativeElement);

    afterNextRender(() => {
      this.controller.initializeAfterRender();
    });

    effect(() => {
      if (!this.outerProvider) {
        syncControllerInputs(this.controller, {
          autoScroll: this.autoScroll(),
          defaultScrollPosition: this.defaultScrollPosition(),
          preserveScrollOnPrepend: this.preserveScrollOnPrepend(),
          scrollEdgeThreshold: this.scrollEdgeThreshold(),
          scrollPreviousItemPeek: this.scrollPreviousItemPeek(),
          scrollMargin: this.scrollMargin(),
        });
      }
    });
  }
}

/**
 * Scrollable viewport element observed by `LkMessageScrollerController`.
 */
@Directive({
  selector: 'lk-message-scroller-viewport, [lkMessageScrollerViewport]',
  host: {
    'data-slot': 'message-scroller-viewport',
    '[attr.data-autoscrolling]': 'controller.isAutoScrolling() ? "" : null',
    '[attr.data-pending-scroll]': 'controller.pendingDefaultScroll() ? "" : null',
    '[class]': 'hostClass()',
    '(scroll)': 'controller.onViewportScroll()',
    '(wheel)': 'controller.onViewportWheel($event)',
    '(touchstart)': 'controller.onViewportTouchStart()',
    '(keydown)': 'controller.onViewportKeyDown($event)',
  },
})
export class LkMessageScrollerViewport {
  protected readonly controller = inject(LkMessageScrollerController);
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);

  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'block size-full min-h-0 min-w-0 scroll-fade-b scrollbar-thin scrollbar-gutter-stable overflow-y-auto overscroll-contain contain-content data-autoscrolling:scrollbar-none data-pending-scroll:invisible',
      this.class(),
    ),
  );

  constructor() {
    this.controller.registerViewport(this.elementRef.nativeElement);
  }
}

/**
 * Flex column wrapper inside the viewport holding `LkMessageScrollerItem` elements.
 */
@Directive({
  selector: 'lk-message-scroller-content, [lkMessageScrollerContent]',
  host: {
    'data-slot': 'message-scroller-content',
    '[class]': 'hostClass()',
  },
})
export class LkMessageScrollerContent {
  private readonly controller = inject(LkMessageScrollerController);
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);

  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('flex h-max min-h-full flex-col gap-8', this.class()),
  );

  constructor() {
    this.controller.registerContent(this.elementRef.nativeElement);
  }
}

/**
 * Individual message row inside `LkMessageScrollerContent` with optional `scrollAnchor` pinning.
 */
@Directive({
  selector: 'lk-message-scroller-item, [lkMessageScrollerItem]',
  host: {
    'data-slot': 'message-scroller-item',
    '[attr.data-message-id]': 'messageId() ?? null',
    '[attr.data-scroll-anchor]': 'scrollAnchor() ? "true" : null',
    '[class]': 'hostClass()',
  },
})
export class LkMessageScrollerItem {
  private readonly controller = inject(LkMessageScrollerController);
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly destroyRef = inject(DestroyRef);

  readonly messageId = input<string | undefined>(undefined);
  readonly scrollAnchor = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('min-w-0 shrink-0 [contain-intrinsic-size:auto_10rem] [content-visibility:auto]', this.class()),
  );

  constructor() {
    let cleanup: (() => void) | null = null;
    effect(() => {
      cleanup?.();
      cleanup = this.controller.registerItem(this.messageId(), this.elementRef.nativeElement);
    });
    this.destroyRef.onDestroy(() => cleanup?.());
  }
}

/**
 * Floating action button to jump to the start or end of the scroller when scrolled away.
 */
@Component({
  selector: 'button[lkMessageScrollerButton], lk-message-scroller-button',
  imports: [LucideArrowDown],
  host: {
    'data-slot': 'message-scroller-button',
    '[attr.type]': 'isNativeButton ? "button" : null',
    '[attr.data-direction]': 'direction()',
    '[attr.data-variant]': 'variant()',
    '[attr.data-size]': 'size()',
    '[attr.data-active]': 'isActive() ? "true" : "false"',
    '[attr.aria-hidden]': 'isActive() ? null : "true"',
    '[attr.tabindex]': 'isActive() ? null : -1',
    '[class]': 'hostClass()',
    '(click)': 'handleClick()',
  },
  template: `
    <ng-content>
      <svg lucideArrowDown class="size-4" aria-hidden="true" />
      <span class="sr-only">
        {{ direction() === 'end' ? 'Scroll to end' : 'Scroll to start' }}
      </span>
    </ng-content>
  `,
})
export class LkMessageScrollerButton {
  private readonly controller = inject(LkMessageScrollerController);
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);
  protected readonly isNativeButton = this.elementRef.nativeElement.tagName === 'BUTTON';

  readonly direction = input<MessageScrollerButtonDirection>('end');
  readonly variant = input<ButtonVariant>('secondary');
  readonly size = input<ButtonSize>('icon-sm');
  readonly class = input<string>('');

  protected readonly isActive = computed(() => {
    const s = this.controller.scrollable();
    return this.direction() === 'end' ? s.end : s.start;
  });

  protected readonly hostClass = computed(() =>
    cn(
      buttonVariants({ variant: this.variant(), size: this.size() }),
      'absolute inset-s-1/2 -translate-x-1/2 border border-border bg-background text-foreground transition-[translate,scale,opacity] duration-200 hover:bg-muted hover:text-foreground data-[active=false]:pointer-events-none data-[active=false]:scale-95 data-[active=false]:opacity-0 data-[active=false]:duration-400 data-[active=false]:ease-[cubic-bezier(0.7,0,0.84,0)] data-[active=true]:translate-y-0 data-[active=true]:scale-100 data-[active=true]:opacity-100 data-[active=true]:ease-[cubic-bezier(0.23,1,0.32,1)] data-[direction=end]:bottom-4 data-[direction=end]:data-[active=false]:translate-y-full data-[direction=start]:top-4 data-[direction=start]:data-[active=false]:-translate-y-full rtl:translate-x-1/2 data-[direction=start]:[&_svg]:rotate-180',
      this.class(),
    ),
  );

  protected handleClick(): void {
    if (this.direction() === 'end') {
      this.controller.scrollToEnd({ behavior: 'smooth' });
    } else {
      this.controller.scrollToStart({ behavior: 'smooth' });
    }
  }
}
