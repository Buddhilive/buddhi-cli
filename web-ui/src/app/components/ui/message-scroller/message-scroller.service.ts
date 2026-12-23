import { isPlatformBrowser } from '@angular/common';
import {
  computed,
  DestroyRef,
  inject,
  Injectable,
  PLATFORM_ID,
  signal,
} from '@angular/core';
import {
  getElementScrollTop,
  getElementTop,
  getElementViewportTop,
  getFirstVisibleMessageItem,
  getFlexGap,
  getLastScrollAnchor,
  getMaxScrollTop,
  getMessageScrollerItems,
  getMessageScrollerScrollable,
  getMessageScrollerVisibilityState,
  getNewScrollAnchor,
  getTailSpacerHeight,
  getUnanchoredScrollAnchor,
  hasMultipleNewScrollAnchors,
} from './message-scroller-geometry';
import {
  AUTOSCROLLING_CLEAR_DELAY,
  DEFAULT_SCROLL_EDGE_THRESHOLD,
  DEFAULT_SCROLL_MARGIN,
  DEFAULT_SCROLL_PREVIOUS_ITEM_PEEK,
  EMPTY_MESSAGE_SCROLLER_SCROLLABLE,
  EMPTY_MESSAGE_SCROLLER_VISIBILITY_STATE,
  SCROLL_POSITION_EPSILON,
  USER_SCROLL_KEYS,
  type MessageScrollerDefaultScrollPosition,
  type MessageScrollerMode,
  type MessageScrollerScrollable,
  type MessageScrollerScrollOptions,
  type MessageScrollerVisibilityState,
} from './message-scroller-types';

/**
 * Signal-driven scroll controller for `LkMessageScroller` with full Shadcn parity:
 * sticky bottom auto-scroll, user-intent pause, `scrollAnchor` dynamic spacer,
 * `preserveScrollOnPrepend`, and intersection-based visibility tracking.
 */
@Injectable()
export class LkMessageScrollerController {
  private readonly isBrowser = isPlatformBrowser(inject(PLATFORM_ID));
  private readonly destroyRef = inject(DestroyRef);

  // Configuration signals updated by LkMessageScroller / LkMessageScrollerProvider
  readonly autoScroll = signal(false);
  readonly defaultScrollPosition = signal<MessageScrollerDefaultScrollPosition>('end');
  readonly preserveScrollOnPrepend = signal(false);
  readonly scrollEdgeThreshold = signal(DEFAULT_SCROLL_EDGE_THRESHOLD);
  readonly scrollPreviousItemPeek = signal(DEFAULT_SCROLL_PREVIOUS_ITEM_PEEK);
  readonly scrollMargin = signal(DEFAULT_SCROLL_MARGIN);

  // Public reactive state
  readonly scrollable = signal<MessageScrollerScrollable>(EMPTY_MESSAGE_SCROLLER_SCROLLABLE);
  readonly visibility = signal<MessageScrollerVisibilityState>(
    EMPTY_MESSAGE_SCROLLER_VISIBILITY_STATE,
  );
  readonly isAutoScrolling = signal(false);
  readonly pendingDefaultScroll = signal(true);

  readonly dataScrollable = computed(() => {
    const s = this.scrollable();
    const parts: string[] = [];
    if (s.start) parts.push('start');
    if (s.end) parts.push('end');
    return parts.length > 0 ? parts.join(' ') : null;
  });

  private rootEl: HTMLElement | null = null;
  private viewportEl: HTMLElement | null = null;
  private contentEl: HTMLElement | null = null;
  private spacerEl: HTMLElement | null = null;
  private spacerHeight = 0;
  private spacerGap = 0;

  private mode: MessageScrollerMode = 'free-scrolling';
  private defaultScrollApplied = false;
  private destroyed = false;
  private firstItemEl: HTMLElement | null = null;
  private itemCount = 0;
  private lastScrollTop = 0;
  private streamingTurnEl: HTMLElement | null = null;
  private pendingScrollToMessage: {
    id: string;
    options?: MessageScrollerScrollOptions;
  } | null = null;
  private prependRestore: { element: HTMLElement; viewportTop: number } | null = null;

  private readonly messageElements = new Map<string, HTMLElement>();
  private readonly visibleMessageIds = new Set<string>();
  private readonly handledScrollAnchors = new WeakSet<HTMLElement>();

  private resizeObserver: ResizeObserver | null = null;
  private mutationObserver: MutationObserver | null = null;
  private intersectionObserver: IntersectionObserver | null = null;
  private stateRafId: number | null = null;
  private visibilityRafId: number | null = null;
  private scrollRafId: number | null = null;
  private autoscrollingTimerId: ReturnType<typeof setTimeout> | null = null;
  private viewportCleanup: (() => void) | null = null;

  constructor() {
    this.destroyRef.onDestroy(() => this.teardown());
  }

  registerRoot(el: HTMLElement): void {
    this.rootEl = el;
    this.syncScrollableAttributes();
  }

  registerViewport(el: HTMLElement): void {
    if (this.viewportEl === el) return;
    this.viewportEl = el;

    if (!this.isBrowser) {
      this.pendingDefaultScroll.set(false);
    }
  }

  onViewportScroll(): void {
    this.handleViewportScroll();
  }

  onViewportWheel(event: WheelEvent): void {
    if (event.deltaY !== 0) {
      this.releaseAutoFollowOnUserIntent();
    }
  }

  onViewportTouchStart(): void {
    this.releaseAutoFollowOnUserIntent();
  }

  onViewportKeyDown(event: KeyboardEvent): void {
    if (USER_SCROLL_KEYS.has(event.key)) {
      this.releaseAutoFollowOnUserIntent();
    }
  }

  registerContent(el: HTMLElement): void {
    if (this.contentEl === el) return;
    this.contentEl = el;
  }

  initializeAfterRender(): void {
    if (!this.isBrowser || this.destroyed || !this.viewportEl || !this.contentEl) return;
    this.ensureTailSpacer(this.contentEl);
    this.spacerGap = getFlexGap(this.contentEl);
    this.setupObservers();
    this.applyDefaultScrollIfReady();
  }

  registerItem(messageId: string | undefined, el: HTMLElement): () => void {
    if (messageId) {
      this.messageElements.set(messageId, el);
      this.intersectionObserver?.observe(el);
    }

    return () => {
      if (messageId && this.messageElements.get(messageId) === el) {
        this.messageElements.delete(messageId);
        this.visibleMessageIds.delete(messageId);
      }
      this.intersectionObserver?.unobserve(el);
    };
  }

  scrollToEnd(options: MessageScrollerScrollOptions = {}): void {
    if (!this.isBrowser || !this.viewportEl) return;

    const behavior = this.resolveBehavior(options.behavior);
    this.mode = behavior === 'smooth' ? 'settling-jump' : this.autoScroll() ? 'following-bottom' : 'free-scrolling';
    this.setTailSpacerHeight(0);
    const maxTop = getMaxScrollTop(this.viewportEl);
    this.scrollToPosition(maxTop, { behavior, autoscrolling: behavior === 'smooth' });
  }

  scrollToStart(options: MessageScrollerScrollOptions = {}): void {
    if (!this.isBrowser || !this.viewportEl) return;

    const behavior = this.resolveBehavior(options.behavior);
    this.mode = behavior === 'smooth' ? 'settling-jump' : 'free-scrolling';
    this.scrollToPosition(0, { behavior, autoscrolling: behavior === 'smooth' });
  }

  scrollToMessage(messageId: string, options: MessageScrollerScrollOptions = {}): void {
    if (!this.isBrowser) return;

    const target = this.messageElements.get(messageId);
    if (!target || !this.viewportEl) {
      this.pendingScrollToMessage = { id: messageId, options };
      return;
    }

    this.pendingScrollToMessage = null;
    const align = options.align ?? 'start';
    const behavior = this.resolveBehavior(options.behavior);
    const scrollMargin = options.scrollMargin ?? this.scrollMargin();

    const targetTop = getElementScrollTop({
      align,
      element: target,
      scrollMargin,
      spacer: this.spacerEl,
      viewport: this.viewportEl,
    });

    this.mode = behavior === 'smooth' ? 'settling-jump' : 'free-scrolling';
    this.scrollToPosition(targetTop, { behavior, autoscrolling: behavior === 'smooth' });
  }

  private ensureTailSpacer(content: HTMLElement): void {
    if (this.spacerEl && this.spacerEl.parentElement === content) return;

    const spacer = document.createElement('div');
    spacer.setAttribute('aria-hidden', 'true');
    spacer.setAttribute('data-slot', 'message-scroller-spacer');
    spacer.hidden = true;
    spacer.style.pointerEvents = 'none';
    spacer.style.flexShrink = '0';
    content.appendChild(spacer);
    this.spacerEl = spacer;
  }

  private setTailSpacerHeight(height: number): void {
    if (!this.spacerEl) return;
    const next = Math.max(0, Math.ceil(height));
    if (this.spacerHeight === next) return;

    this.spacerHeight = next;
    this.spacerEl.hidden = next === 0;
    this.spacerEl.style.height = `${next}px`;
    this.spacerEl.style.marginTop = next > 0 ? `${-this.spacerGap}px` : '';
  }

  private setupObservers(): void {
    if (!this.isBrowser || !this.viewportEl || !this.contentEl) return;

    this.resizeObserver?.disconnect();
    this.mutationObserver?.disconnect();
    this.intersectionObserver?.disconnect();

    if (typeof ResizeObserver !== 'undefined') {
      this.resizeObserver = new ResizeObserver(() => this.handleContentOrViewportChange());
      this.resizeObserver.observe(this.viewportEl);
      this.resizeObserver.observe(this.contentEl);
    }

    if (typeof MutationObserver !== 'undefined') {
      this.mutationObserver = new MutationObserver(() => this.handleMutation());
      this.mutationObserver.observe(this.contentEl, { childList: true });
    }

    if (typeof IntersectionObserver !== 'undefined') {
      this.intersectionObserver = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            const target = entry.target as HTMLElement;
            const id = target.dataset['messageId'];
            if (!id) continue;
            if (entry.isIntersecting) {
              this.visibleMessageIds.add(id);
            } else {
              this.visibleMessageIds.delete(id);
            }
          }
          this.scheduleVisibilitySync();
        },
        { root: this.viewportEl },
      );

      for (const el of this.messageElements.values()) {
        this.intersectionObserver.observe(el);
      }
    }
  }

  private applyDefaultScrollIfReady(): void {
    if (!this.isBrowser || !this.viewportEl || !this.contentEl || this.defaultScrollApplied) {
      return;
    }

    const items = getMessageScrollerItems(this.contentEl, this.spacerEl);
    this.itemCount = items.length;
    this.firstItemEl = items[0] ?? null;

    if (items.length === 0) {
      this.pendingDefaultScroll.set(false);
      this.commitScrollState();
      return;
    }

    this.defaultScrollApplied = true;
    const pos = this.defaultScrollPosition();

    if (pos === 'start') {
      this.mode = 'free-scrolling';
      this.scrollToPosition(0, { behavior: 'auto' });
    } else if (pos === 'last-anchor') {
      const lastAnchor = getLastScrollAnchor(items);
      if (lastAnchor) {
        const top = getElementScrollTop({
          align: 'start',
          element: lastAnchor,
          scrollMargin: this.scrollMargin() + this.scrollPreviousItemPeek(),
          spacer: this.spacerEl,
          viewport: this.viewportEl,
        });
        this.scrollToPosition(top, { behavior: 'auto' });
      } else {
        this.scrollToPosition(getMaxScrollTop(this.viewportEl), { behavior: 'auto' });
      }
      this.mode = this.autoScroll() ? 'following-bottom' : 'free-scrolling';
    } else {
      this.mode = this.autoScroll() ? 'following-bottom' : 'free-scrolling';
      this.scrollToPosition(getMaxScrollTop(this.viewportEl), { behavior: 'auto' });
    }

    this.pendingDefaultScroll.set(false);
    this.commitScrollState();
    this.scheduleVisibilitySync();
  }

  private handleMutation(): void {
    if (!this.viewportEl || !this.contentEl) return;

    this.ensureTailSpacer(this.contentEl);
    const items = getMessageScrollerItems(this.contentEl, this.spacerEl);
    const prevCount = this.itemCount;
    const nextFirst = items[0] ?? null;

    // Detect prepend when first item changed and we're preserving scroll
    if (
      this.preserveScrollOnPrepend() &&
      this.firstItemEl &&
      nextFirst &&
      nextFirst !== this.firstItemEl &&
      items.includes(this.firstItemEl)
    ) {
      this.prependRestore = {
        element: this.firstItemEl,
        viewportTop: getElementViewportTop(this.firstItemEl, this.viewportEl),
      };
    }

    this.firstItemEl = nextFirst;
    this.itemCount = items.length;

    if (this.pendingScrollToMessage) {
      const { id, options } = this.pendingScrollToMessage;
      if (this.messageElements.has(id)) {
        this.scrollToMessage(id, options);
        return;
      }
    }

    // Handle new scrollAnchor item
    if (!hasMultipleNewScrollAnchors(items, prevCount)) {
      const newAnchor =
        getNewScrollAnchor(items, prevCount) ??
        getUnanchoredScrollAnchor(items, this.handledScrollAnchors);
      if (newAnchor) {
        this.handledScrollAnchors.add(newAnchor);
        this.streamingTurnEl = newAnchor;
        this.mode = 'anchored-to-message';
        this.reanchorToMessage(newAnchor);
        return;
      }
    }

    this.handleContentOrViewportChange();
  }

  private handleContentOrViewportChange(): void {
    if (!this.viewportEl || !this.contentEl) return;

    if (this.prependRestore) {
      const { element, viewportTop } = this.prependRestore;
      this.prependRestore = null;
      const newTop = getElementTop(element, this.viewportEl) - viewportTop;
      this.scrollToPosition(newTop, { behavior: 'auto' });
      this.commitScrollState();
      return;
    }

    if (this.mode === 'anchored-to-message' && this.streamingTurnEl) {
      this.drainReleasedSpacer();
    } else if (this.mode === 'following-bottom' && this.autoScroll()) {
      this.setTailSpacerHeight(0);
      this.scrollToPosition(getMaxScrollTop(this.viewportEl), { behavior: 'auto' });
    }

    this.scheduleStateCommit();
    this.scheduleVisibilitySync();
  }

  private reanchorToMessage(anchor: HTMLElement): void {
    if (!this.viewportEl || !this.contentEl) return;

    const targetTop = Math.max(
      0,
      getElementScrollTop({
        align: 'start',
        element: anchor,
        scrollMargin: this.scrollMargin() + this.scrollPreviousItemPeek(),
        spacer: this.spacerEl,
        viewport: this.viewportEl,
      }),
    );

    const neededSpacer = getTailSpacerHeight({
      content: this.contentEl,
      scrollTop: targetTop,
      spacer: this.spacerEl,
      viewport: this.viewportEl,
    });

    this.setTailSpacerHeight(neededSpacer);
    this.scrollToPosition(targetTop, { behavior: 'smooth', autoscrolling: true });
  }

  private drainReleasedSpacer(): void {
    if (!this.viewportEl || !this.contentEl || this.spacerHeight <= 0) return;

    const needed = getTailSpacerHeight({
      content: this.contentEl,
      scrollTop: this.viewportEl.scrollTop,
      spacer: this.spacerEl,
      viewport: this.viewportEl,
    });

    this.setTailSpacerHeight(needed);
    if (needed <= 0 && this.autoScroll()) {
      this.mode = 'following-bottom';
    }
  }

  private handleViewportScroll(): void {
    if (!this.viewportEl) return;

    const currentTop = this.viewportEl.scrollTop;
    const scrolledUp = currentTop < this.lastScrollTop - SCROLL_POSITION_EPSILON;
    this.lastScrollTop = currentTop;

    const nextScrollable = getMessageScrollerScrollable({
      content: this.contentEl,
      scrollEdgeThreshold: this.scrollEdgeThreshold(),
      spacer: this.spacerEl,
      viewport: this.viewportEl,
    });

    if (this.mode === 'settling-jump') {
      if (!nextScrollable.end && this.autoScroll()) {
        this.mode = 'following-bottom';
      }
    } else if (scrolledUp) {
      this.mode = 'free-scrolling';
    } else if (!nextScrollable.end && this.autoScroll() && this.mode === 'free-scrolling') {
      this.mode = 'following-bottom';
    }

    this.scheduleStateCommit();
    this.scheduleVisibilitySync();
  }

  private releaseAutoFollowOnUserIntent(): void {
    if (this.mode === 'following-bottom' || this.mode === 'anchored-to-message' || this.mode === 'settling-jump') {
      this.mode = 'free-scrolling';
      this.setAutoScrollingState(false);
    }
  }

  private scrollToPosition(
    scrollTop: number,
    { behavior = 'auto', autoscrolling = false }: { behavior?: ScrollBehavior; autoscrolling?: boolean } = {},
  ): void {
    if (!this.viewportEl) return;
    const nextTop = Math.max(0, scrollTop);

    if (Math.abs(this.viewportEl.scrollTop - nextTop) <= SCROLL_POSITION_EPSILON) {
      return;
    }

    if (autoscrolling) {
      this.setAutoScrollingState(true);
    }

    const resolvedBehavior = this.resolveBehavior(behavior);
    if (typeof this.viewportEl.scrollTo === 'function') {
      this.viewportEl.scrollTo({ top: nextTop, behavior: resolvedBehavior });
    } else {
      this.viewportEl.scrollTop = nextTop;
    }

    this.lastScrollTop = nextTop;
    this.scheduleStateCommit();
  }

  private setAutoScrollingState(active: boolean): void {
    if (this.autoscrollingTimerId !== null) {
      clearTimeout(this.autoscrollingTimerId);
      this.autoscrollingTimerId = null;
    }

    if (this.isAutoScrolling() !== active) {
      this.isAutoScrolling.set(active);
    }

    if (active && this.isBrowser) {
      this.autoscrollingTimerId = setTimeout(() => {
        this.autoscrollingTimerId = null;
        this.isAutoScrolling.set(false);
        if (this.mode === 'settling-jump') {
          this.mode = this.autoScroll() && !this.scrollable().end ? 'following-bottom' : 'free-scrolling';
        }
        this.commitScrollState();
      }, AUTOSCROLLING_CLEAR_DELAY);
    }
  }

  private resolveBehavior(behavior?: ScrollBehavior): ScrollBehavior {
    if (
      this.isBrowser &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    ) {
      return 'auto';
    }
    return behavior ?? 'auto';
  }

  private scheduleStateCommit(): void {
    if (!this.isBrowser || this.stateRafId !== null) return;
    let executed = false;
    const id = requestAnimationFrame(() => {
      executed = true;
      this.stateRafId = null;
      this.commitScrollState();
    });
    if (!executed) {
      this.stateRafId = id;
    }
  }

  private commitScrollState(): void {
    const next = getMessageScrollerScrollable({
      content: this.contentEl,
      scrollEdgeThreshold: this.scrollEdgeThreshold(),
      spacer: this.spacerEl,
      viewport: this.viewportEl,
    });

    const prev = this.scrollable();
    if (prev.start !== next.start || prev.end !== next.end) {
      this.scrollable.set(next);
    }
    this.syncScrollableAttributes();
  }

  private syncScrollableAttributes(): void {
    if (!this.rootEl) return;
    const val = this.dataScrollable();
    if (val) {
      this.rootEl.setAttribute('data-scrollable', val);
    } else {
      this.rootEl.removeAttribute('data-scrollable');
    }
  }

  private scheduleVisibilitySync(): void {
    if (!this.isBrowser || this.visibilityRafId !== null) return;
    let executed = false;
    const id = requestAnimationFrame(() => {
      executed = true;
      this.visibilityRafId = null;
      const next = getMessageScrollerVisibilityState({
        content: this.contentEl,
        scrollMargin: this.scrollMargin(),
        scrollPreviousItemPeek: this.scrollPreviousItemPeek(),
        spacer: this.spacerEl,
        viewport: this.viewportEl,
        visibleMessageIds: this.visibleMessageIds,
      });
      this.visibility.set(next);
    });
    if (!executed) {
      this.visibilityRafId = id;
    }
  }

  private teardown(): void {
    this.destroyed = true;
    this.viewportCleanup?.();
    this.resizeObserver?.disconnect();
    this.mutationObserver?.disconnect();
    this.intersectionObserver?.disconnect();
    if (this.stateRafId !== null) cancelAnimationFrame(this.stateRafId);
    if (this.visibilityRafId !== null) cancelAnimationFrame(this.visibilityRafId);
    if (this.scrollRafId !== null) cancelAnimationFrame(this.scrollRafId);
    if (this.autoscrollingTimerId !== null) clearTimeout(this.autoscrollingTimerId);
  }
}
