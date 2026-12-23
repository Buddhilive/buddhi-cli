import { isPlatformBrowser } from '@angular/common';
import {
  afterNextRender,
  Component,
  computed,
  contentChildren,
  DestroyRef,
  Directive,
  effect,
  ElementRef,
  inject,
  InjectionToken,
  input,
  PLATFORM_ID,
  signal,
} from '@angular/core';
import { LucideArrowLeft, LucideArrowRight } from '@lucide/angular';
import { cn } from '../../../lib/utils/cn';

export type CarouselOrientation = 'horizontal' | 'vertical';

export interface LkCarouselContext {
  orientation: () => CarouselOrientation;
  loop: () => boolean;
  selectedIndex: () => number;
  slideCount: () => number;
  canScrollPrev: () => boolean;
  canScrollNext: () => boolean;
  scrollPrev: () => void;
  scrollNext: () => void;
  scrollTo: (index: number) => void;
  registerTrack: (el: HTMLElement) => void;
  syncFromScroll: () => void;
  indexOfItem: (item: LkCarouselItem) => number;
}

export const LK_CAROUSEL_CONTEXT = new InjectionToken<LkCarouselContext>('LK_CAROUSEL_CONTEXT');

@Directive({
  selector: 'lk-carousel-item, [lkCarouselItem]',
  host: {
    'data-slot': 'carousel-item',
    role: 'group',
    'aria-roledescription': 'slide',
    '[attr.aria-label]': 'slideAriaLabel()',
    '[attr.inert]': "isInert() ? '' : null",
    '[class]': 'hostClass()',
  },
})
export class LkCarouselItem {
  protected readonly ctx = inject(LK_CAROUSEL_CONTEXT);
  readonly class = input<string>('');

  protected readonly slideIndex = computed(() => this.ctx.indexOfItem(this));

  protected readonly slideAriaLabel = computed(() => {
    const idx = this.slideIndex();
    const total = this.ctx.slideCount();
    return idx >= 0 ? `${idx + 1} of ${total}` : undefined;
  });

  protected readonly isInert = computed(() => {
    const idx = this.slideIndex();
    return idx >= 0 && idx !== this.ctx.selectedIndex();
  });

  protected readonly hostClass = computed(() =>
    cn(
      'min-w-0 shrink-0 grow-0 basis-full snap-start',
      this.ctx.orientation() === 'horizontal' ? 'pl-4' : 'pt-4',
      this.class(),
    ),
  );
}

@Component({
  selector: 'lk-carousel-content',
  host: {
    'data-slot': 'carousel-content-wrapper',
    class: 'block overflow-hidden',
  },
  template: `
    <div
      #track
      data-slot="carousel-content"
      [class]="trackClass()"
      (scroll)="ctx.syncFromScroll()"
    >
      <ng-content />
    </div>
  `,
})
export class LkCarouselContent {
  protected readonly ctx = inject(LK_CAROUSEL_CONTEXT);
  private readonly platformId = inject(PLATFORM_ID);
  private readonly destroyRef = inject(DestroyRef);
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);

  readonly class = input<string>('');

  protected readonly trackClass = computed(() =>
    cn(
      'flex [scrollbar-width:none] [&::-webkit-scrollbar]:hidden',
      this.ctx.orientation() === 'horizontal'
        ? '-ml-4 flex-row overflow-x-auto snap-x snap-mandatory'
        : '-mt-4 flex-col overflow-y-auto snap-y snap-mandatory',
      'scroll-smooth motion-reduce:scroll-auto',
      this.class(),
    ),
  );

  constructor() {
    afterNextRender(() => {
      const trackEl = this.el.nativeElement.querySelector(
        '[data-slot="carousel-content"]',
      ) as HTMLElement | null;
      if (!trackEl) return;
      this.ctx.registerTrack(trackEl);

      if (isPlatformBrowser(this.platformId) && typeof ResizeObserver !== 'undefined') {
        const ro = new ResizeObserver(() => this.ctx.syncFromScroll());
        ro.observe(trackEl);
        this.destroyRef.onDestroy(() => ro.disconnect());
      }
    });
  }
}

@Component({
  selector: 'button[lkCarouselPrevious]',
  imports: [LucideArrowLeft],
  host: {
    'data-slot': 'carousel-previous',
    type: 'button',
    'aria-label': 'Previous slide',
    '[disabled]': '!ctx.canScrollPrev()',
    '[class]': 'hostClass()',
    '(click)': 'ctx.scrollPrev()',
  },
  template: `
    <svg lucideArrowLeft class="size-4" aria-hidden="true" />
    <span class="sr-only">Previous slide</span>
  `,
})
export class LkCarouselPrevious {
  protected readonly ctx = inject(LK_CAROUSEL_CONTEXT);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'inline-flex size-8 items-center justify-center rounded-full border border-input bg-background text-foreground shadow-xs transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:pointer-events-none disabled:opacity-50',
      this.ctx.orientation() === 'horizontal'
        ? 'absolute top-1/2 -left-12 -translate-y-1/2'
        : 'absolute -top-12 left-1/2 -translate-x-1/2 rotate-90',
      this.class(),
    ),
  );
}

@Component({
  selector: 'button[lkCarouselNext]',
  imports: [LucideArrowRight],
  host: {
    'data-slot': 'carousel-next',
    type: 'button',
    'aria-label': 'Next slide',
    '[disabled]': '!ctx.canScrollNext()',
    '[class]': 'hostClass()',
    '(click)': 'ctx.scrollNext()',
  },
  template: `
    <svg lucideArrowRight class="size-4" aria-hidden="true" />
    <span class="sr-only">Next slide</span>
  `,
})
export class LkCarouselNext {
  protected readonly ctx = inject(LK_CAROUSEL_CONTEXT);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'inline-flex size-8 items-center justify-center rounded-full border border-input bg-background text-foreground shadow-xs transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:pointer-events-none disabled:opacity-50',
      this.ctx.orientation() === 'horizontal'
        ? 'absolute top-1/2 -right-12 -translate-y-1/2'
        : 'absolute -bottom-12 left-1/2 -translate-x-1/2 rotate-90',
      this.class(),
    ),
  );
}

@Component({
  selector: 'lk-carousel-dots',
  host: {
    'data-slot': 'carousel-dots',
    '[class]': 'hostClass()',
  },
  template: `
    @for (idx of indices(); track idx) {
      <button
        type="button"
        [attr.aria-label]="'Go to slide ' + (idx + 1)"
        [attr.aria-current]="idx === ctx.selectedIndex() ? 'true' : null"
        class="inline-flex size-6 items-center justify-center rounded-full focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        (click)="ctx.scrollTo(idx)"
      >
        <span [class]="dotClass(idx)" aria-hidden="true"></span>
      </button>
    }
  `,
})
export class LkCarouselDots {
  protected readonly ctx = inject(LK_CAROUSEL_CONTEXT);
  readonly class = input<string>('');

  protected readonly indices = computed(() =>
    Array.from({ length: this.ctx.slideCount() }, (_, i) => i),
  );

  protected readonly hostClass = computed(() =>
    cn('mt-3 flex items-center justify-center gap-1', this.class()),
  );

  protected dotClass(idx: number): string {
    const active = idx === this.ctx.selectedIndex();
    return cn(
      'block size-2.5 rounded-full transition-colors',
      active ? 'bg-primary' : 'bg-muted-foreground/30 hover:bg-muted-foreground/50',
    );
  }
}

@Component({
  selector: 'lk-carousel',
  providers: [
    {
      provide: LK_CAROUSEL_CONTEXT,
      useFactory: () => inject(LkCarousel).context,
    },
  ],
  host: {
    'data-slot': 'carousel',
    role: 'region',
    'aria-roledescription': 'carousel',
    '[attr.aria-label]': 'ariaLabel()',
    '[class]': 'hostClass()',
    '(keydown)': 'onKeydown($event)',
  },
  template: `<ng-content />`,
})
export class LkCarousel {
  readonly orientation = input<CarouselOrientation>('horizontal');
  readonly loop = input<boolean>(false);
  readonly ariaLabel = input<string>('Carousel');
  readonly class = input<string>('');

  readonly selectedIndex = signal(0);
  private readonly items = contentChildren(LkCarouselItem, { descendants: true });
  private trackEl: HTMLElement | null = null;

  readonly slideCount = computed(() => this.items().length);
  readonly canScrollPrev = computed(() => {
    if (this.slideCount() <= 1) return false;
    return this.loop() || this.selectedIndex() > 0;
  });
  readonly canScrollNext = computed(() => {
    if (this.slideCount() <= 1) return false;
    return this.loop() || this.selectedIndex() < this.slideCount() - 1;
  });

  protected readonly hostClass = computed(() => cn('relative block', this.class()));

  readonly context: LkCarouselContext = {
    orientation: this.orientation,
    loop: this.loop,
    selectedIndex: this.selectedIndex,
    slideCount: this.slideCount,
    canScrollPrev: this.canScrollPrev,
    canScrollNext: this.canScrollNext,
    scrollPrev: () => this.scrollPrev(),
    scrollNext: () => this.scrollNext(),
    scrollTo: (index: number) => this.scrollTo(index),
    registerTrack: (el: HTMLElement) => {
      this.trackEl = el;
      this.syncFromScroll();
    },
    syncFromScroll: () => this.syncFromScroll(),
    indexOfItem: (item: LkCarouselItem) => this.items().indexOf(item),
  };

  constructor() {
    effect(() => {
      const count = this.slideCount();
      if (count > 0 && this.selectedIndex() >= count) {
        this.selectedIndex.set(count - 1);
      }
    });
  }

  scrollPrev(): void {
    const count = this.slideCount();
    if (count <= 1) return;
    const prev = this.selectedIndex() - 1;
    if (prev < 0) {
      if (this.loop()) this.scrollTo(count - 1);
    } else {
      this.scrollTo(prev);
    }
  }

  scrollNext(): void {
    const count = this.slideCount();
    if (count <= 1) return;
    const next = this.selectedIndex() + 1;
    if (next >= count) {
      if (this.loop()) this.scrollTo(0);
    } else {
      this.scrollTo(next);
    }
  }

  scrollTo(index: number): void {
    const count = this.slideCount();
    if (count === 0) return;
    const clamped = Math.max(0, Math.min(index, count - 1));
    this.selectedIndex.set(clamped);

    if (this.trackEl && typeof this.trackEl.scrollTo === 'function') {
      if (this.orientation() === 'horizontal') {
        const step = this.trackEl.clientWidth || 0;
        this.trackEl.scrollTo({ left: clamped * step });
      } else {
        const step = this.trackEl.clientHeight || 0;
        this.trackEl.scrollTo({ top: clamped * step });
      }
    }
  }

  syncFromScroll(): void {
    const el = this.trackEl;
    if (!el) return;
    const count = this.slideCount();
    if (count <= 1) return;

    if (this.orientation() === 'horizontal') {
      const width = el.clientWidth;
      if (width > 0) {
        const idx = Math.round(el.scrollLeft / width);
        this.selectedIndex.set(Math.max(0, Math.min(idx, count - 1)));
      }
    } else {
      const height = el.clientHeight;
      if (height > 0) {
        const idx = Math.round(el.scrollTop / height);
        this.selectedIndex.set(Math.max(0, Math.min(idx, count - 1)));
      }
    }
  }

  protected onKeydown(event: KeyboardEvent): void {
    if (this.orientation() === 'horizontal') {
      if (event.key === 'ArrowLeft') {
        event.preventDefault();
        this.scrollPrev();
      } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        this.scrollNext();
      }
    } else {
      if (event.key === 'ArrowUp') {
        event.preventDefault();
        this.scrollPrev();
      } else if (event.key === 'ArrowDown') {
        event.preventDefault();
        this.scrollNext();
      }
    }
  }
}
