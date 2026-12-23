import { Component, computed, Directive, input } from '@angular/core';
import { LucideChevronRight, LucideEllipsis } from '@lucide/angular';
import { cn } from '../../../lib/utils/cn';

/**
 * Semantic `<nav aria-label="breadcrumb">` landmark container.
 */
@Component({
  selector: 'lk-breadcrumb',
  template: `
    <nav [attr.aria-label]="ariaLabel()" data-slot="breadcrumb">
      <ng-content />
    </nav>
  `,
  host: {
    class: 'block',
  },
})
export class LkBreadcrumb {
  readonly ariaLabel = input<string>('breadcrumb');
}

/**
 * Ordered list (`<ol>`) holding breadcrumb items and separators.
 */
@Directive({
  selector: 'ol[lkBreadcrumbList], lk-breadcrumb-list',
  host: {
    'data-slot': 'breadcrumb-list',
    '[class]': 'hostClasses()',
  },
})
export class LkBreadcrumbList {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      'text-muted-foreground flex flex-wrap items-center gap-1.5 text-sm break-words sm:gap-2.5',
      this.class(),
    ),
  );
}

/**
 * Individual breadcrumb list item (`<li>`).
 */
@Directive({
  selector: 'li[lkBreadcrumbItem], lk-breadcrumb-item',
  host: {
    'data-slot': 'breadcrumb-item',
    '[class]': 'hostClasses()',
  },
})
export class LkBreadcrumbItem {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('inline-flex items-center gap-1.5', this.class()),
  );
}

/**
 * Navigable breadcrumb link directive supporting native `<a>` (`href` or `RouterLink`).
 */
@Directive({
  selector: 'a[lkBreadcrumbLink], [lkBreadcrumbLink]',
  host: {
    'data-slot': 'breadcrumb-link',
    '[class]': 'hostClasses()',
  },
})
export class LkBreadcrumbLink {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('hover:text-foreground transition-colors', this.class()),
  );
}

/**
 * Current-page indicator (`aria-current="page"`) at the end of a breadcrumb trail.
 */
@Directive({
  selector: 'span[lkBreadcrumbPage], lk-breadcrumb-page',
  host: {
    role: 'link',
    'aria-disabled': 'true',
    'aria-current': 'page',
    'data-slot': 'breadcrumb-page',
    '[class]': 'hostClasses()',
  },
})
export class LkBreadcrumbPage {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('text-foreground font-normal', this.class()),
  );
}

/**
 * Decorative separator between breadcrumb items; defaults to a `ChevronRight` icon.
 */
@Component({
  selector: 'li[lkBreadcrumbSeparator], lk-breadcrumb-separator',
  imports: [LucideChevronRight],
  template: `
    <span class="contents empty:hidden"><ng-content /></span>
    <span
      aria-hidden="true"
      class="hidden items-center justify-center [[data-slot=breadcrumb-separator]>span:empty+&]:flex"
    >
      <svg lucideChevronRight [size]="14" class="block size-3.5" aria-hidden="true" />
    </span>
  `,
  host: {
    role: 'presentation',
    'aria-hidden': 'true',
    'data-slot': 'breadcrumb-separator',
    '[class]': 'hostClasses()',
  },
})
export class LkBreadcrumbSeparator {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('inline-flex items-center [&_svg]:size-3.5', this.class()),
  );
}

/**
 * Ellipsis indicator for collapsed intermediate breadcrumb items.
 */
@Component({
  selector: 'span[lkBreadcrumbEllipsis], lk-breadcrumb-ellipsis',
  imports: [LucideEllipsis],
  template: `
    <svg lucideEllipsis aria-hidden="true" class="size-4" />
    <span class="sr-only">More</span>
  `,
  host: {
    role: 'presentation',
    'aria-hidden': 'true',
    'data-slot': 'breadcrumb-ellipsis',
    '[class]': 'hostClasses()',
  },
})
export class LkBreadcrumbEllipsis {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('flex size-9 items-center justify-center', this.class()),
  );
}
