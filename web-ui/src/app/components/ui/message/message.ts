import {
  booleanAttribute,
  Component,
  type ComponentRef,
  computed,
  contentChildren,
  DestroyRef,
  Directive,
  effect,
  ElementRef,
  EnvironmentInjector,
  inject,
  InjectionToken,
  input,
  model,
  signal,
  ViewContainerRef,
} from '@angular/core';
import { LucideChevronLeft, LucideChevronRight } from '@lucide/angular';
import { DomSanitizer, type SafeHtml } from '@angular/platform-browser';
import { AiMarkdownService } from '../../../services/ai-markdown.service';
import { ThemeService } from '../../../services/theme.service';
import { cn } from '../../../lib/utils/cn';
import { buttonVariants, type ButtonSize, type ButtonVariant } from '../button';
import {
  LkInlineCitation,
  LkInlineCitationCard,
  LkInlineCitationCardBody,
  LkInlineCitationCardTrigger,
  LkInlineCitationCarousel,
  LkInlineCitationCarouselContent,
  LkInlineCitationCarouselHeader,
  LkInlineCitationCarouselIndex,
  LkInlineCitationCarouselItem,
  LkInlineCitationCarouselNext,
  LkInlineCitationCarouselPrev,
  LkInlineCitationQuote,
  LkInlineCitationSource,
} from '../inline-citation';

export type MessageAlign = 'start' | 'end';

/**
 * Vertical stack of chat messages.
 */
@Directive({
  selector: 'lk-message-group, [lkMessageGroup]',
  host: {
    'data-slot': 'message-group',
    '[class]': 'hostClass()',
  },
})
export class LkMessageGroup {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('flex min-w-0 flex-col gap-2', this.class()),
  );
}

/**
 * Individual conversation turn supporting `start` (incoming) and `end` (outgoing) alignment.
 */
@Directive({
  selector: 'lk-message, [lkMessage]',
  host: {
    'data-slot': 'message',
    '[attr.data-align]': 'align()',
    '[class]': 'hostClass()',
  },
})
export class LkMessage {
  readonly align = input<MessageAlign>('start');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'group/message relative flex w-full min-w-0 gap-2 text-sm data-[align=end]:flex-row-reverse',
      this.class(),
    ),
  );
}

/**
 * Avatar slot anchored to the bottom edge of a message, shifting up when a footer is present.
 */
@Directive({
  selector: 'lk-message-avatar, [lkMessageAvatar]',
  host: {
    'data-slot': 'message-avatar',
    '[class]': 'hostClass()',
  },
})
export class LkMessageAvatar {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'flex w-fit min-w-8 shrink-0 items-center justify-center self-end overflow-hidden rounded-full bg-muted group-has-data-[slot=message-footer]/message:-translate-y-8',
      this.class(),
    ),
  );
}

/**
 * Content column inside a message holding headers, bubbles, attachments, and footers.
 */
@Directive({
  selector: 'lk-message-content, [lkMessageContent]',
  host: {
    'data-slot': 'message-content',
    '[class]': 'hostClass()',
  },
})
export class LkMessageContent {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'flex w-full min-w-0 flex-col gap-2.5 wrap-break-word group-data-[align=end]/message:*:data-slot:self-end',
      this.class(),
    ),
  );
}

/**
 * Metadata header row (sender name, model badge) aligned with message bubbles.
 */
@Directive({
  selector: 'lk-message-header, [lkMessageHeader]',
  host: {
    'data-slot': 'message-header',
    '[class]': 'hostClass()',
  },
})
export class LkMessageHeader {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'flex max-w-full min-w-0 items-center px-3 text-xs font-medium text-muted-foreground group-has-data-[variant=ghost]/message:px-0',
      this.class(),
    ),
  );
}

/**
 * Metadata footer row (timestamps, delivery status, actions) aligned with message bubbles.
 */
@Directive({
  selector: 'lk-message-footer, [lkMessageFooter]',
  host: {
    'data-slot': 'message-footer',
    '[class]': 'hostClass()',
  },
})
export class LkMessageFooter {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'flex max-w-full min-w-0 items-center px-3 text-xs font-medium text-muted-foreground group-has-data-[variant=ghost]/message:px-0 group-data-[align=end]/message:justify-end',
      this.class(),
    ),
  );
}

export interface MessageCitationSource {
  readonly title: string;
  readonly href: string;
  readonly documentId?: string;
  readonly citationIndex?: number;
  readonly sectionTitle?: string;
  readonly pageNumber?: number;
  readonly snippet?: string;
}

const CITATION_SKIP_ANCESTORS = new Set([
  'A',
  'CODE',
  'PRE',
  'SCRIPT',
  'STYLE',
  'TEXTAREA',
]);

const CITATION_GROUP_RE = /\[(\d+(?:\s*,\s*\d+)*)\](?:\s*\[(\d+(?:\s*,\s*\d+)*)\])*/g;

function resolveSourcesByIndices(
  indices: readonly number[],
  sources: readonly MessageCitationSource[],
): MessageCitationSource[] {
  if (!sources.length) return [];
  const hasExplicitIndices = sources.some((s) => s.citationIndex != null);
  const byIndex = new Map<number, MessageCitationSource>();
  for (const source of sources) {
    if (source.citationIndex != null) {
      byIndex.set(source.citationIndex, source);
    }
  }

  const resolved: MessageCitationSource[] = [];
  const seen = new Set<number>();
  for (const idx of indices) {
    if (seen.has(idx)) continue;
    const match = byIndex.get(idx) ?? (!hasExplicitIndices ? sources[idx - 1] : undefined);
    if (match) {
      seen.add(idx);
      resolved.push(match);
    }
  }
  return resolved;
}

function injectCitationSlots(
  html: string,
  sources: readonly MessageCitationSource[],
): string {
  if (!html || !sources.length || typeof DOMParser === 'undefined') {
    return html;
  }

  const parsed = new DOMParser().parseFromString(html, 'text/html');
  const walker = parsed.createTreeWalker(parsed.body, NodeFilter.SHOW_TEXT);
  const textNodes: Text[] = [];
  let current = walker.nextNode();
  while (current) {
    textNodes.push(current as Text);
    current = walker.nextNode();
  }

  for (const textNode of textNodes) {
    const value = textNode.nodeValue ?? '';
    if (!value.includes('[')) continue;

    let ancestor: Node | null = textNode.parentElement;
    let shouldSkip = false;
    while (ancestor && ancestor !== parsed.body) {
      if (ancestor instanceof Element && CITATION_SKIP_ANCESTORS.has(ancestor.tagName)) {
        shouldSkip = true;
        break;
      }
      ancestor = ancestor.parentNode;
    }
    if (shouldSkip) continue;

    CITATION_GROUP_RE.lastIndex = 0;
    let match = CITATION_GROUP_RE.exec(value);
    if (!match) continue;

    const fragment = parsed.createDocumentFragment();
    let lastIndex = 0;
    let replacedAny = false;

    while (match) {
      const matchStart = match.index;
      const matchText = match[0];
      const rawIndices = Array.from(matchText.matchAll(/\d+/g)).map((m) =>
        Number.parseInt(m[0], 10),
      );
      const resolved = resolveSourcesByIndices(rawIndices, sources);

      if (matchStart > lastIndex) {
        fragment.appendChild(parsed.createTextNode(value.slice(lastIndex, matchStart)));
      }

      if (resolved.length > 0) {
        replacedAny = true;
        const slot = parsed.createElement('span');
        slot.setAttribute(
          'data-lk-citation-indices',
          rawIndices
            .filter((idx, i, arr) => arr.indexOf(idx) === i)
            .join(','),
        );
        slot.className = 'inline align-baseline';
        fragment.appendChild(slot);
      } else {
        fragment.appendChild(parsed.createTextNode(matchText));
      }

      lastIndex = matchStart + matchText.length;
      match = CITATION_GROUP_RE.exec(value);
    }

    if (!replacedAny) continue;
    if (lastIndex < value.length) {
      fragment.appendChild(parsed.createTextNode(value.slice(lastIndex)));
    }
    textNode.replaceWith(fragment);
  }

  return parsed.body.innerHTML;
}

const CITATION_DOC_PREFIX_RE = /^\s*\[Doc:\s*[^\]]+\]\s*/i;

/**
 * Normalizes a raw RAG snippet for Markdown rendering by stripping redundant
 * `[Doc: ...]` prefixes and collapsing excessive blank lines.
 */
export function formatCitationSnippetMarkdown(snippet: string): string {
  const stripped = snippet.replace(CITATION_DOC_PREFIX_RE, '').trim();
  if (!stripped) return '';
  return stripped.replace(/\n{3,}/g, '\n\n');
}

/**
 * Resolves a clickable href/route for a citation source, falling back to
 * `/app/knowledge-base` query params for legacy `#citation-N` entries.
 */
export function resolveSourceHref(source: MessageCitationSource): string {
  const raw = source.href?.trim() ?? '';
  if (raw && !raw.startsWith('#')) {
    return raw;
  }
  const docId = source.documentId?.trim();
  const params = new URLSearchParams();
  if (docId) {
    params.set('doc', docId);
  } else if (source.title?.trim()) {
    params.set('q', source.title.trim());
  } else {
    return raw;
  }
  if (source.pageNumber != null && Number.isFinite(source.pageNumber) && source.pageNumber > 0) {
    params.set('page', String(source.pageNumber));
  }
  if (source.sectionTitle?.trim()) {
    params.set('section', source.sectionTitle.trim());
  }
  return `/app/knowledge-base?${params.toString()}`;
}

/**
 * Inline citation badge + hover/click card rendered inside assistant markdown paragraphs.
 */
@Component({
  selector: 'lk-message-inline-citation',
  imports: [
    LkInlineCitation,
    LkInlineCitationCard,
    LkInlineCitationCardBody,
    LkInlineCitationCardTrigger,
    LkInlineCitationCarousel,
    LkInlineCitationCarouselContent,
    LkInlineCitationCarouselHeader,
    LkInlineCitationCarouselIndex,
    LkInlineCitationCarouselItem,
    LkInlineCitationCarouselNext,
    LkInlineCitationCarouselPrev,
    LkInlineCitationQuote,
    LkInlineCitationSource,
  ],
  host: {
    class: 'inline align-baseline',
  },
  template: `
    <lk-inline-citation>
      <lk-inline-citation-card #citationCard>
        <button
          lkInlineCitationCardTrigger
          class="ml-0 max-w-64 truncate align-baseline leading-tight"
          [sources]="citationLabels()"
          [attr.aria-expanded]="citationCard.open()"
          aria-label="View inline citation sources"
          (click)="citationCard.open.set(!citationCard.open())"
        ></button>
        <lk-inline-citation-card-body (keydown.escape)="citationCard.open.set(false)">
          <lk-inline-citation-carousel>
            <lk-inline-citation-carousel-header>
              <button lkInlineCitationCarouselPrev></button>
              <button lkInlineCitationCarouselNext></button>
              <lk-inline-citation-carousel-index />
            </lk-inline-citation-carousel-header>
            <lk-inline-citation-carousel-content>
              @for (source of sources(); track source.href) {
                <lk-inline-citation-carousel-item>
                  <lk-inline-citation-source
                    [title]="source.title"
                    [url]="sourceHref(source)"
                    [description]="formatCitationMeta(source)"
                  />
                  @if (source.snippet) {
                    <lk-inline-citation-quote
                      tabindex="0"
                      aria-label="Citation excerpt"
                      [innerHTML]="renderSnippetHtml(source.snippet)"
                    />
                  }
                </lk-inline-citation-carousel-item>
              }
            </lk-inline-citation-carousel-content>
          </lk-inline-citation-carousel>
        </lk-inline-citation-card-body>
      </lk-inline-citation-card>
    </lk-inline-citation>
  `,
})
export class LkMessageInlineCitation {
  private readonly markdown = inject(AiMarkdownService);
  private readonly sanitizer = inject(DomSanitizer);

  readonly sources = input<readonly MessageCitationSource[]>([]);

  protected readonly citationLabels = computed(() =>
    this.sources().map((s) => (s.pageNumber ? `${s.title} (p. ${s.pageNumber})` : s.title)),
  );

  protected renderSnippetHtml(snippet: string): SafeHtml {
    const normalized = formatCitationSnippetMarkdown(snippet);
    if (!normalized) return '';
    const html = this.markdown.renderMarkdownSync(normalized, false);
    return this.sanitizer.bypassSecurityTrustHtml(html);
  }

  protected sourceHref(source: MessageCitationSource): string {
    return resolveSourceHref(source);
  }

  protected formatCitationMeta(source: MessageCitationSource): string {
    const parts: string[] = [];
    if (source.sectionTitle) parts.push(source.sectionTitle);
    if (source.pageNumber != null) parts.push(`Page ${source.pageNumber}`);
    return parts.join(' • ');
  }
}

/**
 * Streaming-resilient Markdown + Shiki response renderer for assistant messages.
 */
@Component({
  selector: 'lk-message-response',
  host: {
    'data-slot': 'message-response',
    '[class]': 'hostClass()',
  },
  template: ``,
})
export class LkMessageResponse {
  private readonly markdown = inject(AiMarkdownService);
  private readonly theme = inject(ThemeService, { optional: true });
  private readonly hostEl = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly vcr = inject(ViewContainerRef);
  private readonly envInjector = inject(EnvironmentInjector);
  private readonly destroyRef = inject(DestroyRef);

  readonly content = input<string>('');
  readonly sources = input<readonly MessageCitationSource[]>([]);
  readonly streaming = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  private renderToken = 0;
  private lastRenderedKey = '';
  private citationRefs: ComponentRef<LkMessageInlineCitation>[] = [];

  protected readonly hostClass = computed(() =>
    cn(
      'block max-w-full min-w-0 space-y-3 text-sm leading-relaxed wrap-break-word [&>h1]:text-lg [&>h1]:font-semibold [&>h2]:text-base [&>h2]:font-semibold [&>h3]:text-sm [&>h3]:font-semibold [&>ol]:list-decimal [&>ol]:pl-5 [&>p]:leading-relaxed [&>pre]:overflow-x-auto [&>pre]:rounded-lg [&>pre]:border [&>pre]:border-border [&>pre]:p-3 [&>ul]:list-disc [&>ul]:pl-5 [&_code:not(pre_code)]:rounded-sm [&_code:not(pre_code)]:bg-muted [&_code:not(pre_code)]:px-1.5 [&_code:not(pre_code)]:py-0.5 [&_code:not(pre_code)]:font-mono [&_code:not(pre_code)]:text-xs [&_a]:underline [&_a]:underline-offset-3 [&_blockquote]:border-l-2 [&_blockquote]:border-border [&_blockquote]:pl-3 [&_blockquote]:text-muted-foreground [&_table]:w-full [&_table]:border-collapse [&_td]:border [&_td]:border-border [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-border [&_th]:bg-muted/50 [&_th]:px-2 [&_th]:py-1 [&_th]:text-left',
      this.class(),
    ),
  );

  constructor() {
    this.destroyRef.onDestroy(() => this.destroyCitationRefs());

    effect(() => {
      const text = this.content();
      const isStreaming = this.streaming();
      const mode = this.theme?.resolvedMode() ?? 'light';
      const currentSources = this.sources();
      const token = ++this.renderToken;

      const syncHtml = this.markdown.renderMarkdownSync(text, isStreaming);
      this.renderHtmlWithCitations(syncHtml, currentSources);

      void this.markdown
        .renderMarkdown(text, { streaming: isStreaming, mode })
        .then((enhanced) => {
          if (token === this.renderToken) {
            this.renderHtmlWithCitations(enhanced, currentSources);
          }
        });
    });
  }

  private renderHtmlWithCitations(
    html: string,
    sources: readonly MessageCitationSource[],
  ): void {
    const htmlWithSlots = injectCitationSlots(html, sources);
    const renderKey = `${htmlWithSlots}::${sources.map((s) => `${s.citationIndex ?? ''}:${s.href}:${s.title}`).join('|')}`;
    if (renderKey === this.lastRenderedKey) {
      return;
    }
    this.lastRenderedKey = renderKey;

    this.destroyCitationRefs();
    const root = this.hostEl.nativeElement;
    root.innerHTML = htmlWithSlots;

    if (!sources.length) return;
    const slots = Array.from(
      root.querySelectorAll<HTMLElement>('[data-lk-citation-indices]'),
    );
    for (const slot of slots) {
      const raw = slot.getAttribute('data-lk-citation-indices') ?? '';
      const indices = raw
        .split(',')
        .map((v) => Number.parseInt(v, 10))
        .filter((n) => Number.isFinite(n));
      const matched = resolveSourcesByIndices(indices, sources);
      if (!matched.length) continue;

      const ref = this.vcr.createComponent(LkMessageInlineCitation, {
        environmentInjector: this.envInjector,
      });
      ref.setInput('sources', matched);
      slot.replaceWith(ref.location.nativeElement);
      ref.changeDetectorRef.detectChanges();
      this.citationRefs.push(ref);
    }
  }

  private destroyCitationRefs(): void {
    for (const ref of this.citationRefs) {
      ref.destroy();
    }
    this.citationRefs = [];
  }
}

/**
 * Horizontal row of message action buttons (copy, regenerate, feedback).
 */
@Directive({
  selector: 'lk-message-actions, [lkMessageActions]',
  host: {
    'data-slot': 'message-actions',
    role: 'group',
    'aria-label': 'Message actions',
    '[class]': 'hostClass()',
  },
})
export class LkMessageActions {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('flex items-center gap-1', this.class()),
  );
}

/**
 * Individual action button inside `LkMessageActions`.
 */
@Directive({
  selector: 'button[lkMessageAction], lk-message-action',
  host: {
    'data-slot': 'message-action',
    type: 'button',
    '[attr.aria-label]': 'label() ?? tooltip() ?? null',
    '[attr.title]': 'tooltip() ?? label() ?? null',
    '[class]': 'hostClass()',
  },
})
export class LkMessageAction {
  readonly tooltip = input<string | undefined>(undefined);
  readonly label = input<string | undefined>(undefined);
  readonly variant = input<ButtonVariant>('ghost');
  readonly size = input<ButtonSize>('icon-xs');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      buttonVariants({ variant: this.variant(), size: this.size() }),
      'text-muted-foreground hover:text-foreground',
      this.class(),
    ),
  );
}

/**
 * Persistent or hover-revealed toolbar anchoring branch navigation and message actions.
 */
@Directive({
  selector: 'lk-message-toolbar, [lkMessageToolbar]',
  host: {
    'data-slot': 'message-toolbar',
    '[class]': 'hostClass()',
  },
})
export class LkMessageToolbar {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('mt-2 flex w-full items-center justify-between gap-2', this.class()),
  );
}

export interface LkMessageBranchContext {
  readonly currentBranch: () => number;
  readonly totalBranches: () => number;
  readonly goToPrevious: () => void;
  readonly goToNext: () => void;
  readonly setTotalBranches: (count: number) => void;
}

export const LK_MESSAGE_BRANCH_CONTEXT = new InjectionToken<LkMessageBranchContext>(
  'LK_MESSAGE_BRANCH_CONTEXT',
);

/**
 * Coordinates switching between regenerated response alternatives (`1 of N`).
 */
@Component({
  selector: 'lk-message-branch',
  providers: [
    {
      provide: LK_MESSAGE_BRANCH_CONTEXT,
      useFactory: () => inject(LkMessageBranch).context,
    },
  ],
  host: {
    'data-slot': 'message-branch',
    '[class]': 'hostClass()',
  },
  template: `<ng-content />`,
})
export class LkMessageBranch {
  readonly defaultBranch = input<number>(0);
  readonly branch = model<number | undefined>(undefined);
  readonly class = input<string>('');

  private readonly totalCount = signal(0);
  private readonly internalIndex = signal(0);

  readonly currentIndex = computed(() => this.branch() ?? this.internalIndex());

  protected readonly hostClass = computed(() =>
    cn('grid w-full gap-2 [&>div]:pb-0', this.class()),
  );

  constructor() {
    effect(() => {
      if (this.branch() === undefined) {
        this.internalIndex.set(this.defaultBranch());
      }
    });
  }

  readonly context: LkMessageBranchContext = {
    currentBranch: () => this.currentIndex(),
    totalBranches: () => this.totalCount(),
    goToPrevious: () => {
      const total = this.totalCount();
      if (total <= 1) return;
      const next = (this.currentIndex() - 1 + total) % total;
      this.setBranch(next);
    },
    goToNext: () => {
      const total = this.totalCount();
      if (total <= 1) return;
      const next = (this.currentIndex() + 1) % total;
      this.setBranch(next);
    },
    setTotalBranches: (count: number) => this.totalCount.set(count),
  };

  private setBranch(next: number): void {
    this.internalIndex.set(next);
    this.branch.set(next);
  }
}

/**
 * Individual branch item slot inside `LkMessageBranchContent`.
 */
@Directive({
  selector: 'lk-message-branch-item, [lkMessageBranchItem]',
  host: {
    'data-slot': 'message-branch-item',
    '[attr.hidden]': 'isActive() ? null : ""',
    '[class.hidden]': '!isActive()',
  },
})
export class LkMessageBranchItem {
  readonly index = input.required<number>();
  private readonly ctx = inject(LK_MESSAGE_BRANCH_CONTEXT);
  protected readonly isActive = computed(() => this.ctx.currentBranch() === this.index());
}

/**
 * Container tracking branch items and syncing branch count with `LkMessageBranch`.
 */
@Component({
  selector: 'lk-message-branch-content',
  host: {
    'data-slot': 'message-branch-content',
    '[class]': 'hostClass()',
  },
  template: `<ng-content />`,
})
export class LkMessageBranchContent {
  private readonly ctx = inject(LK_MESSAGE_BRANCH_CONTEXT);
  private readonly items = contentChildren(LkMessageBranchItem);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() => cn('block w-full', this.class()));

  constructor() {
    effect(() => {
      this.ctx.setTotalBranches(this.items().length);
    });
  }
}

/**
 * Inline branch pagination controls (`< 1 of 3 >`).
 */
@Directive({
  selector: 'lk-message-branch-selector, [lkMessageBranchSelector]',
  host: {
    'data-slot': 'message-branch-selector',
    role: 'group',
    'aria-label': 'Response branches',
    '[attr.hidden]': 'ctx.totalBranches() <= 1 ? "" : null',
    '[class]': 'hostClass()',
  },
})
export class LkMessageBranchSelector {
  protected readonly ctx = inject(LK_MESSAGE_BRANCH_CONTEXT);
  readonly from = input<MessageAlign>('start');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'inline-flex items-center gap-0.5 text-xs text-muted-foreground',
      this.from() === 'end' ? 'justify-end' : 'justify-start',
      this.ctx.totalBranches() <= 1 && 'hidden',
      this.class(),
    ),
  );
}

/**
 * Button navigating to the previous response branch.
 */
@Component({
  selector: 'button[lkMessageBranchPrevious], lk-message-branch-previous',
  imports: [LucideChevronLeft],
  host: {
    'data-slot': 'message-branch-previous',
    type: 'button',
    'aria-label': 'Previous branch',
    '[attr.disabled]': 'ctx.totalBranches() <= 1 ? "" : null',
    '[class]': 'hostClass()',
    '(click)': 'ctx.goToPrevious()',
  },
  template: `
    <ng-content>
      <svg lucideChevronLeft class="size-3.5" aria-hidden="true" />
    </ng-content>
  `,
})
export class LkMessageBranchPrevious {
  protected readonly ctx = inject(LK_MESSAGE_BRANCH_CONTEXT);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(buttonVariants({ variant: 'ghost', size: 'icon-xs' }), this.class()),
  );
}

/**
 * Button navigating to the next response branch.
 */
@Component({
  selector: 'button[lkMessageBranchNext], lk-message-branch-next',
  imports: [LucideChevronRight],
  host: {
    'data-slot': 'message-branch-next',
    type: 'button',
    'aria-label': 'Next branch',
    '[attr.disabled]': 'ctx.totalBranches() <= 1 ? "" : null',
    '[class]': 'hostClass()',
    '(click)': 'ctx.goToNext()',
  },
  template: `
    <ng-content>
      <svg lucideChevronRight class="size-3.5" aria-hidden="true" />
    </ng-content>
  `,
})
export class LkMessageBranchNext {
  protected readonly ctx = inject(LK_MESSAGE_BRANCH_CONTEXT);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(buttonVariants({ variant: 'ghost', size: 'icon-xs' }), this.class()),
  );
}

/**
 * Text readout showing the active branch index (`1 of 3`).
 */
@Component({
  selector: 'lk-message-branch-page',
  host: {
    'data-slot': 'message-branch-page',
    '[class]': 'hostClass()',
  },
  template: `{{ ctx.currentBranch() + 1 }} of {{ Math.max(1, ctx.totalBranches()) }}`,
})
export class LkMessageBranchPage {
  protected readonly ctx = inject(LK_MESSAGE_BRANCH_CONTEXT);
  protected readonly Math = Math;
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('px-1 text-xs text-muted-foreground tabular-nums select-none', this.class()),
  );
}

