import { Component, computed, Directive, input } from '@angular/core';
import { LucideChevronRight } from '@lucide/angular';
import { cn } from '../../../lib/utils/cn';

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
  readonly ariaLabel = input<string>('Breadcrumb');
}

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
      'text-muted-foreground flex flex-wrap items-center gap-1.5 text-sm break-words sm:gap-2',
      this.class(),
    ),
  );
}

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
    cn('text-foreground font-medium', this.class()),
  );
}

@Component({
  selector: 'li[lkBreadcrumbSeparator], lk-breadcrumb-separator',
  imports: [LucideChevronRight],
  template: `
    <span aria-hidden="true" class="inline-flex items-center justify-center">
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
