import { Component, OnInit, inject, signal } from '@angular/core';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import type { ModelEntry } from '../../core/rpc/rpc.types';
import { LkBadgeComponent } from '../../components/ui/badge.component';
import { LkButtonComponent } from '../../components/ui/button.component';
import { LkCardComponent } from '../../components/ui/card.component';

@Component({
  selector: 'app-models-page',
  imports: [LkCardComponent, LkButtonComponent, LkBadgeComponent],
  template: `
    <div class="space-y-4">
      <header class="flex items-center justify-between">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">Local Models (LiteRT-LM)</h1>
          <p class="text-xs text-[var(--muted-foreground)]">Strictly local inference via litert-lm serve</p>
        </div>
        <div class="flex gap-2">
          <lk-button variant="outline" size="sm" (click)="refresh()">Refresh</lk-button>
          <lk-button variant="primary" size="sm" (click)="restart()">Restart Runtime</lk-button>
        </div>
      </header>

      <lk-card heading="Runtime Status">
        <div class="flex flex-wrap items-center gap-3 text-sm">
          <lk-badge [tone]="status().healthy ? 'accent' : 'danger'">
            {{ status().healthy ? 'Healthy' : 'Stopped' }}
          </lk-badge>
          <span>Backend: <strong>{{ status().backend }}</strong></span>
          <span>Default: <code>{{ status().default_model }}</code></span>
        </div>
      </lk-card>

      <lk-card heading="Installed Models">
        <ul class="space-y-2 text-sm">
          @for (m of models(); track m.name) {
            <li class="flex flex-wrap items-center justify-between gap-2 rounded border bg-[var(--muted)] px-3 py-2 text-xs">
              <div class="flex flex-wrap items-center gap-2">
                <span class="font-mono font-medium">{{ m.name }}</span>
                @if (m.size) {
                  <lk-badge tone="neutral">{{ m.size }}</lk-badge>
                }
                @if (m.backend) {
                  <lk-badge tone="accent">{{ m.backend }}</lk-badge>
                }
              </div>
              <div class="flex gap-2">
                <lk-button variant="outline" size="sm" (click)="useModel(m.name)">Use</lk-button>
              </div>
            </li>
          } @empty {
            <li class="text-[var(--muted-foreground)]">No local models reported yet.</li>
          }
        </ul>
      </lk-card>
    </div>
  `,
})
export class ModelsPageComponent implements OnInit {
  private readonly rpc = inject(RpcClientService);
  protected readonly models = signal<ModelEntry[]>([]);
  protected readonly status = signal({
    healthy: false,
    backend: 'gpu',
    default_model: 'gemma-4-E4B-it.litertlm',
  });

  ngOnInit(): void {
    void this.refresh();
  }

  protected async refresh(): Promise<void> {
    if (!this.rpc.connected()) return;
    const [st, ls] = await Promise.all([
      this.rpc.call<{ healthy: boolean; backend: string; default_model: string }>('model/status'),
      this.rpc.call<{ models: Array<ModelEntry | string> }>('model/list'),
    ]);
    this.status.set(st);
    const normalized: ModelEntry[] = (ls.models ?? []).map((entry) =>
      typeof entry === 'string'
        ? { name: entry }
        : {
            name: String(entry.name || entry.raw || 'unknown'),
            size: entry.size,
            backend: entry.backend,
            raw: entry.raw,
          },
    );
    this.models.set(normalized);
  }

  protected async useModel(modelName: string): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('model/use', { model: modelName });
    await this.refresh();
  }

  protected async restart(): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('model/restart');
    await this.refresh();
  }
}
