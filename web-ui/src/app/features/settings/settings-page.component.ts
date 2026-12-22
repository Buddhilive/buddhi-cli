import { Component, inject } from '@angular/core';
import { ThemeService } from '../../core/state/theme.service';
import { LkButtonComponent } from '../../components/ui/button.component';
import { LkCardComponent } from '../../components/ui/card.component';

@Component({
  selector: 'app-settings-page',
  imports: [LkCardComponent, LkButtonComponent],
  template: `
    <div class="space-y-4">
      <header>
        <h1 class="text-xl font-semibold tracking-tight">Settings</h1>
        <p class="text-xs text-[var(--muted-foreground)]">Appearance and local workspace preferences</p>
      </header>

      <lk-card heading="Color Theme">
        <div class="flex flex-wrap gap-2">
          <lk-button [variant]="theme.mode() === 'dark' ? 'primary' : 'outline'" size="sm" (click)="theme.setMode('dark')">Dark</lk-button>
          <lk-button [variant]="theme.mode() === 'light' ? 'primary' : 'outline'" size="sm" (click)="theme.setMode('light')">Light</lk-button>
          <lk-button [variant]="theme.mode() === 'system' ? 'primary' : 'outline'" size="sm" (click)="theme.setMode('system')">System</lk-button>
        </div>
      </lk-card>

      <lk-card heading="Local Privacy">
        <p class="text-sm text-[var(--muted-foreground)]">
          All inference runs locally via LiteRT-LM on <code>127.0.0.1:8080</code>. Cloud telemetry, OAuth, and external API calls are disabled.
        </p>
      </lk-card>
    </div>
  `,
})
export class SettingsPageComponent {
  protected readonly theme = inject(ThemeService);
}
