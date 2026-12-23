import {
  Component,
  computed,
  contentChildren,
  Directive,
  effect,
  inject,
  input,
  model,
  type OnDestroy,
  signal,
} from '@angular/core';
import { RouterLink } from '@angular/router';
import { LucideArrowLeft, LucideArrowRight } from '@lucide/angular';
import { isSafeUrl, parseInternalRoute } from '../../../services/ai-markdown.service';
import { cn } from '../../../lib/utils/cn';
import { badgeVariants } from '../badge';
import {
  type CarouselOrientation,
  LK_CAROUSEL_CONTEXT,
  LkCarouselContent,
  type LkCarouselContext,
  LkCarouselItem,
} from '../carousel';
import {
  LK_HOVER_CARD_CONTEXT,
  LkHoverCardContent,
  type LkHoverCardContext,
  LkHoverCardTrigger,
} from '../hover-card';

@Directive({
  selector: 'lk-inline-citation, [lkInlineCitation]',
  host: {
    'data-slot': 'inline-citation',
    '[class]': 'hostClass()',
  },
})
export class LkInlineCitation {
  readonly class = input<string>('');
  protected readonly hostClass = computed(() =>
    cn('group inline items-center gap-1', this.class()),
  );
}

@Directive({
  selector: 'lk-inline-citation-text, [lkInlineCitationText]',
  host: {
    'data-slot': 'inline-citation-text',
    '[class]': 'hostClass()',
  },
})
export class LkInlineCitationText {
  readonly class = input<string>('');
  protected readonly hostClass = computed(() =>
    cn('transition-colors group-hover:bg-accent rounded-xs px-0.5', this.class()),
  );
}

@Component({
  selector: 'lk-inline-citation-card',
  providers: [
    {
      provide: LK_HOVER_CARD_CONTEXT,
      useFactory: () => inject(LkInlineCitationCard).context,
    },
  ],
  host: {
    'data-slot': 'inline-citation-card',
    class: 'inline-block',
  },
  template: `<ng-content />`,
})
export class LkInlineCitationCard implements OnDestroy {
  readonly open = model<boolean>(false);
  readonly openDelay = input<number>(0);
  readonly closeDelay = input<number>(250);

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
    cancelClose: () => this.clearCloseTimer(),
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

@Component({
  selector: 'button[lkInlineCitationCardTrigger], lk-inline-citation-card-trigger',
  hostDirectives: [LkHoverCardTrigger],
  host: {
    'data-slot': 'inline-citation-card-trigger',
    type: 'button',
    '[class]': 'hostClass()',
  },
  template: `<ng-content>{{ label() }}</ng-content>`,
})
export class LkInlineCitationCardTrigger {
  readonly sources = input<readonly string[]>([]);
  readonly class = input<string>('');

  protected readonly label = computed(() => {
    const list = this.sources();
    if (!list.length) return 'unknown';
    let host = list[0];
    try {
      host = new URL(list[0]).hostname.replace(/^www\./, '');
    } catch {
      host = list[0];
    }
    return list.length > 1 ? `${host} +${list.length - 1}` : host;
  });

  protected readonly hostClass = computed(() =>
    cn(
      badgeVariants({ variant: 'secondary' }),
      'ml-1 cursor-pointer rounded-full px-1.5 py-0 text-[11px] font-normal hover:bg-secondary/80',
      this.class(),
    ),
  );
}

@Component({
  selector: 'lk-inline-citation-card-body',
  imports: [LkHoverCardContent],
  template: `
    <lk-hover-card-content [class]="bodyClass()" side="top" align="start">
      <ng-content />
    </lk-hover-card-content>
  `,
})
export class LkInlineCitationCardBody {
  readonly class = input<string>('');
  protected readonly bodyClass = computed(() =>
    cn('relative w-96 max-w-[calc(100vw-2rem)] overflow-hidden p-0', this.class()),
  );
}

@Component({
  selector: 'lk-inline-citation-carousel',
  providers: [
    {
      provide: LK_CAROUSEL_CONTEXT,
      useFactory: () => inject(LkInlineCitationCarousel).context,
    },
  ],
  host: {
    'data-slot': 'inline-citation-carousel',
    role: 'region',
    'aria-roledescription': 'carousel',
    'aria-label': 'Citation sources',
    '[class]': 'hostClass()',
  },
  template: `<ng-content />`,
})
export class LkInlineCitationCarousel {
  readonly orientation = input<CarouselOrientation>('horizontal');
  readonly loop = input<boolean>(false);
  readonly class = input<string>('');

  readonly selectedIndex = signal(0);
  private readonly items = contentChildren(LkCarouselItem, { descendants: true });
  private trackEl: HTMLElement | null = null;

  readonly slideCount = computed(() => this.items().length);
  readonly canScrollPrev = computed(
    () => this.slideCount() > 1 && (this.loop() || this.selectedIndex() > 0),
  );
  readonly canScrollNext = computed(
    () => this.slideCount() > 1 && (this.loop() || this.selectedIndex() < this.slideCount() - 1),
  );

  protected readonly hostClass = computed(() => cn('relative block w-full', this.class()));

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
      const step = this.trackEl.clientWidth || 0;
      this.trackEl.scrollTo({ left: clamped * step });
    }
  }

  syncFromScroll(): void {
    const el = this.trackEl;
    if (!el) return;
    const count = this.slideCount();
    if (count <= 1) return;
    const width = el.clientWidth;
    if (width > 0) {
      const idx = Math.round(el.scrollLeft / width);
      this.selectedIndex.set(Math.max(0, Math.min(idx, count - 1)));
    }
  }
}

@Directive({
  selector: 'lk-inline-citation-carousel-header, [lkInlineCitationCarouselHeader]',
  host: {
    'data-slot': 'inline-citation-carousel-header',
    '[class]': 'hostClass()',
  },
})
export class LkInlineCitationCarouselHeader {
  readonly class = input<string>('');
  protected readonly hostClass = computed(() =>
    cn('flex items-center justify-between gap-2 rounded-t-md bg-secondary p-2', this.class()),
  );
}

@Component({
  selector: 'button[lkInlineCitationCarouselPrev], lk-inline-citation-carousel-prev',
  imports: [LucideArrowLeft],
  host: {
    'data-slot': 'inline-citation-carousel-prev',
    type: 'button',
    'aria-label': 'Previous citation',
    '[attr.aria-disabled]': '!ctx.canScrollPrev() ? "true" : null',
    '[class]': 'hostClass()',
    '(click)': 'onPrev()',
  },
  template: `<svg lucideArrowLeft [size]="16" class="inline-flex size-4 items-center justify-center text-muted-foreground" aria-hidden="true" />`,
})
export class LkInlineCitationCarouselPrev {
  protected readonly ctx = inject(LK_CAROUSEL_CONTEXT);
  readonly class = input<string>('');
  protected readonly hostClass = computed(() =>
    cn(
      'inline-flex size-6 items-center justify-center rounded-sm hover:bg-accent aria-disabled:pointer-events-none aria-disabled:opacity-40',
      this.class(),
    ),
  );

  protected onPrev(): void {
    if (this.ctx.canScrollPrev()) {
      this.ctx.scrollPrev();
    }
  }
}

@Component({
  selector: 'button[lkInlineCitationCarouselNext], lk-inline-citation-carousel-next',
  imports: [LucideArrowRight],
  host: {
    'data-slot': 'inline-citation-carousel-next',
    type: 'button',
    'aria-label': 'Next citation',
    '[attr.aria-disabled]': '!ctx.canScrollNext() ? "true" : null',
    '[class]': 'hostClass()',
    '(click)': 'onNext()',
  },
  template: `<svg lucideArrowRight [size]="16" class="inline-flex size-4 items-center justify-center text-muted-foreground" aria-hidden="true" />`,
})
export class LkInlineCitationCarouselNext {
  protected readonly ctx = inject(LK_CAROUSEL_CONTEXT);
  readonly class = input<string>('');
  protected readonly hostClass = computed(() =>
    cn(
      'inline-flex size-6 items-center justify-center rounded-sm hover:bg-accent aria-disabled:pointer-events-none aria-disabled:opacity-40',
      this.class(),
    ),
  );

  protected onNext(): void {
    if (this.ctx.canScrollNext()) {
      this.ctx.scrollNext();
    }
  }
}

@Component({
  selector: 'lk-inline-citation-carousel-index',
  host: {
    'data-slot': 'inline-citation-carousel-index',
    '[class]': 'hostClass()',
  },
  template: `<ng-content>{{ displayIndex() }}</ng-content>`,
})
export class LkInlineCitationCarouselIndex {
  protected readonly ctx = inject(LK_CAROUSEL_CONTEXT);
  readonly class = input<string>('');
  protected readonly hostClass = computed(() =>
    cn('flex flex-1 items-center justify-end px-2 py-0.5 text-xs text-muted-foreground tabular-nums', this.class()),
  );
  protected readonly displayIndex = computed(() => {
    const total = this.ctx.slideCount();
    const cur = this.ctx.selectedIndex() + 1;
    return total > 0 ? `${cur}/${total}` : '0/0';
  });
}

@Component({
  selector: 'lk-inline-citation-carousel-content',
  imports: [LkCarouselContent],
  host: {
    class: 'block',
  },
  template: `
    <lk-carousel-content class="ml-0">
      <ng-content />
    </lk-carousel-content>
  `,
})
export class LkInlineCitationCarouselContent {}

@Directive({
  selector: 'lk-inline-citation-carousel-item, [lkInlineCitationCarouselItem]',
  hostDirectives: [LkCarouselItem],
  host: {
    'data-slot': 'inline-citation-carousel-item',
    '[class]': 'hostClass()',
  },
})
export class LkInlineCitationCarouselItem {
  readonly class = input<string>('');
  protected readonly hostClass = computed(() =>
    cn('block w-full min-w-0 shrink-0 grow-0 basis-full snap-start space-y-2 p-4', this.class()),
  );
}

@Component({
  selector: 'lk-inline-citation-source',
  imports: [RouterLink],
  host: {
    'data-slot': 'inline-citation-source',
    '[class]': 'hostClass()',
  },
  template: `
    @if (title()) {
      <h4 class="truncate text-sm font-medium leading-tight text-foreground">{{ title() }}</h4>
    }
    @if (internalRoute(); as nav) {
      <a
        [routerLink]="nav.path"
        [queryParams]="nav.queryParams"
        [fragment]="nav.fragment"
        class="block truncate text-xs text-primary underline decoration-border underline-offset-2 hover:text-primary/80"
      >
        Open in Knowledge Base
      </a>
    } @else if (externalUrl(); as link) {
      <a
        [href]="link"
        target="_blank"
        rel="noopener noreferrer"
        class="block truncate text-xs text-muted-foreground underline decoration-border underline-offset-2 hover:text-primary"
      >
        {{ link }}
      </a>
    }
    @if (description()) {
      <p class="line-clamp-3 text-xs leading-relaxed text-muted-foreground">{{ description() }}</p>
    }
    <ng-content />
  `,
})
export class LkInlineCitationSource {
  readonly title = input<string>('');
  readonly url = input<string>('');
  readonly description = input<string>('');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() => cn('block space-y-1', this.class()));
  protected readonly internalRoute = computed(() => parseInternalRoute(this.url()));
  protected readonly externalUrl = computed(() => {
    const u = this.url().trim();
    if (!u || !isSafeUrl(u) || u.startsWith('/') || u.startsWith('#')) {
      return null;
    }
    return u;
  });
}

@Directive({
  selector: 'lk-inline-citation-quote, [lkInlineCitationQuote]',
  host: {
    'data-slot': 'inline-citation-quote',
    '[class]': 'hostClass()',
  },
})
export class LkInlineCitationQuote {
  readonly class = input<string>('');
  protected readonly hostClass = computed(() =>
    cn(
      'block min-w-0 max-w-full max-h-64 overflow-x-hidden overflow-y-auto wrap-anywhere border-l-2 border-muted pl-3 pr-2 text-xs leading-relaxed not-italic text-foreground/90 space-y-2 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring [&>h1]:text-xs [&>h1]:font-semibold [&>h2]:text-xs [&>h2]:font-semibold [&>h3]:text-xs [&>h3]:font-semibold [&>ol]:list-decimal [&>ol]:space-y-1 [&>ol]:pl-4 [&>p]:leading-relaxed [&>ul]:list-disc [&>ul]:space-y-1 [&>ul]:pl-4 [&>hr]:my-2.5 [&>hr]:border-border [&_strong]:font-semibold [&_strong]:text-foreground [&_code]:rounded-sm [&_code]:bg-muted [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-[11px]',
      this.class(),
    ),
  );
}
