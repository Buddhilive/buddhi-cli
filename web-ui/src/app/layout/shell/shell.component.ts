import { ChangeDetectionStrategy, Component, inject, OnInit, signal } from '@angular/core';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter } from 'rxjs';
import { DaemonRpcService } from '../../core/rpc/daemon-rpc.service';
import { TauriBridgeService } from '../../core/rpc/tauri-bridge.service';
import { ThemeService } from '../../core/theme/theme.service';

@Component({
  selector: 'app-shell',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  template: `
    <a class="skip-link" href="#main-content">Skip to main content</a>

    <div class="flex h-svh min-h-0 overflow-hidden bg-background text-foreground">
      <aside
        [attr.data-collapsed]="sidebarCollapsed()"
        class="flex shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-150"
        [class.w-60]="!sidebarCollapsed()"
        [class.w-16]="sidebarCollapsed()"
      >
        <div class="flex h-16 shrink-0 items-center gap-2 border-b border-sidebar-border px-3">
          <span
            class="inline-flex size-8 shrink-0 items-center justify-center rounded-md bg-primary font-sans text-sm font-bold text-primary-foreground"
            aria-hidden="true"
            >B</span
          >
          @if (!sidebarCollapsed()) {
            <span class="truncate font-sans text-sm font-semibold">BuddhiAI CLI</span>
          }
        </div>

        <nav aria-label="Primary" class="flex-1 overflow-y-auto p-2">
          <ul class="m-0 flex list-none flex-col gap-1 p-0">
            <li>
              <a
                routerLink="/"
                [routerLinkActiveOptions]="{ exact: true }"
                routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-semibold"
                #rlaDash="routerLinkActive"
                [attr.aria-current]="rlaDash.isActive ? 'page' : null"
                class="flex min-h-10 items-center gap-2.5 rounded-md px-3 py-2 text-sm text-sidebar-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
              >
                <span aria-hidden="true">◉</span>
                @if (!sidebarCollapsed()) {
                  <span>Dashboard</span>
                }
              </a>
            </li>
            <li>
              <a
                routerLink="/explorer"
                routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-semibold"
                #rlaExp="routerLinkActive"
                [attr.aria-current]="rlaExp.isActive ? 'page' : null"
                class="flex min-h-10 items-center gap-2.5 rounded-md px-3 py-2 text-sm text-sidebar-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
              >
                <span aria-hidden="true">◈</span>
                @if (!sidebarCollapsed()) {
                  <span>Explorer</span>
                }
              </a>
            </li>
            <li>
              <a
                routerLink="/tasks"
                routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-semibold"
                #rlaTasks="routerLinkActive"
                [attr.aria-current]="rlaTasks.isActive ? 'page' : null"
                class="flex min-h-10 items-center gap-2.5 rounded-md px-3 py-2 text-sm text-sidebar-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
              >
                <span aria-hidden="true">▤</span>
                @if (!sidebarCollapsed()) {
                  <span>Task Trace</span>
                }
              </a>
            </li>
          </ul>
        </nav>

        <div class="border-t border-sidebar-border p-3 text-xs text-muted-foreground">
          @if (!sidebarCollapsed()) {
            <p class="m-0">Loopback :7420</p>
          } @else {
            <p class="m-0 text-center">7420</p>
          }
        </div>
      </aside>

      <div class="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header
          class="flex h-16 shrink-0 items-center justify-between gap-3 border-b border-border bg-card px-4 text-card-foreground"
        >
          <div class="flex min-w-0 items-center gap-3">
            <button
              type="button"
              (click)="toggleSidebar()"
              [attr.aria-expanded]="!sidebarCollapsed()"
              aria-label="Toggle navigation sidebar"
              class="inline-flex min-h-9 min-w-9 cursor-pointer items-center justify-center rounded-md border border-border bg-background px-2 text-sm text-foreground hover:bg-accent hover:text-accent-foreground"
            >
              <span aria-hidden="true">☰</span>
            </button>

            <nav aria-label="Breadcrumb" class="min-w-0">
              <ol class="m-0 flex list-none items-center gap-2 p-0 text-sm">
                <li class="hidden text-muted-foreground sm:block">BuddhiAI</li>
                <li class="hidden text-muted-foreground sm:block" aria-hidden="true">/</li>
                <li class="truncate font-medium">{{ activeLabel() }}</li>
              </ol>
            </nav>
          </div>

          <div class="flex shrink-0 items-center gap-2">
            <span
              class="inline-flex min-h-7 items-center gap-1.5 rounded-sm border border-border px-2.5 text-xs font-medium"
              [class.bg-accent]="rpc.connectionState() === 'connected'"
              [class.text-accent-foreground]="rpc.connectionState() === 'connected'"
              [class.bg-muted]="rpc.connectionState() !== 'connected'"
              [class.text-muted-foreground]="rpc.connectionState() !== 'connected'"
            >
              <span aria-hidden="true">
                @switch (rpc.connectionState()) {
                  @case ('connected') {
                    ●
                  }
                  @case ('loading') {
                    ◌
                  }
                  @default {
                    ○
                  }
                }
              </span>
              <span>{{ connectionLabel() }}</span>
            </span>

            <button
              type="button"
              (click)="theme.cycle()"
              [attr.aria-label]="'Color theme: ' + theme.mode() + '. Activate to switch mode'"
              class="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-md border border-border bg-background px-3 text-xs font-medium text-foreground hover:bg-accent hover:text-accent-foreground"
            >
              <span aria-hidden="true">{{ theme.isDark() ? '☾' : '☀' }}</span>
              <span class="capitalize">{{ theme.mode() }}</span>
            </button>
          </div>
        </header>

        <div class="sr-only" role="status">{{ rpc.statusAnnouncement() }}</div>

        @if (rpc.connectionState() === 'disconnected' || rpc.connectionState() === 'error') {
          <div
            role="alert"
            class="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-destructive px-4 py-2.5 text-sm text-destructive-foreground"
          >
            <span>
              Daemon disconnected ({{ rpc.lastError() || 'http://127.0.0.1:7420 unreachable' }}).
              Start it with <code>buddhi daemon start --port 7420</code>.
            </span>
            <button
              type="button"
              (click)="rpc.retry()"
              class="min-h-8 cursor-pointer rounded-md border border-current bg-background px-3 py-1 text-xs font-semibold text-foreground hover:bg-accent"
            >
              Retry
            </button>
          </div>
        }

        <main id="main-content" tabindex="-1" class="min-h-0 flex-1 overflow-y-auto p-6">
          <router-outlet />
        </main>
      </div>
    </div>
  `,
})
export class ShellComponent implements OnInit {
  protected readonly rpc = inject(DaemonRpcService);
  protected readonly theme = inject(ThemeService);
  private readonly tauri = inject(TauriBridgeService);
  private readonly router = inject(Router);

  protected readonly sidebarCollapsed = signal(false);
  protected readonly activeLabel = signal('Dashboard');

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

  protected toggleSidebar(): void {
    this.sidebarCollapsed.update((v) => !v);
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
