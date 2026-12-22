import { Component, inject, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { ThemeService } from './core/state/theme.service';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.html',
})
export class App {
  protected readonly theme = inject(ThemeService);
  protected readonly announcer = signal('');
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
}
