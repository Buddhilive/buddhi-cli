import { Component, OnInit, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { ApprovalDialogComponent } from './components/approval-dialog.component';
import { ModeToggleComponent } from './components/mode-toggle.component';
import {
  LkSidebarComponent,
  LkSidebarInsetComponent,
  LkSidebarProviderComponent,
} from './components/ui/sidebar.component';
import { LkToasterComponent } from './components/ui/toaster.component';
import { TicketAuthService } from './core/auth/ticket-auth.service';
import { RpcClientService } from './core/rpc/rpc-client.service';
import { A11yAnnouncerService } from './core/state/a11y-announcer.service';
import { ThemeService } from './core/state/theme.service';

@Component({
  selector: 'app-root',
  imports: [
    RouterOutlet,
    RouterLink,
    RouterLinkActive,
    ModeToggleComponent,
    ApprovalDialogComponent,
    LkSidebarProviderComponent,
    LkSidebarComponent,
    LkSidebarInsetComponent,
    LkToasterComponent,
  ],
  templateUrl: './app.html',
})
export class App implements OnInit {
  protected readonly theme = inject(ThemeService);
  protected readonly announcer = inject(A11yAnnouncerService);
  private readonly auth = inject(TicketAuthService);
  private readonly rpc = inject(RpcClientService);

  protected readonly navItems = [
    { path: '/chat', label: 'Chat' },
    { path: '/history', label: 'History' },
    { path: '/models', label: 'Models' },
    { path: '/customizations', label: 'Customizations' },
    { path: '/goals', label: 'Goals' },
    { path: '/workflows', label: 'Workflows' },
    { path: '/automations', label: 'Automations' },
    { path: '/approvals', label: 'Approvals' },
    { path: '/usage', label: 'Usage' },
    { path: '/settings', label: 'Settings' },
    { path: '/system-info', label: 'System Info' },
  ];

  async ngOnInit(): Promise<void> {
    if (typeof window === 'undefined') return;
    await this.auth.subscribeDesktopEvents((token, baseUrl) => {
      this.rpc.connect(token, baseUrl || undefined);
    });
    const token = await this.auth.exchangeTicket();
    if (token) {
      this.rpc.connect(token, this.auth.daemonBaseUrl() || undefined);
    }
  }
}
