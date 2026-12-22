import { DOCUMENT, isPlatformBrowser, NgTemplateOutlet } from '@angular/common';
import {
  Component,
  computed,
  DestroyRef,
  Directive,
  inject,
  input,
  type OnInit,
  PLATFORM_ID,
} from '@angular/core';
import { LucidePanelLeft, LucideX } from '@lucide/angular';
import { cn, cva, type VariantProps } from '../../../lib/utils/cn';
import {
  LkSidebarService,
  SIDEBAR_KEYBOARD_SHORTCUT,
  type SidebarPersistenceMode,
} from '../../../services/sidebar.service';
import { LkButton } from '../button/button';
import { LkIcon } from '../icon/icon';

export type SidebarCollapsible = 'offcanvas' | 'icon' | 'none';

export const SIDEBAR_WIDTH = '15rem';
export const SIDEBAR_WIDTH_MOBILE = '18rem';
export const SIDEBAR_WIDTH_ICON = '3.5rem';

export const sidebarMenuButtonVariants = cva(
  'peer/menu-button flex min-h-10 w-full items-center gap-2.5 overflow-hidden rounded-md px-3 py-2 text-left text-sm text-sidebar-foreground outline-hidden ring-sidebar-ring transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sidebar-ring disabled:pointer-events-none disabled:opacity-50 group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:px-0 [&>lk-icon]:size-4 [&>lk-icon]:shrink-0 [&>svg]:size-4 [&>svg]:shrink-0',
  {
    variants: {
      variant: {
        default: 'hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
        outline:
          'bg-background shadow-[0_0_0_1px_var(--sidebar-border)] hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
      },
      size: {
        default: 'h-10 text-sm',
        sm: 'h-8 text-xs',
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

@Component({
  selector: 'lk-sidebar-provider',
  providers: [LkSidebarService],
  template: `
    <div
      data-slot="sidebar-wrapper"
      [attr.data-state]="sidebar.state()"
      [class]="wrapperClasses()"
      [style.--sidebar-width]="sidebarWidth"
      [style.--sidebar-width-icon]="sidebarWidthIcon"
    >
      <ng-content />
    </div>
  `,
  host: {
    class: 'contents',
  },
})
export class LkSidebarProvider implements OnInit {
  readonly sidebar = inject(LkSidebarService);
  private readonly document = inject(DOCUMENT);
  private readonly isBrowser = isPlatformBrowser(inject(PLATFORM_ID));
  private readonly destroyRef = inject(DestroyRef);

  readonly defaultOpen = input<boolean>(true);
  readonly persistence = input<SidebarPersistenceMode>('storage');
  readonly class = input<string>('');

  protected readonly sidebarWidth = SIDEBAR_WIDTH;
  protected readonly sidebarWidthIcon = SIDEBAR_WIDTH_ICON;

  protected readonly wrapperClasses = computed(() =>
    cn(
      'group/sidebar-wrapper flex h-svh min-h-0 w-full min-w-0 overflow-hidden bg-background text-foreground',
      this.class(),
    ),
  );

  ngOnInit(): void {
    this.sidebar.configure({
      defaultOpen: this.defaultOpen(),
      persistence: this.persistence(),
    });

    if (!this.isBrowser) return;

    const onKeyDown = (event: KeyboardEvent): void => {
      if (event.key === SIDEBAR_KEYBOARD_SHORTCUT && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        this.sidebar.toggleSidebar();
      } else if (event.key === 'Escape' && this.sidebar.openMobile()) {
        this.sidebar.setOpenMobile(false);
      }
    };

    this.document.addEventListener('keydown', onKeyDown);
    this.destroyRef.onDestroy(() => this.document.removeEventListener('keydown', onKeyDown));
  }
}

@Component({
  selector: 'lk-sidebar',
  imports: [NgTemplateOutlet, LkIcon],
  template: `
    <ng-template #sidebarInner>
      <ng-content />
    </ng-template>

    @if (sidebar.isMobile()) {
      @if (sidebar.openMobile()) {
        <button
          type="button"
          class="fixed inset-0 z-40 cursor-default border-0 bg-black/50 p-0"
          data-slot="sidebar-backdrop"
          aria-label="Close navigation menu"
          (click)="sidebar.setOpenMobile(false)"
        ></button>
        <aside
          role="dialog"
          aria-modal="true"
          [attr.aria-label]="ariaLabel()"
          data-slot="sidebar"
          data-mobile="true"
          class="fixed inset-y-0 left-0 z-50 flex w-[18rem] max-w-[85vw] flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground shadow-lg"
        >
          <div
            class="flex h-12 shrink-0 items-center justify-end border-b border-sidebar-border px-2"
          >
            <button
              type="button"
              aria-label="Close navigation menu"
              (click)="sidebar.setOpenMobile(false)"
              class="inline-flex size-8 cursor-pointer items-center justify-center rounded-md text-sidebar-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sidebar-ring"
            >
              <lk-icon [icon]="CloseIcon" size="sm" />
            </button>
          </div>
          <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
            <ng-container *ngTemplateOutlet="sidebarInner" />
          </div>
        </aside>
      }
    } @else {
      <aside
        [attr.aria-label]="ariaLabel()"
        data-slot="sidebar"
        [attr.data-state]="sidebar.state()"
        [attr.data-collapsible]="sidebar.state() === 'collapsed' ? collapsible() : ''"
        [class]="desktopClasses()"
        [style.width]="desktopWidth()"
      >
        <ng-container *ngTemplateOutlet="sidebarInner" />
      </aside>
    }
  `,
  host: {
    class: 'contents',
  },
})
export class LkSidebar {
  readonly sidebar = inject(LkSidebarService);
  readonly collapsible = input<SidebarCollapsible>('icon');
  readonly ariaLabel = input<string>('Primary navigation');
  readonly class = input<string>('');

  protected readonly CloseIcon = LucideX;

  protected readonly desktopWidth = computed(() =>
    this.sidebar.state() === 'collapsed' && this.collapsible() === 'icon'
      ? SIDEBAR_WIDTH_ICON
      : SIDEBAR_WIDTH,
  );

  protected readonly desktopClasses = computed(() =>
    cn(
      'group flex h-full shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-150',
      this.class(),
    ),
  );
}

@Directive({
  selector: 'lk-sidebar-header, [lkSidebarHeader]',
  host: {
    'data-slot': 'sidebar-header',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarHeader {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('flex h-16 shrink-0 items-center gap-2 border-b border-sidebar-border px-3', this.class()),
  );
}

@Directive({
  selector: 'lk-sidebar-content, [lkSidebarContent]',
  host: {
    'data-slot': 'sidebar-content',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarContent {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto p-2', this.class()),
  );
}

@Directive({
  selector: 'lk-sidebar-footer, [lkSidebarFooter]',
  host: {
    'data-slot': 'sidebar-footer',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarFooter {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('shrink-0 border-t border-sidebar-border p-3 text-xs text-muted-foreground', this.class()),
  );
}

@Directive({
  selector: 'lk-sidebar-group, [lkSidebarGroup]',
  host: {
    'data-slot': 'sidebar-group',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarGroup {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() => cn('flex flex-col gap-1', this.class()));
}

@Directive({
  selector: 'ul[lkSidebarMenu], lk-sidebar-menu',
  host: {
    'data-slot': 'sidebar-menu',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarMenu {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('m-0 flex list-none flex-col gap-1 p-0', this.class()),
  );
}

@Directive({
  selector: 'li[lkSidebarMenuItem], lk-sidebar-menu-item',
  host: {
    'data-slot': 'sidebar-menu-item',
    class: 'group/menu-item relative',
  },
})
export class LkSidebarMenuItem {}

@Directive({
  selector: 'a[lkSidebarMenuButton], button[lkSidebarMenuButton]',
  host: {
    'data-slot': 'sidebar-menu-button',
    '[attr.title]': 'tooltip() || null',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarMenuButton {
  readonly variant = input<SidebarMenuButtonVariant>('default');
  readonly size = input<'default' | 'sm'>('default');
  readonly tooltip = input<string>('');
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(sidebarMenuButtonVariants({ variant: this.variant(), size: this.size() }), this.class()),
  );
}

@Component({
  selector: 'lk-sidebar-trigger',
  imports: [LkButton, LkIcon],
  template: `
    <button
      lkButton
      type="button"
      variant="ghost"
      size="icon-sm"
      [attr.aria-expanded]="sidebar.isMobile() ? sidebar.openMobile() : sidebar.open()"
      aria-label="Toggle navigation sidebar"
      data-slot="sidebar-trigger"
      [class]="class()"
      (click)="sidebar.toggleSidebar()"
    >
      <lk-icon [icon]="PanelLeftIcon" size="sm" />
      <span class="sr-only">Toggle Sidebar</span>
    </button>
  `,
  host: {
    class: 'inline-flex',
  },
})
export class LkSidebarTrigger {
  readonly sidebar = inject(LkSidebarService);
  readonly class = input<string>('');
  protected readonly PanelLeftIcon = LucidePanelLeft;
}

@Directive({
  selector: 'main[lkSidebarInset], div[lkSidebarInset], lk-sidebar-inset',
  host: {
    'data-slot': 'sidebar-inset',
    '[class]': 'hostClasses()',
  },
})
export class LkSidebarInset {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn('flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-background', this.class()),
  );
}
