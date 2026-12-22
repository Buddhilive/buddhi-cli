import { Component, OnInit, inject } from '@angular/core';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkBadgeComponent } from '../../components/ui/badge.component';
import { LkButtonComponent } from '../../components/ui/button.component';
import { LkCardComponent } from '../../components/ui/card.component';

@Component({
  selector: 'app-system-info-page',
  imports: [LkCardComponent, LkButtonComponent, LkBadgeComponent],
  template: `
    <div class="space-y-4">
      <header class="flex items-center justify-between">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">System Info</h1>
          <p class="text-xs text-[var(--muted-foreground)]">Daemon health, LiteRT-LM binary status, and sidecar diagnostics</p>
        </div>
        <lk-button variant="outline" size="sm" (click)="store.refreshSystemInfo()">Refresh</lk-button>
      </header>

      @if (rpc.draining()) {
        <div role="alert" class="rounded-lg border border-[var(--destructive)] bg-[var(--card)] p-3 text-sm">
          Daemon is draining. Wait for active operations to complete before restarting.
        </div>
      }

      <lk-card heading="Daemon & Runtime">
        @if (store.systemInfo(); as info) {
          <dl class="grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
            <div><dt class="text-[var(--muted-foreground)]">Version</dt><dd class="font-mono">{{ info.version }}</dd></div>
            <div><dt class="text-[var(--muted-foreground)]">Daemon URL</dt><dd class="font-mono">{{ info.daemon }}</dd></div>
            <div><dt class="text-[var(--muted-foreground)]">Workspace</dt><dd class="font-mono">{{ info.workspace }}</dd></div>
            <div><dt class="text-[var(--muted-foreground)]">BUDDHI_HOME</dt><dd class="font-mono">{{ info.buddhi_home }}</dd></div>
            <div><dt class="text-[var(--muted-foreground)]">Backend</dt><dd class="font-mono">{{ info.active_backend }}</dd></div>
            <div>
              <dt class="text-[var(--muted-foreground)]">LiteRT-LM Health</dt>
              <dd><lk-badge [tone]="info.litert_healthy ? 'accent' : 'danger'">{{ info.litert_healthy ? 'Healthy' : 'Offline' }}</lk-badge></dd>
            </div>
          </dl>
        } @else {
          <p class="text-sm text-[var(--muted-foreground)]">Connect to the daemon to inspect system diagnostics.</p>
        }
      </lk-card>
    </div>
  `,
})
export class SystemInfoPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  protected readonly rpc = inject(RpcClientService);

  ngOnInit(): void {
    void this.store.refreshSystemInfo();
  }
}
