import { Component, OnInit, inject } from '@angular/core';
import { LucideRefreshCw, LucideRotateCcw } from '@lucide/angular';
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
import { TicketAuthService } from '../../core/auth/ticket-auth.service';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { AppHeaderComponent } from '../shell/app-header.component';

@Component({
  selector: 'app-system-info-page',
  imports: [
    LucideRefreshCw,
    LucideRotateCcw,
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
  ],
  host: {
    class: 'flex h-full min-h-0 flex-col bg-background text-foreground',
  },
  template: `
    <app-header pageTitle="System Info" />

    <div class="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
      <div class="mx-auto flex max-w-4xl flex-col gap-6">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div class="space-y-1">
            <h1 class="text-2xl font-semibold tracking-tight">System Info</h1>
            <p class="text-sm text-muted-foreground">
              Daemon health, LiteRT-LM binary status, and desktop sidecar diagnostics.
            </p>
          </div>
          <button lkButton type="button" variant="outline" size="sm" (click)="refreshAll()">
            <svg lucideRefreshCw class="size-4" aria-hidden="true" />
            Refresh
          </button>
        </div>

        @if (rpc.draining()) {
          <lk-alert variant="destructive" role="alert">
            <div lkAlertTitle>Daemon is draining</div>
            <div lkAlertDescription>
              Wait for active operations to complete before restarting.
            </div>
          </lk-alert>
        }

        @if (auth.sidecarStatus(); as sidecar) {
          <section lkCard>
            <div lkCardHeader>
              <div class="flex flex-wrap items-center justify-between gap-2">
                <h2 lkCardTitle>Desktop Sidecar</h2>
                <span
                  lkBadge
                  [variant]="sidecar.state === 'ready' ? 'secondary' : sidecar.state === 'crashed' ? 'destructive' : 'outline'"
                >
                  {{ sidecar.state }}
                </span>
              </div>
              <p lkCardDescription class="font-mono text-xs">{{ sidecar.daemon_url }}</p>
            </div>
            <div lkCardContent class="flex flex-wrap items-center justify-between gap-3 text-xs">
              @if (sidecar.last_error) {
                <span class="text-destructive">{{ sidecar.last_error }}</span>
              } @else {
                <span class="text-muted-foreground">Generation {{ sidecar.generation }}</span>
              }
              <button lkButton type="button" size="sm" (click)="restartSidecar()">
                <svg lucideRotateCcw class="size-3.5" aria-hidden="true" />
                Restart Sidecar
              </button>
            </div>
          </section>
        }

        <section lkCard>
          <div lkCardHeader>
            <div class="flex flex-wrap items-center justify-between gap-2">
              <h2 lkCardTitle>Daemon &amp; Runtime</h2>
              @if (store.daemonHealth(); as h) {
                <span lkBadge [variant]="h.ok === false || h.draining ? 'destructive' : 'secondary'">
                  {{ h.status || (h.ok ? 'healthy' : 'unknown') }}
                </span>
              }
            </div>
          </div>
          <div lkCardContent>
            @if (store.systemInfo(); as info) {
              <dl class="grid grid-cols-1 gap-4 text-xs sm:grid-cols-2">
                <div><dt class="text-muted-foreground">Version</dt><dd class="mt-0.5 font-mono">{{ info.version }}</dd></div>
                <div><dt class="text-muted-foreground">Daemon URL</dt><dd class="mt-0.5 font-mono">{{ info.daemon }}</dd></div>
                <div><dt class="text-muted-foreground">Workspace</dt><dd class="mt-0.5 font-mono break-all">{{ info.workspace }}</dd></div>
                <div><dt class="text-muted-foreground">BUDDHI_HOME</dt><dd class="mt-0.5 font-mono break-all">{{ info.buddhi_home }}</dd></div>
                <div><dt class="text-muted-foreground">Active Backend</dt><dd class="mt-0.5 font-mono">{{ info.active_backend }}</dd></div>
                <div>
                  <dt class="text-muted-foreground">LiteRT-LM Health</dt>
                  <dd class="mt-0.5">
                    <span lkBadge [variant]="info.litert_healthy ? 'secondary' : 'destructive'">
                      {{ info.litert_healthy ? 'Healthy' : 'Offline' }}
                    </span>
                  </dd>
                </div>
              </dl>
            } @else {
              <p class="text-sm text-muted-foreground">Connect to the daemon to inspect system diagnostics.</p>
            }
          </div>
        </section>
      </div>
    </div>
  `,
})
export class SystemInfoPageComponent implements OnInit {
  protected readonly auth = inject(TicketAuthService);
  protected readonly store = inject(WorkspaceStoreService);
  protected readonly rpc = inject(RpcClientService);

  ngOnInit(): void {
    void this.refreshAll();
  }

  protected async refreshAll(): Promise<void> {
    await Promise.all([
      this.store.refreshSystemInfo(),
      this.store.refreshHealth(),
      this.auth.refreshSidecarStatus(),
    ]);
  }

  protected async restartSidecar(): Promise<void> {
    await this.auth.restartSidecar();
    await this.refreshAll();
  }
}
