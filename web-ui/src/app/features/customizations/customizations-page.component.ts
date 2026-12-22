import { Component, OnInit, inject } from '@angular/core';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkBadgeComponent } from '../../components/ui/badge.component';
import { LkButtonComponent } from '../../components/ui/button.component';
import { LkCardComponent } from '../../components/ui/card.component';

@Component({
  selector: 'app-customizations-page',
  imports: [LkCardComponent, LkButtonComponent, LkBadgeComponent],
  template: `
    <div class="space-y-4">
      <header class="flex items-center justify-between">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">Customizations (.agents/)</h1>
          <p class="text-xs text-[var(--muted-foreground)]">Skills, rules, digest-gated hooks, and local stdio MCP servers</p>
        </div>
        <lk-button variant="outline" size="sm" (click)="store.refreshExtensions()">Refresh</lk-button>
      </header>

      <lk-card heading="Hooks Trust Gate">
        @if (store.hooksStatus(); as hk) {
          <div class="flex flex-wrap items-center justify-between gap-2 text-sm">
            <div class="space-y-1">
              <lk-badge [tone]="hk.trusted ? 'accent' : 'danger'">
                {{ hk.has_hooks ? (hk.trusted ? 'Trusted' : 'Untrusted') : 'No hooks.json' }}
              </lk-badge>
              @if (hk.bundle_sha256) {
                <div class="font-mono text-xs text-[var(--muted-foreground)]">SHA-256: {{ hk.bundle_sha256 }}</div>
              }
            </div>
            @if (hk.has_hooks && !hk.trusted) {
              <lk-button variant="primary" size="sm" (click)="trustHooks()">Trust Current Bundle</lk-button>
            }
          </div>
        } @else {
          <p class="text-xs text-[var(--muted-foreground)]">Connect to daemon to inspect workspace hook trust.</p>
        }
      </lk-card>

      <div class="grid gap-4 md:grid-cols-2">
        <lk-card [heading]="'Skills (' + store.skills().length + ')'">
          <ul class="max-h-64 space-y-2 overflow-y-auto text-xs">
            @for (s of store.skills(); track s.path) {
              <li class="rounded border bg-[var(--muted)] p-2">
                <div class="font-semibold">{{ s.name }} <span class="text-[var(--muted-foreground)]">({{ s.scope }})</span></div>
                <div class="text-[var(--muted-foreground)]">{{ s.description }}</div>
              </li>
            } @empty {
              <li class="text-[var(--muted-foreground)]">No skills discovered yet.</li>
            }
          </ul>
        </lk-card>

        <lk-card [heading]="'MCP Servers (' + store.mcpServers().length + ')'">
          <ul class="space-y-2 text-xs">
            @for (srv of store.mcpServers(); track srv.name) {
              <li class="rounded border bg-[var(--muted)] p-2">
                <div class="font-semibold">{{ srv.name }}</div>
                <div class="font-mono text-[var(--muted-foreground)]">{{ srv.command }} {{ srv.args.join(' ') }}</div>
              </li>
            } @empty {
              <li class="text-[var(--muted-foreground)]">No local stdio MCP servers configured.</li>
            }
          </ul>
        </lk-card>
      </div>
    </div>
  `,
})
export class CustomizationsPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);

  ngOnInit(): void {
    void this.store.refreshExtensions();
  }

  protected async trustHooks(): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('hook/trust');
    await this.store.refreshExtensions();
  }
}
