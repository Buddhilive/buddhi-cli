import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  OnDestroy,
  OnInit,
  signal,
  viewChild,
} from '@angular/core';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import {
  LucideAlertTriangle,
  LucideCheckCircle2,
  LucideCircle,
  LucideCompass,
  LucideLayoutDashboard,
  LucideListChecks,
  LucideLoader2,
  LucideMonitor,
  LucideMoon,
  LucideRefreshCw,
  LucideSun,
} from '@lucide/angular';
import { filter } from 'rxjs';
import { LkBadge, type BadgeVariant } from '../../components/ui/badge';
import {
  LkBreadcrumb,
  LkBreadcrumbItem,
  LkBreadcrumbLink,
  LkBreadcrumbList,
  LkBreadcrumbPage,
  LkBreadcrumbSeparator,
} from '../../components/ui/breadcrumb';
import { LkButton } from '../../components/ui/button';
import { LkIcon } from '../../components/ui/icon';
import { LkSeparator } from '../../components/ui/separator';
import {
  LkSidebar,
  LkSidebarContent,
  LkSidebarFooter,
  LkSidebarGroup,
  LkSidebarHeader,
  LkSidebarInset,
  LkSidebarMenu,
  LkSidebarMenuButton,
  LkSidebarMenuItem,
  LkSidebarProvider,
  LkSidebarTrigger,
} from '../../components/ui/sidebar';
import { DaemonRpcService } from '../../core/rpc/daemon-rpc.service';
import { TauriBridgeService } from '../../core/rpc/tauri-bridge.service';
import { ThemeService } from '../../core/theme/theme.service';

@Component({
  selector: 'app-shell',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    RouterOutlet,
    RouterLink,
    RouterLinkActive,
    LkBadge,
    LkBreadcrumb,
    LkBreadcrumbItem,
    LkBreadcrumbLink,
    LkBreadcrumbList,
    LkBreadcrumbPage,
    LkBreadcrumbSeparator,
    LkButton,
    LkIcon,
    LkSeparator,
    LkSidebar,
    LkSidebarContent,
    LkSidebarFooter,
    LkSidebarGroup,
    LkSidebarHeader,
    LkSidebarInset,
    LkSidebarMenu,
    LkSidebarMenuButton,
    LkSidebarMenuItem,
    LkSidebarProvider,
    LkSidebarTrigger,
  ],
  template: `
    <a class="skip-link" href="#main-content">Skip to main content</a>

    <lk-sidebar-provider>
      <lk-sidebar collapsible="icon" ariaLabel="Primary navigation">
        <lk-sidebar-header>
          <a
            routerLink="/"
            aria-label="BuddhiAI CLI home"
            (click)="closeMobileSidebar()"
            class="flex min-w-0 items-center gap-2 rounded-md p-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sidebar-ring"
          >
            <span
              class="inline-flex size-8 shrink-0 items-center justify-center rounded-md bg-primary font-sans text-sm font-bold text-primary-foreground"
              aria-hidden="true"
              >B</span
            >
            <span
              class="truncate font-sans text-sm font-semibold group-data-[collapsible=icon]:hidden"
              >BuddhiAI CLI</span
            >
          </a>
        </lk-sidebar-header>

        <lk-sidebar-content>
          <nav aria-label="Primary">
            <lk-sidebar-group>
              <ul lkSidebarMenu>
                <li lkSidebarMenuItem>
                  <a
                    lkSidebarMenuButton
                    tooltip="Dashboard"
                    routerLink="/"
                    [routerLinkActiveOptions]="{ exact: true }"
                    routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-semibold"
                    #rlaDash="routerLinkActive"
                    [attr.aria-current]="rlaDash.isActive ? 'page' : null"
                    (click)="closeMobileSidebar()"
                  >
                    <lk-icon [icon]="DashboardIcon" size="sm" />
                    <span class="group-data-[collapsible=icon]:hidden">Dashboard</span>
                  </a>
                </li>
                <li lkSidebarMenuItem>
                  <a
                    lkSidebarMenuButton
                    tooltip="Explorer"
                    routerLink="/explorer"
                    routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-semibold"
                    #rlaExp="routerLinkActive"
                    [attr.aria-current]="rlaExp.isActive ? 'page' : null"
                    (click)="closeMobileSidebar()"
                  >
                    <lk-icon [icon]="ExplorerIcon" size="sm" />
                    <span class="group-data-[collapsible=icon]:hidden">Explorer</span>
                  </a>
                </li>
                <li lkSidebarMenuItem>
                  <a
                    lkSidebarMenuButton
                    tooltip="Task Trace"
                    routerLink="/tasks"
                    routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-semibold"
                    #rlaTasks="routerLinkActive"
                    [attr.aria-current]="rlaTasks.isActive ? 'page' : null"
                    (click)="closeMobileSidebar()"
                  >
                    <lk-icon [icon]="TasksIcon" size="sm" />
                    <span class="group-data-[collapsible=icon]:hidden">Task Trace</span>
                  </a>
                </li>
              </ul>
            </lk-sidebar-group>
          </nav>
        </lk-sidebar-content>

        <lk-sidebar-footer>
          <p class="m-0 truncate group-data-[collapsible=icon]:text-center">
            <span class="group-data-[collapsible=icon]:hidden">Loopback :7420</span>
            <span class="hidden group-data-[collapsible=icon]:inline">7420</span>
          </p>
        </lk-sidebar-footer>
      </lk-sidebar>

      <div lkSidebarInset>
        <header
          class="flex h-16 shrink-0 items-center justify-between gap-3 border-b border-border bg-card px-4 text-card-foreground"
        >
          <div class="flex min-w-0 items-center gap-2">
            <lk-sidebar-trigger class="-ml-1" />
            <lk-separator orientation="vertical" class="mr-1 h-4" />

            <lk-breadcrumb ariaLabel="Breadcrumb" class="min-w-0">
              <ol lkBreadcrumbList class="flex-nowrap">
                <li lkBreadcrumbItem class="hidden sm:inline-flex">
                  <a lkBreadcrumbLink routerLink="/">BuddhiAI</a>
                </li>
                <li lkBreadcrumbSeparator class="hidden sm:inline-flex"></li>
                <li lkBreadcrumbItem class="min-w-0">
                  <span lkBreadcrumbPage class="truncate">{{ activeLabel() }}</span>
                </li>
              </ol>
            </lk-breadcrumb>
          </div>

          <div class="flex shrink-0 items-center gap-2">
            @if (tauri.isTauri() && tauri.sidecarState() !== 'idle') {
              <span
                lkBadge
                [variant]="sidecarBadgeVariant()"
                data-testid="sidecar-status"
                class="min-h-7 gap-1.5"
              >
                <lk-icon [icon]="sidecarIcon()" size="xs" />
                <span>Sidecar: {{ tauri.sidecarState() }}</span>
              </span>
            }

            <span lkBadge [variant]="connectionBadgeVariant()" class="min-h-7 gap-1.5">
              <lk-icon [icon]="connectionIcon()" size="xs" />
              <span>{{ connectionLabel() }}</span>
            </span>

            <button
              lkButton
              type="button"
              variant="outline"
              size="sm"
              (click)="theme.cycle()"
              [attr.aria-label]="'Color theme: ' + theme.mode() + '. Activate to switch mode'"
            >
              <lk-icon [icon]="themeIcon()" size="xs" />
              <span class="capitalize">{{ theme.mode() }}</span>
            </button>
          </div>
        </header>

        <div class="sr-only" role="status">{{ rpc.statusAnnouncement() }}</div>

        @if (tauri.isTauri() && tauri.sidecarState() === 'error') {
          <div
            role="alert"
            class="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-destructive px-4 py-2 text-xs text-destructive-foreground"
          >
            <span>
              Desktop sidecar error: {{ tauri.sidecarDetail() || 'Failed to start local daemon.' }}
            </span>
          </div>
        }

        @if (rpc.connectionState() === 'disconnected' || rpc.connectionState() === 'error') {
          <div
            role="alert"
            class="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-destructive px-4 py-2.5 text-sm text-destructive-foreground"
          >
            <span>
              Daemon disconnected ({{ rpc.lastError() || 'http://127.0.0.1:7420 unreachable' }}).
              Start it with <code>buddhi daemon start --port 7420</code>.
            </span>
            <button lkButton type="button" variant="outline" size="sm" (click)="rpc.retry()">
              <lk-icon [icon]="RefreshIcon" size="xs" />
              <span>Retry</span>
            </button>
          </div>
        }

        <main id="main-content" tabindex="-1" class="min-h-0 flex-1 overflow-y-auto p-6">
          <router-outlet />
        </main>
      </div>
    </lk-sidebar-provider>
  `,
})
export class ShellComponent implements OnInit, OnDestroy {
  protected readonly rpc = inject(DaemonRpcService);
  protected readonly theme = inject(ThemeService);
  protected readonly tauri = inject(TauriBridgeService);
  private readonly router = inject(Router);
  private readonly sidebarProvider = viewChild(LkSidebarProvider);

  protected readonly DashboardIcon = LucideLayoutDashboard;
  protected readonly ExplorerIcon = LucideCompass;
  protected readonly TasksIcon = LucideListChecks;
  protected readonly RefreshIcon = LucideRefreshCw;

  protected readonly activeLabel = signal('Dashboard');

  protected readonly themeIcon = computed(() => {
    if (this.theme.mode() === 'system') return LucideMonitor;
    return this.theme.isDark() ? LucideMoon : LucideSun;
  });

  protected readonly connectionIcon = computed(() => {
    switch (this.rpc.connectionState()) {
      case 'connected':
        return LucideCheckCircle2;
      case 'loading':
        return LucideLoader2;
      case 'error':
        return LucideAlertTriangle;
      default:
        return LucideCircle;
    }
  });

  protected readonly connectionBadgeVariant = computed<BadgeVariant>(() =>
    this.rpc.connectionState() === 'connected' ? 'accent' : 'secondary',
  );

  protected readonly sidecarIcon = computed(() => {
    switch (this.tauri.sidecarState()) {
      case 'ready':
        return LucideCheckCircle2;
      case 'starting':
        return LucideLoader2;
      case 'error':
        return LucideAlertTriangle;
      default:
        return LucideCircle;
    }
  });

  protected readonly sidecarBadgeVariant = computed<BadgeVariant>(() => {
    switch (this.tauri.sidecarState()) {
      case 'ready':
        return 'accent';
      case 'error':
        return 'destructive';
      default:
        return 'outline';
    }
  });

  protected connectionLabel(): string {
    switch (this.rpc.connectionState()) {
      case 'connected':
        return 'Connected';
      case 'loading':
        return 'Connecting';
      case 'error':
        return 'Error';
      default:
        return 'Disconnected';
    }
  }

  protected closeMobileSidebar(): void {
    this.sidebarProvider()?.sidebar.setOpenMobile(false);
  }

  ngOnInit(): void {
    this.updateRouteLabel(this.router.url);
    this.router.events
      .pipe(filter((e): e is NavigationEnd => e instanceof NavigationEnd))
      .subscribe((e) => {
        this.updateRouteLabel(e.urlAfterRedirects);
        if (typeof document !== 'undefined') {
          const main = document.getElementById('main-content');
          main?.focus();
        }
      });

    void this.tauri.init(() => {
      void this.rpc.retry();
    });
    void this.rpc.connect();
  }

  ngOnDestroy(): void {
    this.tauri.dispose();
  }

  private updateRouteLabel(url: string): void {
    if (url.startsWith('/explorer')) {
      this.activeLabel.set('Explorer');
    } else if (url.startsWith('/tasks')) {
      this.activeLabel.set('Task Trace');
    } else {
      this.activeLabel.set('Dashboard');
    }
  }
}
