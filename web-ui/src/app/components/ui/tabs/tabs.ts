import {
  booleanAttribute,
  Component,
  computed,
  contentChildren,
  Directive,
  effect,
  ElementRef,
  inject,
  InjectionToken,
  input,
  model,
} from '@angular/core';
import { cn, cva, type VariantProps } from '../../../lib/utils/cn';

export type TabsOrientation = 'horizontal' | 'vertical';
export type TabsActivationMode = 'automatic' | 'manual';

export const tabsListVariants = cva(
  'bg-muted text-muted-foreground inline-flex w-fit items-center justify-center rounded-lg p-[3px] group-data-[orientation=horizontal]/tabs:h-9 group-data-[orientation=vertical]/tabs:h-fit group-data-[orientation=vertical]/tabs:flex-col',
  {
    variants: {
      variant: {
        default: 'bg-muted',
        line: 'gap-1 bg-transparent rounded-none',
      },
    },
    defaultVariants: {
      variant: 'default',
    },
  },
);

export type TabsListVariant = NonNullable<VariantProps<typeof tabsListVariants>['variant']>;

let nextTabsId = 0;

export const LK_TABS = new InjectionToken<LkTabs>('LK_TABS');

/**
 * Tabbed content container coordinating active value, orientation, and ARIA linkage.
 */
@Component({
  selector: 'lk-tabs',
  template: `<ng-content />`,
  providers: [{ provide: LK_TABS, useExisting: LkTabs }],
  host: {
    '[class]': 'hostClasses()',
    'data-slot': 'tabs',
    '[attr.data-orientation]': 'orientation()',
  },
})
export class LkTabs {
  readonly orientation = input<TabsOrientation>('horizontal');
  readonly activationMode = input<TabsActivationMode>('automatic');
  readonly class = input<string>('');
  readonly value = model<string>('');

  readonly baseId = `lk-tabs-${++nextTabsId}`;

  protected readonly hostClasses = computed(() =>
    cn(
      'group/tabs flex gap-2',
      this.orientation() === 'horizontal' ? 'flex-col' : 'flex-row',
      this.class(),
    ),
  );

  triggerId(val: string): string {
    return `${this.baseId}-trigger-${val}`;
  }

  panelId(val: string): string {
    return `${this.baseId}-panel-${val}`;
  }
}

/**
 * Tab trigger button with roving `tabindex` and arrow-key navigation.
 */
@Directive({
  selector: 'button[lkTabsTrigger]',
  host: {
    type: 'button',
    role: 'tab',
    'data-slot': 'tabs-trigger',
    '[id]': 'id()',
    '[class]': 'hostClasses()',
    '[attr.aria-selected]': 'isSelected()',
    '[attr.aria-controls]': 'panelId()',
    '[attr.data-state]': 'isSelected() ? "active" : "inactive"',
    '[attr.tabindex]': 'isSelected() ? 0 : -1',
    '[attr.disabled]': 'disabled() ? "" : null',
    '(click)': 'select()',
  },
})
export class LkTabsTrigger {
  protected readonly tabs = inject(LK_TABS);
  readonly elementRef = inject<ElementRef<HTMLButtonElement>>(ElementRef);

  readonly value = input.required<string>();
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  readonly id = computed(() => this.tabs.triggerId(this.value()));
  readonly panelId = computed(() => this.tabs.panelId(this.value()));
  readonly isSelected = computed(() => this.tabs.value() === this.value());

  protected readonly hostClasses = computed(() =>
    cn(
      "focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:outline-ring text-foreground/60 hover:text-foreground dark:text-muted-foreground dark:hover:text-foreground relative inline-flex h-[calc(100%-1px)] flex-1 items-center justify-center gap-1.5 rounded-md border border-transparent px-2 py-1 text-sm font-medium whitespace-nowrap transition-all group-data-[orientation=vertical]/tabs:w-full group-data-[orientation=vertical]/tabs:justify-start focus-visible:ring-[3px] focus-visible:outline-1 disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
      'data-[state=active]:bg-background dark:data-[state=active]:text-foreground dark:data-[state=active]:border-input dark:data-[state=active]:bg-input/30 data-[state=active]:text-foreground group-data-[variant=default]/tabs-list:data-[state=active]:shadow-sm group-data-[variant=line]/tabs-list:data-[state=active]:bg-transparent group-data-[variant=line]/tabs-list:data-[state=active]:shadow-none dark:group-data-[variant=line]/tabs-list:data-[state=active]:border-transparent dark:group-data-[variant=line]/tabs-list:data-[state=active]:bg-transparent',
      'after:bg-foreground after:absolute after:opacity-0 after:transition-opacity group-data-[orientation=horizontal]/tabs:after:inset-x-0 group-data-[orientation=horizontal]/tabs:after:bottom-[-5px] group-data-[orientation=horizontal]/tabs:after:h-0.5 group-data-[orientation=vertical]/tabs:after:inset-y-0 group-data-[orientation=vertical]/tabs:after:-right-1 group-data-[orientation=vertical]/tabs:after:w-0.5 group-data-[variant=line]/tabs-list:data-[state=active]:after:opacity-100',
      this.class(),
    ),
  );

  select(): void {
    if (this.disabled()) return;
    this.tabs.value.set(this.value());
  }

  focus(): void {
    this.elementRef.nativeElement.focus();
  }
}

/**
 * Tab list container (`role="tablist"`) handling roving focus across `LkTabsTrigger` children.
 */
@Component({
  selector: 'lk-tabs-list',
  template: `<ng-content />`,
  host: {
    role: 'tablist',
    'data-slot': 'tabs-list',
    '[class]': 'hostClasses()',
    '[attr.data-variant]': 'variant()',
    '[attr.aria-orientation]': 'tabs.orientation()',
    '(keydown)': 'onKeydown($event)',
  },
})
export class LkTabsList {
  protected readonly tabs = inject(LK_TABS);
  private readonly triggers = contentChildren(LkTabsTrigger, { descendants: true });

  readonly variant = input<TabsListVariant>('default');
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn('group/tabs-list', tabsListVariants({ variant: this.variant() }), this.class()),
  );

  constructor() {
    effect(() => {
      const list = this.triggers();
      if (!this.tabs.value() && list.length > 0) {
        const firstEnabled = list.find((t) => !t.disabled());
        if (firstEnabled) {
          this.tabs.value.set(firstEnabled.value());
        }
      }
    });
  }

  protected onKeydown(event: KeyboardEvent): void {
    const enabled = this.triggers().filter((t) => !t.disabled());
    if (enabled.length === 0) return;

    const currentIndex = enabled.findIndex(
      (t) => t.elementRef.nativeElement === document.activeElement,
    );
    const activeIndex =
      currentIndex >= 0 ? currentIndex : enabled.findIndex((t) => t.isSelected());

    const isHorizontal = this.tabs.orientation() === 'horizontal';
    const nextKey = isHorizontal ? 'ArrowRight' : 'ArrowDown';
    const prevKey = isHorizontal ? 'ArrowLeft' : 'ArrowUp';

    let targetIndex: number | null = null;
    if (event.key === nextKey) {
      targetIndex = (Math.max(activeIndex, 0) + 1) % enabled.length;
    } else if (event.key === prevKey) {
      targetIndex = (Math.max(activeIndex, 0) - 1 + enabled.length) % enabled.length;
    } else if (event.key === 'Home') {
      targetIndex = 0;
    } else if (event.key === 'End') {
      targetIndex = enabled.length - 1;
    }

    if (targetIndex === null) return;
    event.preventDefault();

    const target = enabled[targetIndex];
    target.focus();
    if (this.tabs.activationMode() === 'automatic') {
      target.select();
    }
  }
}

/**
 * Tab panel (`role="tabpanel"`) linked to its trigger via `aria-labelledby`.
 */
@Component({
  selector: 'lk-tabs-content',
  template: `<ng-content />`,
  host: {
    role: 'tabpanel',
    'data-slot': 'tabs-content',
    '[id]': 'id()',
    '[class]': 'hostClasses()',
    '[attr.aria-labelledby]': 'triggerId()',
    '[attr.data-state]': 'isSelected() ? "active" : "inactive"',
    '[attr.hidden]': 'isSelected() ? null : ""',
    '[attr.tabindex]': 'isSelected() ? 0 : null',
  },
})
export class LkTabsContent {
  protected readonly tabs = inject(LK_TABS);

  readonly value = input.required<string>();
  readonly class = input<string>('');

  readonly id = computed(() => this.tabs.panelId(this.value()));
  readonly triggerId = computed(() => this.tabs.triggerId(this.value()));
  readonly isSelected = computed(() => this.tabs.value() === this.value());

  protected readonly hostClasses = computed(() =>
    cn(
      'focus-visible:ring-ring/50 flex-1 rounded-md outline-none focus-visible:ring-[3px] data-[state=inactive]:hidden',
      this.class(),
    ),
  );
}
