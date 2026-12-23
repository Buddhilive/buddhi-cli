import { DOCUMENT, isPlatformBrowser, NgTemplateOutlet } from '@angular/common';
import {
  booleanAttribute,
  Component,
  computed,
  DestroyRef,
  Directive,
  effect,
  ElementRef,
  inject,
  input,
  model,
  type OnInit,
  PLATFORM_ID,
  viewChild,
} from '@angular/core';
import { LucidePanelLeft } from '@lucide/angular';
import {
  LkSidebarService,
  SIDEBAR_COOKIE_NAME,
  SIDEBAR_KEYBOARD_SHORTCUT,
  SIDEBAR_STORAGE_KEY,
  type SidebarPersistenceMode,
} from '../../../services/sidebar.service';
import { cn, cva, type VariantProps } from '../../../lib/utils/cn';
import { LkButton } from '../button/button';
import { LkInput } from '../input/input';
import { LkSeparator } from '../separator/separator';
import {
  LkSheet,
  LkSheetContent,
  LkSheetDescription,
  LkSheetHeader,
  LkSheetTitle,
} from '../sheet/sheet';
import { LkSkeleton } from '../skeleton/skeleton';
import {
  LkTooltip,
  LkTooltipContent,
  LkTooltipProvider,
} from '../tooltip/tooltip';

export type SidebarSide = 'left' | 'right';
export type SidebarVariant = 'sidebar' | 'floating' | 'inset';
export type SidebarCollapsible = 'offcanvas' | 'icon' | 'none';

export const SIDEBAR_WIDTH = '16rem';
export const SIDEBAR_WIDTH_MOBILE = '18rem';
export const SIDEBAR_WIDTH_ICON = '3rem';

export const sidebarMenuButtonVariants = cva(
  'peer/menu-button flex w-full items-center gap-2 overflow-hidden rounded-md p-2 text-left text-sm outline-hidden ring-sidebar-ring transition-[width,height,padding] hover:bg-sidebar-accent hover:text-sidebar-accent-foreground focus-visible:ring-2 active:bg-sidebar-accent active:text-sidebar-accent-foreground disabled:pointer-events-none disabled:opacity-50 group-has-data-[sidebar=menu-action]/menu-item:pr-8 aria-disabled:pointer-events-none aria-disabled:opacity-50 data-[active=true]:bg-sidebar-accent data-[active=true]:font-medium data-[active=true]:text-sidebar-accent-foreground data-[state=open]:hover:bg-sidebar-accent data-[state=open]:hover:text-sidebar-accent-foreground group-data-[collapsible=icon]:size-8! group-data-[collapsible=icon]:p-2! [&>span:last-child]:truncate [&>lk-icon]:size-4 [&>lk-icon]:shrink-0 [&>svg]:size-4 [&>svg]:shrink-0',
  {
    variants: {
      variant: {
        default: 'hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
        outline:
          'bg-background shadow-[0_0_0_1px_var(--sidebar-border)] hover:bg-sidebar-accent hover:text-sidebar-accent-foreground hover:shadow-[0_0_0_1px_var(--sidebar-accent)]',
      },
      size: {
        default: 'h-8 text-sm',
        sm: 'h-7 text-xs',
        lg: 'h-12 text-sm group-data-[collapsible=icon]:p-0!',
      },
    },
    defaultVariants: {
      variant: 'default',
      size: 'default',
    },
  },
);

export type SidebarMenuButtonVariant = NonNullable<
  VariantProps<typeof sidebarMenuButtonVariants>['variant']
>;
export type SidebarMenuButtonSize = NonNullable<
  VariantProps<typeof sidebarMenuButtonVariants>['size']
>;

/**
 * Root provider for `LkSidebar` managing state, `Cmd+B`/`Ctrl+B` shortcut,
 * `--sidebar-width` CSS variables, and `LkTooltipProvider`.
 */
@Component({
  selector: 'lk-sidebar-provider',
  imports: [LkTooltipProvider],
  providers: [LkSidebarService],
  template: `
    <lk-tooltip-provider [delayDuration]="0">
      <div
        data-slot="sidebar-wrapper"
        [style.--sidebar-width]="sidebarWidth()"
        [style.--sidebar-width-icon]="sidebarWidthIcon()"
        [class]="wrapperClasses()"
      >
        <ng-content />
      </div>
    </lk-tooltip-provider>
  `,
  host: {
    class: 'block',
  },
})
export class LkSidebarProvider implements OnInit {
  readonly sidebar = inject(LkSidebarService);
  private readonly platformId = inject(PLATFORM_ID);
  private readonly document = inject(DOCUMENT);
  private readonly destroyRef = inject(DestroyRef);

  readonly defaultOpen = input(true, { transform: booleanAttribute });
  readonly open = model<boolean | undefined>(undefined);
  readonly persistence = input<SidebarPersistenceMode>('cookie');
  readonly cookieName = input<string>(SIDEBAR_COOKIE_NAME);
  readonly storageKey = input<string>(SIDEBAR_STORAGE_KEY);
  readonly sidebarWidth = input<string>(SIDEBAR_WIDTH);
  readonly sidebarWidthIcon = input<string>(SIDEBAR_WIDTH_ICON);
  readonly class = input<string>('');

  protected readonly wrapperClasses = computed(() =>
    cn(
      'group/sidebar-wrapper has-data-[variant=inset]:bg-sidebar flex min-h-svh w-full',
      this.class(),
    ),
  );

  constructor() {
    effect(() => {
      const controlled = this.open();
      if (controlled !== undefined) {
        this.sidebar.syncControlledOpen(controlled);
      }
    });

    if (isPlatformBrowser(this.platformId)) {
      const win = this.document.defaultView;
      const onKeydown = (event: KeyboardEvent) => {
        if (
          event.key.toLowerCase() === SIDEBAR_KEYBOARD_SHORTCUT &&
          (event.metaKey || event.ctrlKey)
        ) {
          event.preventDefault();
          this.sidebar.toggleSidebar();
        }
      };
      win?.addEventListener('keydown', onKeydown);
      this.destroyRef.onDestroy(() => win?.removeEventListener('keydown', onKeydown));
    }
  }

  ngOnInit(): void {
    this.sidebar.configure(
      {
        defaultOpen: this.defaultOpen(),
        persistence: this.persistence(),
        cookieName: this.cookieName(),
        storageKey: this.storageKey(),
      },
      (next) => {
        if (this.open() !== undefined) {
          this.open.set(next);
        }
      },
    );
  }
}

/**
 * Responsive application sidebar supporting desktop (`offcanvas`, `icon`, `none`)
 * and mobile (`LkSheet` drawer) rendering.
 */
@Component({
  selector: 'lk-sidebar',
  imports: [LkSheet, LkSheetContent, LkSheetHeader, LkSheetTitle, LkSheetDescription, NgTemplateOutlet],
  template: `
    <ng-template #sidebarBody><ng-content /></ng-template>
    @if (collapsible() === 'none') {
      <aside
        data-slot="sidebar"
        [attr.aria-label]="ariaLabel()"
        [class]="staticClasses()"
      >
        <ng-container [ngTemplateOutlet]="sidebarBody" />
      </aside>
    } @else if (sidebar.isMobile()) {
      <lk-sheet [open]="sidebar.openMobile()" (openChange)="sidebar.setOpenMobile($event)">
        <lk-sheet-content
          data-sidebar="sidebar"
          data-slot="sidebar"
          data-mobile="true"
          [side]="side()"
          [showCloseButton]="false"
          class="bg-sidebar text-sidebar-foreground w-(--sidebar-width) p-0"
          [style.--sidebar-width]="mobileWidth"
        >
          <lk-sheet-header class="sr-only">
            <lk-sheet-title>Sidebar</lk-sheet-title>
            <lk-sheet-description>Displays the mobile sidebar.</lk-sheet-description>
          </lk-sheet-header>
          <div class="flex h-full w-full flex-col">
            <ng-container [ngTemplateOutlet]="sidebarBody" />
          </div>
        </lk-sheet-content>
      </lk-sheet>
    } @else {
      <div
        class="group peer text-sidebar-foreground hidden md:block"
        [attr.data-state]="sidebar.state()"
        [attr.data-collapsible]="sidebar.state() === 'collapsed' ? collapsible() : ''"
        [attr.data-variant]="variant()"
        [attr.data-side]="side()"
        data-slot="sidebar"
      >
        <div data-slot="sidebar-gap" [class]="gapClasses()"></div>
        <aside
          data-slot="sidebar-container"
          [attr.aria-label]="ariaLabel()"
          [class]="containerClasses()"
        >
          <div
            data-sidebar="sidebar"
            data-slot="sidebar-inner"
            class="bg-sidebar group-data-[variant=floating]:border-sidebar-border flex h-full w-full flex-col group-data-[variant=floating]:rounded-lg group-data-[variant=floating]:border group-data-[variant=floating]:shadow-sm"
          >
            <ng-container [ngTemplateOutlet]="sidebarBody" />
          </div>
        </aside>
      </div>
    }
  `,
  host: {
    class: 'contents',
  },
})
export class LkSidebar {
  protected readonly sidebar = inject(LkSidebarService);
  protected readonly mobileWidth = SIDEBAR_WIDTH_MOBILE;

  readonly side = input<SidebarSide>('left');
  readonly variant = input<SidebarVariant>('sidebar');
  readonly collapsible = input<SidebarCollapsible>('offcanvas');
  readonly ariaLabel = input<string>('Sidebar');
  readonly class = input<string>('');

  protected readonly staticClasses = computed(() =>
    cn(
      'bg-sidebar text-sidebar-foreground flex h-full w-(--sidebar-width) flex-col',
      this.class(),
    ),
  );

  protected readonly gapClasses = computed(() =>
    cn(
      'relative w-(--sidebar-width) bg-transparent transition-[width] duration-200 ease-linear',
      'group-data-[collapsible=offcanvas]:w-0',
      'group-data-[side=right]:rotate-180',
      this.variant() === 'floating' || this.variant() === 'inset'
        ? 'group-data-[collapsible=icon]:w-[calc(var(--sidebar-width-icon)+(--spacing(4)))]'
        : 'group-data-[collapsible=icon]:w-(--sidebar-width-icon)',
    ),
  );

  protected readonly containerClasses = computed(() =>
    cn(
      'fixed inset-y-0 z-10 hidden h-svh w-(--sidebar-width) transition-[left,right,width] duration-200 ease-linear md:flex',
      this.side() === 'left'
        ? 'left-0 group-data-[collapsible=offcanvas]:left-[calc(var(--sidebar-width)*-1)]'
        : 'right-0 group-data-[collapsible=offcanvas]:right-[calc(var(--sidebar-width)*-1)]',
      this.variant() === 'floating' || this.variant() === 'inset'
        ? 'p-2 group-data-[collapsible=icon]:w-[calc(var(--sidebar-width-icon)+(--spacing(4))+2px)]'
        : 'group-data-[collapsible=icon]:w-(--sidebar-width-icon) group-data-[side=left]:border-r group-data-[side=right]:border-l',
      this.class(),
    ),
  );
}

/**
 * Button toggling sidebar open/collapsed state.
 */
@Component({
  selector: 'lk-sidebar-trigger',
  imports: [LkButton, LucidePanelLeft],
  template: `
    <button
      lkButton
      type="button"
      variant="ghost"
      size="icon"
      data-sidebar="trigger"
      data-slot="sidebar-trigger"
      [attr.aria-expanded]="sidebar.isMobile() ? sidebar.openMobile() : sidebar.open()"
      aria-label="Toggle Sidebar"
      [class]="buttonClasses()"
      (click)="sidebar.toggleSidebar()"
    >
      <svg lucidePanelLeft aria-hidden="true" class="size-4" />
      <span class="sr-only">Toggle Sidebar</span>
    </button>
  `,
  host: {
    class: 'inline-flex',
  },
})
export class LkSidebarTrigger {
  protected readonly sidebar = inject(LkSidebarService);
  readonly class = input<string>('');
  protected readonly buttonClasses = computed(() => cn('size-7', this.class()));
}

/**
 * Interactive edge rail for toggling desktop sidebar collapse.
 */
@Directive({
  selector: 'button[lkSidebarRail], lk-sidebar-rail',
  host: {
    type: 'button',
    'data-sidebar': 'rail',
    'data-slot': 'sidebar-rail',
    'aria-label': 'Toggle Sidebar',
    tabindex: '-1',
    title: 'Toggle Sidebar',
    '[class]': 'hostClasses()',
    '(click)': 'sidebar.toggleSidebar()',
  },
})
export class LkSidebarRail {
  protected readonly sidebar = inject(LkSidebarService);
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(
      'hover:after:bg-sidebar-border absolute inset-y-0 z-20 hidden w-4 -translate-x-1/2 transition-all ease-linear group-data-[side=left]:-right-4 group-data-[side=right]:left-0 after:absolute after:inset-y-0 after:left-1/2 after:w-[2px] sm:flex',
      'in-data-[side=left]:cursor-w-resize in-data-[side=right]:cursor-e-resize',
      '[[data-side=left][data-state=collapsed]_&]:cursor-e-resize [[data-side=right][data-state=collapsed]_&]:cursor-w-resize',
      'hover:group-data-[collapsible=offcanvas]:bg-sidebar group-data-[collapsible=offcanvas]:translate-x-0 group-data-[collapsible=offcanvas]:after:left-full',
      '[[data-side=left][data-collapsible=offcanvas]_&]:-right-2',
      '[[data-side=right][data-collapsible=offcanvas]_&]:-left-2',
      this.class(),
    ),
  );
}

/**
 * Main content region adjacent to `LkSidebar`.
 */
@Directive({
  selector: 'main[lkSidebarInset], lk-sidebar-inset',
  host: {
    'data-slot': 'sidebar-inset',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarInset {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      'bg-background relative flex w-full flex-1 flex-col',
      'md:peer-data-[variant=inset]:m-2 md:peer-data-[variant=inset]:ml-0 md:peer-data-[variant=inset]:rounded-xl md:peer-data-[variant=inset]:shadow-sm md:peer-data-[variant=inset]:peer-data-[state=collapsed]:ml-2',
      this.class(),
    ),
  );
}

@Directive({
  selector: 'input[lkSidebarInput]',
  hostDirectives: [LkInput],
  host: {
    'data-slot': 'sidebar-input',
    'data-sidebar': 'input',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarInput {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('bg-background h-8 w-full shadow-none', this.class()),
  );
}

@Directive({
  selector: 'lk-sidebar-header, [lkSidebarHeader]',
  host: {
    'data-slot': 'sidebar-header',
    'data-sidebar': 'header',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarHeader {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() => cn('flex flex-col gap-2 p-2', this.class()));
}

@Directive({
  selector: 'lk-sidebar-footer, [lkSidebarFooter]',
  host: {
    'data-slot': 'sidebar-footer',
    'data-sidebar': 'footer',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarFooter {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() => cn('flex flex-col gap-2 p-2', this.class()));
}

@Component({
  selector: 'lk-sidebar-separator',
  imports: [LkSeparator],
  template: `<lk-separator data-sidebar="separator" [class]="sepClasses()" />`,
  host: { class: 'contents' },
})
export class LkSidebarSeparator {
  readonly class = input<string>('');
  protected readonly sepClasses = computed(() =>
    cn('bg-sidebar-border mx-2 w-auto', this.class()),
  );
}

@Directive({
  selector: 'lk-sidebar-content, [lkSidebarContent]',
  host: {
    'data-slot': 'sidebar-content',
    'data-sidebar': 'content',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarContent {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      'flex min-h-0 flex-1 flex-col gap-2 overflow-auto group-data-[collapsible=icon]:overflow-hidden',
      this.class(),
    ),
  );
}

@Directive({
  selector: 'lk-sidebar-group, [lkSidebarGroup]',
  host: {
    'data-slot': 'sidebar-group',
    'data-sidebar': 'group',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarGroup {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('relative flex w-full min-w-0 flex-col p-2', this.class()),
  );
}

@Directive({
  selector: 'lk-sidebar-group-label, [lkSidebarGroupLabel]',
  host: {
    'data-slot': 'sidebar-group-label',
    'data-sidebar': 'group-label',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarGroupLabel {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      'text-sidebar-foreground/70 ring-sidebar-ring flex h-8 shrink-0 items-center rounded-md px-2 text-xs font-medium outline-hidden transition-[margin,opacity] duration-200 ease-linear focus-visible:ring-2 [&>svg]:size-4 [&>svg]:shrink-0',
      'group-data-[collapsible=icon]:-mt-8 group-data-[collapsible=icon]:opacity-0',
      this.class(),
    ),
  );
}

@Directive({
  selector: 'button[lkSidebarGroupAction], a[lkSidebarGroupAction]',
  host: {
    'data-slot': 'sidebar-group-action',
    'data-sidebar': 'group-action',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarGroupAction {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      'text-sidebar-foreground ring-sidebar-ring hover:bg-sidebar-accent hover:text-sidebar-accent-foreground absolute top-3.5 right-3 flex aspect-square w-5 items-center justify-center rounded-md p-0 outline-hidden transition-transform focus-visible:ring-2 [&>svg]:size-4 [&>svg]:shrink-0',
      'after:absolute after:-inset-2 md:after:hidden',
      'group-data-[collapsible=icon]:hidden',
      this.class(),
    ),
  );
}

@Directive({
  selector: 'lk-sidebar-group-content, [lkSidebarGroupContent]',
  host: {
    'data-slot': 'sidebar-group-content',
    'data-sidebar': 'group-content',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarGroupContent {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() => cn('w-full text-sm', this.class()));
}

@Directive({
  selector: 'ul[lkSidebarMenu], lk-sidebar-menu',
  host: {
    'data-slot': 'sidebar-menu',
    'data-sidebar': 'menu',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarMenu {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('flex w-full min-w-0 flex-col gap-1', this.class()),
  );
}

@Directive({
  selector: 'li[lkSidebarMenuItem], lk-sidebar-menu-item',
  host: {
    'data-slot': 'sidebar-menu-item',
    'data-sidebar': 'menu-item',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarMenuItem {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() => cn('group/menu-item relative', this.class()));
}

/**
 * Interactive sidebar menu button/link with optional collapsed-mode `LkTooltip`.
 */
@Component({
  selector: 'button[lkSidebarMenuButton], a[lkSidebarMenuButton]',
  imports: [LkTooltip, LkTooltipContent],
  template: `
    <ng-content />
    @if (showTooltip()) {
      <lk-tooltip [trigger]="hostElement" class="hidden" aria-hidden="true">
        <lk-tooltip-content side="right" align="center">
          {{ tooltip() }}
        </lk-tooltip-content>
      </lk-tooltip>
    }
  `,
  host: {
    'data-slot': 'sidebar-menu-button',
    'data-sidebar': 'menu-button',
    '[attr.data-size]': 'size()',
    '[attr.data-active]': 'isActive() ? "true" : null',
    '[attr.aria-current]': 'isActive() ? "page" : null',
    '[attr.aria-describedby]': 'tooltipDescribedBy()',
    '[class]': 'hostClasses()',
    '(mouseenter)': 'onTooltipMouseEnter()',
    '(mouseleave)': 'onTooltipMouseLeave()',
    '(focus)': 'onTooltipFocus()',
    '(blur)': 'onTooltipBlur()',
    '(keydown.escape)': 'onTooltipEscape($event)',
  },
})
export class LkSidebarMenuButton {
  protected readonly sidebar = inject(LkSidebarService);
  protected readonly hostElement = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private readonly tooltipRef = viewChild(LkTooltip);

  readonly isActive = input(false, { transform: booleanAttribute });
  readonly variant = input<SidebarMenuButtonVariant>('default');
  readonly size = input<SidebarMenuButtonSize>('default');
  readonly tooltip = input<string | undefined>(undefined);
  readonly class = input<string>('');

  protected readonly showTooltip = computed(
    () => Boolean(this.tooltip()) && this.sidebar.state() === 'collapsed' && !this.sidebar.isMobile(),
  );

  protected readonly tooltipDescribedBy = computed(() => {
    if (!this.showTooltip()) return null;
    const ctx = this.tooltipRef()?.context;
    return ctx?.open() ? ctx.tooltipId() : null;
  });

  protected readonly hostClasses = computed(() =>
    cn(
      sidebarMenuButtonVariants({ variant: this.variant(), size: this.size() }),
      this.class(),
    ),
  );

  protected onTooltipMouseEnter(): void {
    if (this.showTooltip()) {
      this.tooltipRef()?.context.scheduleOpen();
    }
  }

  protected onTooltipMouseLeave(): void {
    if (this.showTooltip()) {
      this.tooltipRef()?.context.scheduleClose();
    }
  }

  protected onTooltipFocus(): void {
    if (this.showTooltip()) {
      this.tooltipRef()?.context.scheduleOpen();
    }
  }

  protected onTooltipBlur(): void {
    this.tooltipRef()?.context.closeImmediate();
  }

  protected onTooltipEscape(event: Event): void {
    const ctx = this.tooltipRef()?.context;
    if (this.showTooltip() && ctx?.open()) {
      event.stopPropagation();
      ctx.closeImmediate();
    }
  }
}

@Directive({
  selector: 'button[lkSidebarMenuAction], a[lkSidebarMenuAction]',
  host: {
    'data-slot': 'sidebar-menu-action',
    'data-sidebar': 'menu-action',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarMenuAction {
  readonly showOnHover = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      'text-sidebar-foreground ring-sidebar-ring hover:bg-sidebar-accent hover:text-sidebar-accent-foreground peer-hover/menu-button:text-sidebar-accent-foreground absolute top-1.5 right-1 flex aspect-square w-5 items-center justify-center rounded-md p-0 outline-hidden transition-transform focus-visible:ring-2 [&>svg]:size-4 [&>svg]:shrink-0',
      'after:absolute after:-inset-2 md:after:hidden',
      'group-data-[collapsible=icon]:hidden',
      this.showOnHover() &&
        'peer-data-[active=true]/menu-button:text-sidebar-accent-foreground group-focus-within/menu-item:opacity-100 group-hover/menu-item:opacity-100 data-[state=open]:opacity-100 md:opacity-0',
      this.class(),
    ),
  );
}

@Directive({
  selector: 'lk-sidebar-menu-badge, [lkSidebarMenuBadge]',
  host: {
    'data-slot': 'sidebar-menu-badge',
    'data-sidebar': 'menu-badge',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarMenuBadge {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      'text-sidebar-foreground pointer-events-none absolute right-1 flex h-5 min-w-5 items-center justify-center rounded-md px-1 text-xs font-medium tabular-nums select-none',
      'peer-hover/menu-button:text-sidebar-accent-foreground peer-data-[active=true]/menu-button:text-sidebar-accent-foreground',
      'group-data-[collapsible=icon]:hidden',
      this.class(),
    ),
  );
}

@Component({
  selector: 'lk-sidebar-menu-skeleton',
  imports: [LkSkeleton],
  template: `
    @if (showIcon()) {
      <lk-skeleton class="size-4 rounded-md" data-sidebar="menu-skeleton-icon" />
    }
    <lk-skeleton
      class="h-4 max-w-(--skeleton-width) flex-1"
      data-sidebar="menu-skeleton-text"
      [style.--skeleton-width]="width()"
    />
  `,
  host: {
    'data-slot': 'sidebar-menu-skeleton',
    'data-sidebar': 'menu-skeleton',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarMenuSkeleton {
  readonly showIcon = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');
  protected readonly width = input<string>(`${Math.floor(Math.random() * 40) + 50}%`);
  protected readonly hostClasses = computed(() =>
    cn('flex h-8 items-center gap-2 rounded-md px-2', this.class()),
  );
}

@Directive({
  selector: 'ul[lkSidebarMenuSub], lk-sidebar-menu-sub',
  host: {
    'data-slot': 'sidebar-menu-sub',
    'data-sidebar': 'menu-sub',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarMenuSub {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(
      'border-sidebar-border mx-3.5 flex min-w-0 translate-x-px flex-col gap-1 border-l px-2.5 py-0.5',
      'group-data-[collapsible=icon]:hidden',
      this.class(),
    ),
  );
}

@Directive({
  selector: 'li[lkSidebarMenuSubItem], lk-sidebar-menu-sub-item',
  host: {
    'data-slot': 'sidebar-menu-sub-item',
    'data-sidebar': 'menu-sub-item',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarMenuSubItem {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() => cn('group/menu-sub-item relative', this.class()));
}

@Directive({
  selector: 'a[lkSidebarMenuSubButton], button[lkSidebarMenuSubButton]',
  host: {
    'data-slot': 'sidebar-menu-sub-button',
    'data-sidebar': 'menu-sub-button',
    '[attr.data-size]': 'size()',
    '[attr.data-active]': 'isActive() ? "true" : null',
    '[attr.aria-current]': 'isActive() ? "page" : null',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarMenuSubButton {
  readonly size = input<'sm' | 'md'>('md');
  readonly isActive = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(
      'text-sidebar-foreground ring-sidebar-ring hover:bg-sidebar-accent hover:text-sidebar-accent-foreground active:bg-sidebar-accent active:text-sidebar-accent-foreground [&>lk-icon]:text-sidebar-accent-foreground [&>svg]:text-sidebar-accent-foreground flex h-7 min-w-0 -translate-x-px items-center gap-2 overflow-hidden rounded-md px-2 outline-hidden focus-visible:ring-2 disabled:pointer-events-none disabled:opacity-50 aria-disabled:pointer-events-none aria-disabled:opacity-50 [&>span:last-child]:truncate [&>lk-icon]:size-4 [&>lk-icon]:shrink-0 [&>svg]:size-4 [&>svg]:shrink-0',
      'data-[active=true]:bg-sidebar-accent data-[active=true]:text-sidebar-accent-foreground',
      this.size() === 'sm' ? 'text-xs' : 'text-sm',
      'group-data-[collapsible=icon]:hidden',
      this.class(),
    ),
  );
}
