import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { LkButton } from '../../components/ui/button';
import {
  LkCard,
  LkCardContent,
  LkCardDescription,
  LkCardHeader,
  LkCardTitle,
} from '../../components/ui/card';
import { LkInput } from '../../components/ui/input';
import { LkLabel } from '../../components/ui/label';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import { ThemeService } from '../../core/state/theme.service';
import { LkToastService } from '../../services/toast.service';
import { AppHeaderComponent } from '../shell/app-header.component';

@Component({
  selector: 'app-settings-page',
  imports: [
    FormsModule,
    AppHeaderComponent,
    LkButton,
    LkCard,
    LkCardHeader,
    LkCardTitle,
    LkCardDescription,
    LkCardContent,
    LkInput,
    LkLabel,
  ],
  host: {
    class: 'flex h-full min-h-0 flex-col bg-background text-foreground',
  },
  template: `
    <app-header pageTitle="Settings" />

    <div class="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
      <div class="mx-auto flex max-w-3xl flex-col gap-6">
        <div class="space-y-1">
          <h1 class="text-2xl font-semibold tracking-tight">Settings</h1>
          <p class="text-sm text-muted-foreground">
            Appearance and local LiteRT-LM workspace preferences.
          </p>
        </div>

        <section lkCard>
          <div lkCardHeader>
            <h2 lkCardTitle>Color Theme</h2>
            <p lkCardDescription>Choose Light, Dark, or follow your OS preference.</p>
          </div>
          <div lkCardContent class="flex flex-wrap gap-2">
            <button
              lkButton
              type="button"
              [variant]="theme.mode() === 'dark' ? 'default' : 'outline'"
              size="sm"
              (click)="theme.setMode('dark')"
            >
              Dark
            </button>
            <button
              lkButton
              type="button"
              [variant]="theme.mode() === 'light' ? 'default' : 'outline'"
              size="sm"
              (click)="theme.setMode('light')"
            >
              Light
            </button>
            <button
              lkButton
              type="button"
              [variant]="theme.mode() === 'system' ? 'default' : 'outline'"
              size="sm"
              (click)="theme.setMode('system')"
            >
              System
            </button>
          </div>
        </section>

        <section lkCard>
          <div lkCardHeader>
            <h2 lkCardTitle>LiteRT-LM Runtime Settings</h2>
            <p lkCardDescription>Configure local inference backend, model defaults, and token budget.</p>
          </div>
          <div lkCardContent>
            <form class="space-y-4 text-sm" (ngSubmit)="saveRuntime()">
              <div class="grid gap-4 sm:grid-cols-2">
                <div class="space-y-1.5">
                  <label lkLabel for="set-backend">Backend</label>
                  <select
                    id="set-backend"
                    name="backend"
                    [(ngModel)]="backend"
                    class="h-9 w-full rounded-md border border-input bg-background px-3 text-sm text-foreground"
                  >
                    <option value="gpu">GPU (with CPU fallback)</option>
                    <option value="cpu">CPU only</option>
                  </select>
                </div>
                <div class="space-y-1.5">
                  <label lkLabel for="set-budget">Context Budget (tokens)</label>
                  <input
                    lkInput
                    id="set-budget"
                    name="contextBudget"
                    type="number"
                    [(ngModel)]="contextBudget"
                    class="w-full font-mono"
                  />
                </div>
                <div class="space-y-1.5 sm:col-span-2">
                  <label lkLabel for="set-model">Default Model File</label>
                  <input
                    lkInput
                    id="set-model"
                    name="modelFile"
                    [(ngModel)]="defaultModelFile"
                    class="w-full font-mono text-xs"
                  />
                </div>
                <div class="space-y-1.5 sm:col-span-2">
                  <label lkLabel for="set-repo">Default Model Repo</label>
                  <input
                    lkInput
                    id="set-repo"
                    name="modelRepo"
                    [(ngModel)]="defaultModelRepo"
                    placeholder="litert-community/gemma-4-E4B-it"
                    class="w-full font-mono text-xs"
                  />
                </div>
              </div>

              <label class="flex items-center gap-2 text-xs text-muted-foreground">
                <input type="checkbox" name="speculative" [(ngModel)]="speculativeDecoding" />
                Enable speculative decoding (when supported by the active model)
              </label>

              <button lkButton type="submit" size="sm" [disabled]="saving() || !rpc.connected()">
                {{ saving() ? 'Saving...' : 'Save Runtime Settings' }}
              </button>
            </form>
          </div>
        </section>

        <section lkCard>
          <div lkCardHeader>
            <h2 lkCardTitle>Local Privacy</h2>
            <p lkCardDescription>
              All inference runs locally via LiteRT-LM on <code>127.0.0.1:8080</code>. Cloud telemetry, OAuth, and external API calls are disabled.
            </p>
          </div>
        </section>
      </div>
    </div>
  `,
})
export class SettingsPageComponent implements OnInit {
  protected readonly theme = inject(ThemeService);
  protected readonly rpc = inject(RpcClientService);
  private readonly toast = inject(LkToastService);

  protected backend = 'gpu';
  protected defaultModelFile = 'gemma-4-E4B-it.litertlm';
  protected defaultModelRepo = '';
  protected contextBudget = 8000;
  protected speculativeDecoding = false;
  protected readonly saving = signal(false);

  ngOnInit(): void {
    void this.loadSettings();
  }

  private async loadSettings(): Promise<void> {
    if (!this.rpc.connected()) return;
    const cfg = await this.rpc.call<{
      litert_backend?: string;
      default_model_file?: string;
      default_model_repo?: string;
      context_budget?: number;
      litert_speculative_decoding?: boolean;
    }>('settings/get');
    if (cfg.litert_backend) this.backend = cfg.litert_backend;
    if (cfg.default_model_file) this.defaultModelFile = cfg.default_model_file;
    if (cfg.default_model_repo) this.defaultModelRepo = cfg.default_model_repo;
    if (cfg.context_budget) this.contextBudget = cfg.context_budget;
    if (typeof cfg.litert_speculative_decoding === 'boolean') {
      this.speculativeDecoding = cfg.litert_speculative_decoding;
    }
  }

  protected async saveRuntime(): Promise<void> {
    if (!this.rpc.connected()) return;
    this.saving.set(true);
    try {
      await this.rpc.call('settings/update', {
        litert_backend: this.backend,
        default_model_file: this.defaultModelFile,
        ...(this.defaultModelRepo.trim() ? { default_model_repo: this.defaultModelRepo.trim() } : {}),
        context_budget: Number(this.contextBudget) || 8000,
        litert_speculative_decoding: this.speculativeDecoding,
      });
      this.toast.success('Runtime settings saved', {
        description: `Backend: ${this.backend}, model: ${this.defaultModelFile}`,
      });
    } finally {
      this.saving.set(false);
    }
  }
}
