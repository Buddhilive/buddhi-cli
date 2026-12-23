import { Component, computed, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';
import {
  LucideCircleAlert,
  LucideCircleCheck,
  LucideLoaderCircle,
} from '@lucide/angular';
import { ModeToggleComponent } from '../../components/mode-toggle.component';
import { LkBadge, type BadgeVariant } from '../../components/ui/badge';
import {
  LkBreadcrumb,
  LkBreadcrumbItem,
  LkBreadcrumbLink,
  LkBreadcrumbList,
  LkBreadcrumbPage,
  LkBreadcrumbSeparator,
} from '../../components/ui/breadcrumb';
import { LkSeparator } from '../../components/ui/separator';
import { LkSidebarTrigger } from '../../components/ui/sidebar';
import { RpcClientService } from '../../core/rpc/rpc-client.service';

@Component({
  selector: 'app-header',
  imports: [
    RouterLink,
    LucideCircleAlert,
    LucideCircleCheck,
    LucideLoaderCircle,
    ModeToggleComponent,
    LkBadge,
    LkBreadcrumb,
    LkBreadcrumbItem,
    LkBreadcrumbLink,
    LkBreadcrumbList,
    LkBreadcrumbPage,
    LkBreadcrumbSeparator,
    LkSeparator,
    LkSidebarTrigger,
  ],
  template: `
    <header
      class="flex h-14 shrink-0 items-center gap-2 border-b border-border bg-background px-4 transition-[width,height] ease-linear group-has-data-[collapsible=icon]/sidebar-wrapper:h-12"
    >
      <div class="flex min-w-0 flex-1 items-center gap-2">
        <lk-sidebar-trigger class="-ml-1" />
        <lk-separator orientation="vertical" class="mr-1 data-[orientation=vertical]:h-4" />
        <lk-breadcrumb class="min-w-0">
          <ol lkBreadcrumbList class="flex-nowrap">
            <li lkBreadcrumbItem class="hidden sm:inline-flex">
              <a lkBreadcrumbLink routerLink="/chat">BuddhiAI CLI</a>
            </li>
            <li lkBreadcrumbSeparator class="hidden sm:inline-flex"></li>
            <li lkBreadcrumbItem class="min-w-0">
              <span lkBreadcrumbPage class="block max-w-44 truncate font-medium sm:max-w-xs">
                {{ pageTitle() }}
              </span>
            </li>
          </ol>
        </lk-breadcrumb>
      </div>

      <div class="ml-auto flex shrink-0 items-center gap-1.5">
        <ng-content select="[headerActions]" />
        <span
          lkBadge
          [variant]="statusVariant()"
          class="hidden h-7 gap-1.5 px-2.5 text-xs sm:inline-flex"
        >
          @if (rpc.reconnecting()) {
            <svg lucideLoaderCircle class="size-3 animate-spin" aria-hidden="true" />
            <span>Reconnecting</span>
          } @else if (rpc.draining()) {
            <svg lucideCircleAlert class="size-3" aria-hidden="true" />
            <span>Draining</span>
          } @else if (rpc.connected()) {
            <svg lucideCircleCheck class="size-3" aria-hidden="true" />
            <span>Local ready</span>
          } @else {
            <svg lucideCircleAlert class="size-3" aria-hidden="true" />
            <span>Offline</span>
          }
        </span>
        <app-mode-toggle />
      </div>
    </header>
  `,
})
export class AppHeaderComponent {
  protected readonly rpc = inject(RpcClientService);
  readonly pageTitle = input.required<string>();

  protected readonly statusVariant = computed<BadgeVariant>(() => {
    if (this.rpc.connected() && !this.rpc.draining()) return 'secondary';
    if (this.rpc.reconnecting()) return 'outline';
    return 'destructive';
  });
}
