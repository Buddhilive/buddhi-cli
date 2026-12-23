import { booleanAttribute, Component, computed, inject, input, model } from '@angular/core';
import { RouterLink } from '@angular/router';
import { LucideBook, LucideChevronDown, LucideExternalLink } from '@lucide/angular';
import { isSafeUrl, parseInternalRoute } from '../../../services/ai-markdown.service';
import { cn } from '../../../lib/utils/cn';
import { LK_COLLAPSIBLE, LkCollapsibleContent } from '../collapsible';

/**
 * Collapsible source citation tray for RAG / grounded AI answers.
 */
@Component({
  selector: 'lk-sources',
  providers: [{ provide: LK_COLLAPSIBLE, useExisting: LkSources }],
  host: {
    'data-slot': 'sources',
    '[attr.data-state]': 'open() ? "open" : "closed"',
    '[class]': 'hostClass()',
  },
  template: `<ng-content />`,
})
export class LkSources {
  readonly open = model<boolean>(false);
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');
  protected readonly hostClass = computed(() =>
    cn('not-prose mb-4 block text-xs text-primary', this.class()),
  );

  toggle(): void {
    if (this.disabled()) return;
    this.open.update((prev) => !prev);
  }
}

@Component({
  selector: 'lk-sources-trigger',
  imports: [LucideChevronDown],
  template: `
    <button
      type="button"
      data-slot="sources-trigger"
      [class]="triggerClass()"
      [attr.aria-expanded]="collapsible.open()"
      [attr.data-state]="collapsible.open() ? 'open' : 'closed'"
      (click)="collapsible.toggle()"
    >
      <ng-content>
        <span class="font-medium">Used {{ count() }} {{ count() === 1 ? 'source' : 'sources' }}</span>
        <svg lucideChevronDown class="size-4" aria-hidden="true" />
      </ng-content>
    </button>
  `,
})
export class LkSourcesTrigger {
  protected readonly collapsible = inject(LK_COLLAPSIBLE);
  readonly count = input<number>(0);
  readonly class = input<string>('');
  protected readonly triggerClass = computed(() =>
    cn('flex w-fit items-center gap-2 text-xs text-primary hover:underline', this.class()),
  );
}

@Component({
  selector: 'lk-sources-content',
  imports: [LkCollapsibleContent],
  template: `
    <lk-collapsible-content>
      <div [class]="contentClass()">
        <ng-content />
      </div>
    </lk-collapsible-content>
  `,
})
export class LkSourcesContent {
  readonly class = input<string>('');
  protected readonly contentClass = computed(() =>
    cn('mt-3 flex w-fit flex-col gap-2', this.class()),
  );
}

@Component({
  selector: 'lk-source',
  imports: [LucideBook, LucideExternalLink, RouterLink],
  host: {
    'data-slot': 'source',
    class: 'block',
  },
  template: `
    @if (internalRoute(); as nav) {
      <a
        [routerLink]="nav.path"
        [queryParams]="nav.queryParams"
        [fragment]="nav.fragment"
        [class]="linkClass()"
      >
        <ng-content>
          <svg lucideBook class="size-4 shrink-0" aria-hidden="true" />
          <span class="font-medium">{{ title() || safeHref() }}</span>
        </ng-content>
      </a>
    } @else if (externalHref(); as url) {
      <a
        [href]="url"
        target="_blank"
        rel="noopener noreferrer"
        [class]="linkClass()"
      >
        <ng-content>
          <svg lucideBook class="size-4 shrink-0" aria-hidden="true" />
          <span class="font-medium">{{ title() || url }}</span>
          <svg lucideExternalLink class="size-3 opacity-70" aria-hidden="true" />
        </ng-content>
      </a>
    } @else {
      <span [class]="linkClass()">
        <ng-content>
          <svg lucideBook class="size-4 shrink-0" aria-hidden="true" />
          <span class="font-medium">{{ title() }}</span>
        </ng-content>
      </span>
    }
  `,
})
export class LkSource {
  readonly href = input<string>('');
  readonly title = input<string>('');
  readonly class = input<string>('');

  protected readonly safeHref = computed(() => {
    const h = this.href().trim();
    return h && isSafeUrl(h) ? h : null;
  });

  protected readonly internalRoute = computed(() => parseInternalRoute(this.href()));

  protected readonly externalHref = computed(() => {
    const h = this.safeHref();
    if (!h || h.startsWith('/') || h.startsWith('#')) {
      return null;
    }
    return h;
  });

  protected readonly linkClass = computed(() =>
    cn(
      'inline-flex items-center gap-2 rounded-sm text-xs text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
      this.class(),
    ),
  );
}
