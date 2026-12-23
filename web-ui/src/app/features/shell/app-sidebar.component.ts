import { Component, computed, inject, output, signal } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';
import {
  LucideBarChart3,
  LucideChevronsUpDown,
  LucideClock,
  LucideCpu,
  LucideDownload,
  LucideGitBranch,
  LucideHistory,
  LucideInfo,
  LucideMessageCircle,
  LucideMessageSquare,
  LucideMoreHorizontal,
  LucidePlusCircle,
  LucideSearch,
  LucideSettings,
  LucideShieldCheck,
  LucideSlidersHorizontal,
  LucideTarget,
  LucideTrash2,
} from '@lucide/angular';
import { LkAvatar, LkAvatarFallback } from '../../components/ui/avatar';
import {
  LkDropdownMenuContent,
  LkDropdownMenuItem,
  LkDropdownMenuLabel,
  LkDropdownMenuSeparator,
  LkDropdownMenuTrigger,
} from '../../components/ui/dropdown-menu';
import { LkIcon } from '../../components/ui/icon/icon';
import {
  LkSidebar,
  LkSidebarContent,
  LkSidebarFooter,
  LkSidebarGroup,
  LkSidebarGroupLabel,
  LkSidebarHeader,
  LkSidebarInput,
  LkSidebarMenu,
  LkSidebarMenuAction,
  LkSidebarMenuBadge,
  LkSidebarMenuButton,
  LkSidebarMenuItem,
  LkSidebarRail,
} from '../../components/ui/sidebar';
import type { ThreadSummary } from '../../core/rpc/rpc.types';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';

@Component({
  selector: 'app-sidebar',
  imports: [
    RouterLink,
    RouterLinkActive,
    LkAvatar,
    LkAvatarFallback,
    LkDropdownMenuContent,
    LkDropdownMenuItem,
    LkDropdownMenuLabel,
    LkDropdownMenuSeparator,
    LkDropdownMenuTrigger,
    LkIcon,
    LkSidebar,
    LkSidebarContent,
    LkSidebarFooter,
    LkSidebarGroup,
    LkSidebarGroupLabel,
    LkSidebarHeader,
    LkSidebarInput,
    LkSidebarMenu,
    LkSidebarMenuAction,
    LkSidebarMenuBadge,
    LkSidebarMenuButton,
    LkSidebarMenuItem,
    LkSidebarRail,
  ],
  template: `
    <lk-sidebar
      collapsible="icon"
      ariaLabel="BuddhiAI CLI navigation and conversation history"
    >
      <lk-sidebar-header>
        <ul lkSidebarMenu>
          <li lkSidebarMenuItem>
            <a
              routerLink="/chat"
              aria-label="BuddhiAI CLI home"
              class="flex h-12 w-full items-center gap-2 overflow-hidden rounded-md p-2 text-left text-sm transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sidebar-ring group-data-[collapsible=icon]:size-8! group-data-[collapsible=icon]:p-0!"
              (click)="navigate.emit()"
            >
              <div class="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary text-xs font-bold text-primary-foreground">
                BC
              </div>
              <div class="grid flex-1 text-left text-sm leading-tight">
                <span class="truncate font-semibold">BuddhiAI CLI</span>
                <span class="truncate text-xs text-muted-foreground">{{ workspaceLabel() }}</span>
              </div>
            </a>
          </li>
        </ul>
      </lk-sidebar-header>

      <lk-sidebar-content>
        <nav aria-label="Primary navigation">
          <lk-sidebar-group>
            <ul lkSidebarMenu>
              <li lkSidebarMenuItem>
                <button
                  lkSidebarMenuButton
                  type="button"
                  tooltip="New Chat"
                  class="bg-primary text-primary-foreground hover:bg-primary/90 hover:text-primary-foreground"
                  (click)="newChat.emit()"
                >
                  <lk-icon [icon]="PlusCircleIcon" class="size-4" />
                  <span>New Chat</span>
                </button>
              </li>

              <li lkSidebarMenuItem>
                <a
                  lkSidebarMenuButton
                  routerLink="/goals"
                  routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-medium"
                  #goalsLink="routerLinkActive"
                  [isActive]="goalsLink.isActive"
                  ariaCurrentWhenActive="page"
                  tooltip="Goals"
                  (click)="navigate.emit()"
                >
                  <lk-icon [icon]="TargetIcon" class="size-4" />
                  <span>Goals</span>
                </a>
              </li>

              <li lkSidebarMenuItem>
                <a
                  lkSidebarMenuButton
                  routerLink="/workflows"
                  routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-medium"
                  #wfLink="routerLinkActive"
                  [isActive]="wfLink.isActive"
                  ariaCurrentWhenActive="page"
                  tooltip="Workflows"
                  (click)="navigate.emit()"
                >
                  <lk-icon [icon]="GitBranchIcon" class="size-4" />
                  <span>Workflows</span>
                </a>
              </li>

              <li lkSidebarMenuItem>
                <a
                  lkSidebarMenuButton
                  routerLink="/automations"
                  routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-medium"
                  #autoLink="routerLinkActive"
                  [isActive]="autoLink.isActive"
                  ariaCurrentWhenActive="page"
                  tooltip="Automations"
                  (click)="navigate.emit()"
                >
                  <lk-icon [icon]="ClockIcon" class="size-4" />
                  <span>Automations</span>
                </a>
              </li>

              <li lkSidebarMenuItem>
                <a
                  lkSidebarMenuButton
                  routerLink="/models"
                  routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-medium"
                  #modelsLink="routerLinkActive"
                  [isActive]="modelsLink.isActive"
                  ariaCurrentWhenActive="page"
                  tooltip="Models"
                  (click)="navigate.emit()"
                >
                  <lk-icon [icon]="CpuIcon" class="size-4" />
                  <span>Models</span>
                </a>
              </li>

              <li lkSidebarMenuItem>
                <a
                  lkSidebarMenuButton
                  routerLink="/customizations"
                  routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-medium"
                  #custLink="routerLinkActive"
                  [isActive]="custLink.isActive"
                  ariaCurrentWhenActive="page"
                  tooltip="Customizations"
                  (click)="navigate.emit()"
                >
                  <lk-icon [icon]="SlidersIcon" class="size-4" />
                  <span>Customizations</span>
                </a>
              </li>

              <li lkSidebarMenuItem>
                <a
                  lkSidebarMenuButton
                  routerLink="/approvals"
                  routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-medium"
                  #apprLink="routerLinkActive"
                  [isActive]="apprLink.isActive"
                  ariaCurrentWhenActive="page"
                  tooltip="Approvals"
                  (click)="navigate.emit()"
                >
                  <lk-icon [icon]="ShieldIcon" class="size-4" />
                  <span>Approvals</span>
                </a>
                @if (store.pendingApprovalCount() > 0) {
                  <lk-sidebar-menu-badge class="bg-primary text-primary-foreground">
                    {{ store.pendingApprovalCount() }}
                  </lk-sidebar-menu-badge>
                }
              </li>
            </ul>
          </lk-sidebar-group>

          <lk-sidebar-group class="group-data-[collapsible=icon]:hidden">
            <lk-sidebar-group-label>Conversations</lk-sidebar-group-label>
            <div class="relative mb-2 px-1">
              <label for="sidebar-thread-search" class="sr-only">Filter conversations</label>
              <lk-icon
                [icon]="SearchIcon"
                class="pointer-events-none absolute top-2 left-3 size-3.5 text-muted-foreground"
              />
              <input
                id="sidebar-thread-search"
                lkSidebarInput
                type="search"
                placeholder="Filter threads..."
                class="pl-7 text-xs"
                [value]="searchQuery()"
                (input)="onSearchInput($event)"
              />
            </div>

            <ul lkSidebarMenu>
              @for (thread of filteredThreads(); track thread.id) {
                <li lkSidebarMenuItem>
                  <a
                    lkSidebarMenuButton
                    [routerLink]="['/chat', thread.id]"
                    [isActive]="store.activeThreadId() === thread.id"
                    (click)="selectThread.emit(thread.id)"
                  >
                    <lk-icon [icon]="MessageCircleIcon" class="size-4 opacity-70" />
                    <span class="truncate">{{ thread.title || thread.id }}</span>
                  </a>
                  <button
                    lkSidebarMenuAction
                    [showOnHover]="true"
                    type="button"
                    [lkDropdownMenuTrigger]="threadMenu"
                    aria-label="Conversation options"
                  >
                    <lk-icon [icon]="MoreIcon" class="size-4" />
                    <span class="sr-only">Conversation options</span>
                  </button>
                  <ng-template #threadMenu>
                    <lk-dropdown-menu-content class="w-44 rounded-lg">
                      <button
                        type="button"
                        lkDropdownMenuItem
                        (click)="selectThread.emit(thread.id)"
                      >
                        <lk-icon [icon]="MessageSquareIcon" class="size-4 text-muted-foreground" />
                        <span>Open Chat</span>
                      </button>
                      <button
                        type="button"
                        lkDropdownMenuItem
                        (click)="exportThread.emit(thread)"
                      >
                        <lk-icon [icon]="DownloadIcon" class="size-4 text-muted-foreground" />
                        <span>Export Markdown</span>
                      </button>
                      <lk-dropdown-menu-separator />
                      <button
                        type="button"
                        lkDropdownMenuItem
                        variant="destructive"
                        (click)="deleteThread.emit(thread)"
                      >
                        <lk-icon [icon]="Trash2Icon" class="size-4" />
                        <span>Delete</span>
                      </button>
                    </lk-dropdown-menu-content>
                  </ng-template>
                </li>
              } @empty {
                <li class="px-2 py-2 text-xs text-muted-foreground">
                  {{ searchQuery() ? 'No matching threads.' : 'No conversations yet.' }}
                </li>
              }
            </ul>

            <ul lkSidebarMenu class="mt-1">
              <li lkSidebarMenuItem>
                <a
                  lkSidebarMenuButton
                  routerLink="/history"
                  routerLinkActive="bg-sidebar-accent text-sidebar-accent-foreground font-medium"
                  #histLink="routerLinkActive"
                  [isActive]="histLink.isActive"
                  ariaCurrentWhenActive="page"
                  class="text-muted-foreground hover:text-foreground"
                  (click)="navigate.emit()"
                >
                  <lk-icon [icon]="HistoryIcon" class="size-4" />
                  <span>All history</span>
                </a>
              </li>
            </ul>
          </lk-sidebar-group>
        </nav>
      </lk-sidebar-content>

      <lk-sidebar-footer>
        <ul lkSidebarMenu>
          <li lkSidebarMenuItem>
            <button
              lkSidebarMenuButton
              size="lg"
              type="button"
              [lkDropdownMenuTrigger]="footerMenu"
              class="data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
            >
              <lk-avatar class="size-8 rounded-lg">
                <lk-avatar-fallback class="rounded-lg">BC</lk-avatar-fallback>
              </lk-avatar>
              <div class="grid flex-1 text-left text-sm leading-tight">
                <span class="truncate font-medium">Local Daemon</span>
                <span class="truncate text-xs text-muted-foreground">
                  {{ rpc.connected() ? 'Connected · loopback' : 'Disconnected' }}
                </span>
              </div>
              <lk-icon [icon]="ChevronsIcon" class="ml-auto size-4" />
            </button>
            <ng-template #footerMenu>
              <lk-dropdown-menu-content class="min-w-56 rounded-lg">
                <lk-dropdown-menu-label class="p-0 font-normal">
                  <div class="flex items-center gap-2 px-2 py-1.5 text-left text-sm">
                    <lk-avatar class="size-8 rounded-lg">
                      <lk-avatar-fallback class="rounded-lg">BC</lk-avatar-fallback>
                    </lk-avatar>
                    <div class="grid flex-1 text-left text-sm leading-tight">
                      <span class="truncate font-medium">BuddhiAI CLI</span>
                      <span class="truncate text-xs text-muted-foreground">
                        {{ store.systemInfo()?.active_backend ?? 'local' }} runtime
                      </span>
                    </div>
                  </div>
                </lk-dropdown-menu-label>
                <lk-dropdown-menu-separator />
                <a
                  lkDropdownMenuItem
                  routerLink="/usage"
                  routerLinkActive="bg-accent text-accent-foreground font-medium"
                  (click)="navigate.emit()"
                >
                  <lk-icon [icon]="BarChart3Icon" class="size-4 text-muted-foreground" />
                  <span>Usage</span>
                </a>
                <a
                  lkDropdownMenuItem
                  routerLink="/settings"
                  routerLinkActive="bg-accent text-accent-foreground font-medium"
                  (click)="navigate.emit()"
                >
                  <lk-icon [icon]="SettingsIcon" class="size-4 text-muted-foreground" />
                  <span>Settings</span>
                </a>
                <a
                  lkDropdownMenuItem
                  routerLink="/system-info"
                  routerLinkActive="bg-accent text-accent-foreground font-medium"
                  (click)="navigate.emit()"
                >
                  <lk-icon [icon]="InfoIcon" class="size-4 text-muted-foreground" />
                  <span>System Info</span>
                </a>
              </lk-dropdown-menu-content>
            </ng-template>
          </li>
        </ul>
      </lk-sidebar-footer>
      <button lkSidebarRail aria-label="Toggle sidebar"></button>
    </lk-sidebar>
  `,
})
export class AppSidebarComponent {
  protected readonly store = inject(WorkspaceStoreService);
  protected readonly rpc = inject(RpcClientService);

  readonly newChat = output<void>();
  readonly selectThread = output<string>();
  readonly exportThread = output<ThreadSummary>();
  readonly deleteThread = output<ThreadSummary>();
  readonly navigate = output<void>();

  protected readonly searchQuery = signal('');

  protected readonly workspaceLabel = computed(() => {
    const ws = this.store.systemInfo()?.workspace;
    if (!ws) return 'Local Agent';
    const parts = ws.split(/[\\/]/).filter(Boolean);
    return parts[parts.length - 1] ?? 'Local Agent';
  });

  protected readonly filteredThreads = computed(() => {
    const q = this.searchQuery().trim().toLowerCase();
    const list = this.store.threads();
    const filtered = q
      ? list.filter((t) => (t.title || t.id).toLowerCase().includes(q))
      : list;
    return filtered.slice(0, 12);
  });

  protected onSearchInput(event: Event): void {
    this.searchQuery.set((event.target as HTMLInputElement).value);
  }

  protected readonly BarChart3Icon = LucideBarChart3;
  protected readonly ChevronsIcon = LucideChevronsUpDown;
  protected readonly ClockIcon = LucideClock;
  protected readonly CpuIcon = LucideCpu;
  protected readonly DownloadIcon = LucideDownload;
  protected readonly GitBranchIcon = LucideGitBranch;
  protected readonly HistoryIcon = LucideHistory;
  protected readonly InfoIcon = LucideInfo;
  protected readonly MessageCircleIcon = LucideMessageCircle;
  protected readonly MessageSquareIcon = LucideMessageSquare;
  protected readonly MoreIcon = LucideMoreHorizontal;
  protected readonly PlusCircleIcon = LucidePlusCircle;
  protected readonly SearchIcon = LucideSearch;
  protected readonly SettingsIcon = LucideSettings;
  protected readonly ShieldIcon = LucideShieldCheck;
  protected readonly SlidersIcon = LucideSlidersHorizontal;
  protected readonly TargetIcon = LucideTarget;
  protected readonly Trash2Icon = LucideTrash2;
}
