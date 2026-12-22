import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import { ThemeService } from '../../core/state/theme.service';
import { LkButtonComponent } from '../../components/ui/button.component';
import { LkCardComponent } from '../../components/ui/card.component';
import { LkToasterService } from '../../components/ui/toaster.component';

@Component({
  selector: 'app-settings-page',
  imports: [FormsModule, LkCardComponent, LkButtonComponent],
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

      <lk-card heading="LiteRT-LM Runtime Settings">
        <form class="space-y-3 text-xs" (ngSubmit)="saveRuntime()">
          <div class="grid gap-3 sm:grid-cols-3">
            <label class="flex flex-col gap-1">
              <span class="font-medium">Backend</span>
              <select
                name="backend"
                [(ngModel)]="backend"
                class="rounded border bg-[var(--input)] px-2 py-1.5 text-sm text-[var(--foreground)]"
              >
                <option value="gpu">GPU (with CPU fallback)</option>
                <option value="cpu">CPU only</option>
              </select>
            </label>
            <label class="flex flex-col gap-1">
              <span class="font-medium">Default Model File</span>
              <input
                name="modelFile"
                [(ngModel)]="defaultModelFile"
                class="rounded border bg-[var(--input)] px-2 py-1.5 font-mono text-sm text-[var(--foreground)]"
              />
            </label>
            <label class="flex flex-col gap-1">
              <span class="font-medium">Context Budget (tokens)</span>
              <input
                name="contextBudget"
                type="number"
                [(ngModel)]="contextBudget"
                class="rounded border bg-[var(--input)] px-2 py-1.5 font-mono text-sm text-[var(--foreground)]"
              />
            </label>
          </div>
          <lk-button type="submit" variant="primary" size="sm" [disabled]="saving() || !rpc.connected()">
            {{ saving() ? 'Saving...' : 'Save Runtime Settings' }}
          </lk-button>
        </form>
      </lk-card>

      <lk-card heading="Local Privacy">
        <p class="text-sm text-[var(--muted-foreground)]">
          All inference runs locally via LiteRT-LM on <code>127.0.0.1:8080</code>. Cloud telemetry, OAuth, and external API calls are disabled.
        </p>
      </lk-card>
    </div>
  `,
})
export class SettingsPageComponent implements OnInit {
  protected readonly theme = inject(ThemeService);
  protected readonly rpc = inject(RpcClientService);
  private readonly toaster = inject(LkToasterService);

  protected backend = 'gpu';
  protected defaultModelFile = 'gemma-4-E4B-it.litertlm';
  protected contextBudget = 8000;
  protected readonly saving = signal(false);

  ngOnInit(): void {
    void this.loadSettings();
  }

  private async loadSettings(): Promise<void> {
    if (!this.rpc.connected()) return;
    const cfg = await this.rpc.call<{
      litert_backend?: string;
      default_model_file?: string;
      context_budget?: number;
    }>('settings/get');
    if (cfg.litert_backend) this.backend = cfg.litert_backend;
    if (cfg.default_model_file) this.defaultModelFile = cfg.default_model_file;
    if (cfg.context_budget) this.contextBudget = cfg.context_budget;
  }

  protected async saveRuntime(): Promise<void> {
    if (!this.rpc.connected()) return;
    this.saving.set(true);
    try {
      await this.rpc.call('settings/update', {
        litert_backend: this.backend,
        default_model_file: this.defaultModelFile,
        context_budget: Number(this.contextBudget) || 8000,
      });
      this.toaster.push({
        title: 'Runtime settings saved',
        description: `Backend: ${this.backend}, model: ${this.defaultModelFile}`,
        tone: 'info',
      });
    } finally {
      this.saving.set(false);
    }
  }
}
