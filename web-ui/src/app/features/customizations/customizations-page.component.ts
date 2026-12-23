import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { LucideRefreshCw, LucideShieldCheck } from '@lucide/angular';
import { LkAlert, LkAlertDescription, LkAlertTitle } from '../../components/ui/alert';
import { LkBadge } from '../../components/ui/badge';
import { LkButton } from '../../components/ui/button';
import {
  LkCard,
  LkCardContent,
  LkCardDescription,
  LkCardHeader,
  LkCardTitle,
} from '../../components/ui/card';
import { LkInput } from '../../components/ui/input';
import { LkTabs, LkTabsContent, LkTabsList, LkTabsTrigger } from '../../components/ui/tabs';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkToastService } from '../../services/toast.service';
import { AppHeaderComponent } from '../shell/app-header.component';

@Component({
  selector: 'app-customizations-page',
  imports: [
    LucideRefreshCw,
    LucideShieldCheck,
    AppHeaderComponent,
    LkAlert,
    LkAlertTitle,
    LkAlertDescription,
    LkBadge,
    LkButton,
    LkCard,
    LkCardHeader,
    LkCardTitle,
    LkCardDescription,
    LkCardContent,
    LkInput,
    LkTabs,
    LkTabsContent,
    LkTabsList,
    LkTabsTrigger,
  ],
  host: {
    class: 'flex h-full min-h-0 flex-col bg-background text-foreground',
  },
  template: `
    <app-header pageTitle="Customizations" />

    <div class="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
      <div class="mx-auto flex max-w-5xl flex-col gap-6">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div class="space-y-1">
            <h1 class="text-2xl font-semibold tracking-tight">Customizations (.agents/)</h1>
            <p class="text-sm text-muted-foreground">
              Skills, rules, digest-gated hooks, and local stdio MCP servers.
            </p>
          </div>
          <button lkButton type="button" variant="outline" size="sm" (click)="store.refreshExtensions()">
            <svg lucideRefreshCw class="size-4" aria-hidden="true" />
            Refresh
          </button>
        </div>

        <lk-tabs [value]="activeTab()" (valueChange)="activeTab.set($event)" class="space-y-4">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <lk-tabs-list aria-label="Customization categories">
              <button lkTabsTrigger value="skills">Skills ({{ store.skills().length }})</button>
              <button lkTabsTrigger value="rules">Rules ({{ store.rules().length }})</button>
              <button lkTabsTrigger value="hooks">Hooks</button>
              <button lkTabsTrigger value="mcp">MCP ({{ store.mcpServers().length }})</button>
            </lk-tabs-list>
            @if (activeTab() === 'skills' || activeTab() === 'rules') {
              <label for="cust-filter" class="sr-only">Filter customizations</label>
              <input
                lkInput
                id="cust-filter"
                type="search"
                placeholder="Filter by name..."
                class="h-8 w-56 text-xs"
                [value]="filter()"
                (input)="filter.set($any($event.target).value)"
              />
            }
          </div>

          <lk-tabs-content value="skills">
            <div class="grid gap-3 md:grid-cols-2">
              @for (s of filteredSkills(); track s.path) {
                <section lkCard>
                  <div lkCardHeader class="space-y-1">
                    <div class="flex items-center justify-between gap-2">
                      <h2 lkCardTitle class="text-sm font-mono">{{ s.name }}</h2>
                      <span lkBadge variant="outline">{{ s.scope }}</span>
                    </div>
                    <p lkCardDescription class="text-xs">{{ s.description }}</p>
                  </div>
                </section>
              } @empty {
                <p class="text-sm text-muted-foreground">No skills match your filter.</p>
              }
            </div>
          </lk-tabs-content>

          <lk-tabs-content value="rules">
            <div class="grid gap-3 md:grid-cols-2">
              @for (r of filteredRules(); track r.path) {
                <section lkCard>
                  <div lkCardHeader class="space-y-1">
                    <div class="flex items-center justify-between gap-2">
                      <h2 lkCardTitle class="text-sm font-mono">{{ r.name }}</h2>
                      <span lkBadge variant="secondary">{{ r.scope }}</span>
                    </div>
                    <p lkCardDescription class="truncate font-mono text-xs">{{ r.path }}</p>
                  </div>
                </section>
              } @empty {
                <p class="text-sm text-muted-foreground">No rules discovered yet.</p>
              }
            </div>
          </lk-tabs-content>

          <lk-tabs-content value="hooks">
            <section lkCard>
              <div lkCardHeader>
                <h2 lkCardTitle>Hooks Trust Gate</h2>
                <p lkCardDescription>Workspace hooks require explicit SHA-256 digest trust before running.</p>
              </div>
              <div lkCardContent>
                @if (store.hooksStatus(); as hk) {
                  <div class="space-y-3">
                    <lk-alert [variant]="hk.trusted || !hk.has_hooks ? 'default' : 'destructive'">
                      <svg lucideShieldCheck class="size-4" aria-hidden="true" />
                      <div lkAlertTitle>
                        {{ hk.has_hooks ? (hk.trusted ? 'Bundle trusted' : 'Bundle untrusted') : 'No hooks.json found' }}
                      </div>
                      @if (hk.bundle_sha256) {
                        <div lkAlertDescription class="font-mono text-xs break-all">
                          SHA-256: {{ hk.bundle_sha256 }}
                        </div>
                      }
                    </lk-alert>
                    @if (hk.has_hooks && !hk.trusted) {
                      <button lkButton type="button" size="sm" (click)="trustHooks()">
                        Trust Current Bundle
                      </button>
                    }
                  </div>
                } @else {
                  <p class="text-sm text-muted-foreground">Connect to daemon to inspect workspace hook trust.</p>
                }
              </div>
            </section>
          </lk-tabs-content>

          <lk-tabs-content value="mcp">
            <div class="grid gap-3 md:grid-cols-2">
              @for (srv of store.mcpServers(); track srv.name) {
                <section lkCard>
                  <div lkCardHeader class="space-y-1">
                    <div class="flex items-center justify-between gap-2">
                      <h2 lkCardTitle class="text-sm font-mono">{{ srv.name }}</h2>
                      <span lkBadge variant="outline">{{ srv.scope }}</span>
                    </div>
                    <p lkCardDescription class="font-mono text-xs break-all">
                      {{ srv.command }} {{ srv.args.join(' ') }}
                    </p>
                  </div>
                </section>
              } @empty {
                <p class="text-sm text-muted-foreground">No local stdio MCP servers configured.</p>
              }
            </div>
          </lk-tabs-content>
        </lk-tabs>
      </div>
    </div>
  `,
})
export class CustomizationsPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);
  private readonly toast = inject(LkToastService);

  protected readonly activeTab = signal('skills');
  protected readonly filter = signal('');

  protected readonly filteredSkills = computed(() => {
    const q = this.filter().trim().toLowerCase();
    if (!q) return this.store.skills();
    return this.store.skills().filter(
      (s) => s.name.toLowerCase().includes(q) || s.description.toLowerCase().includes(q),
    );
  });

  protected readonly filteredRules = computed(() => {
    const q = this.filter().trim().toLowerCase();
    if (!q) return this.store.rules();
    return this.store.rules().filter((r) => r.name.toLowerCase().includes(q));
  });

  ngOnInit(): void {
    void this.store.refreshExtensions();
  }

  protected async trustHooks(): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('hook/trust');
    await this.store.refreshExtensions();
    this.toast.success('Hooks bundle trusted');
  }
}
