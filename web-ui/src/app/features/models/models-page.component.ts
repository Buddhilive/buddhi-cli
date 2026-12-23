import { JsonPipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  LucideCheck,
  LucideDownload,
  LucideInfo,
  LucideRefreshCw,
  LucideRotateCcw,
  LucideTrash2,
} from '@lucide/angular';
import {
  LkAlertDialog,
  LkAlertDialogAction,
  LkAlertDialogCancel,
  LkAlertDialogContent,
  LkAlertDialogDescription,
  LkAlertDialogFooter,
  LkAlertDialogHeader,
  LkAlertDialogTitle,
} from '../../components/ui/alert-dialog';
import { LkBadge } from '../../components/ui/badge';
import { LkButton } from '../../components/ui/button';
import {
  LkCard,
  LkCardContent,
  LkCardDescription,
  LkCardHeader,
  LkCardTitle,
} from '../../components/ui/card';
import {
  LkDialog,
  LkDialogContent,
  LkDialogDescription,
  LkDialogHeader,
  LkDialogTitle,
} from '../../components/ui/dialog';
import { LkInput } from '../../components/ui/input';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import type { ModelEntry } from '../../core/rpc/rpc.types';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkToastService } from '../../services/toast.service';
import { AppHeaderComponent } from '../shell/app-header.component';

@Component({
  selector: 'app-models-page',
  imports: [
    FormsModule,
    JsonPipe,
    LucideCheck,
    LucideDownload,
    LucideInfo,
    LucideRefreshCw,
    LucideRotateCcw,
    LucideTrash2,
    AppHeaderComponent,
    LkAlertDialog,
    LkAlertDialogContent,
    LkAlertDialogHeader,
    LkAlertDialogTitle,
    LkAlertDialogDescription,
    LkAlertDialogFooter,
    LkAlertDialogCancel,
    LkAlertDialogAction,
    LkBadge,
    LkButton,
    LkCard,
    LkCardHeader,
    LkCardTitle,
    LkCardDescription,
    LkCardContent,
    LkDialog,
    LkDialogContent,
    LkDialogHeader,
    LkDialogTitle,
    LkDialogDescription,
    LkInput,
  ],
  host: {
    class: 'flex h-full min-h-0 flex-col bg-background text-foreground',
  },
  template: `
    <app-header pageTitle="Models" />

    <div class="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
      <div class="mx-auto flex max-w-5xl flex-col gap-6">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div class="space-y-1">
            <h1 class="text-2xl font-semibold tracking-tight">Local Models (LiteRT-LM)</h1>
            <p class="text-sm text-muted-foreground">
              Manage local model files served by <code>litert-lm serve</code> on loopback.
            </p>
          </div>
          <div class="flex gap-2">
            <button lkButton type="button" variant="outline" size="sm" (click)="refresh()">
              <svg lucideRefreshCw class="size-4" aria-hidden="true" />
              Refresh
            </button>
            <button lkButton type="button" size="sm" (click)="restart()">
              <svg lucideRotateCcw class="size-4" aria-hidden="true" />
              Restart Runtime
            </button>
          </div>
        </div>

        <section lkCard>
          <div lkCardHeader>
            <div class="flex flex-wrap items-center justify-between gap-2">
              <h2 lkCardTitle>Runtime Status</h2>
              <span lkBadge [variant]="status().healthy ? 'secondary' : 'destructive'">
                {{ status().healthy ? 'Healthy' : 'Stopped' }}
              </span>
            </div>
            <p lkCardDescription>
              Backend: <strong>{{ status().backend }}</strong> · Default: <code>{{ status().default_model }}</code>
            </p>
          </div>
        </section>

        <section lkCard>
          <div lkCardHeader>
            <h2 lkCardTitle>Pull Local Model</h2>
            <p lkCardDescription>Download a model into local LiteRT-LM storage.</p>
          </div>
          <div lkCardContent>
            <form class="flex flex-col gap-2 sm:flex-row" (ngSubmit)="pullModel()">
              <label for="model-pull-input" class="sr-only">Model name or repo</label>
              <input
                lkInput
                id="model-pull-input"
                name="pullName"
                [(ngModel)]="pullName"
                placeholder="litert-community/gemma-4-E4B-it..."
                class="flex-1 font-mono text-xs"
              />
              <button lkButton type="submit" [disabled]="pulling() || !pullName.trim() || !rpc.connected()">
                <svg lucideDownload class="size-3.5" aria-hidden="true" />
                {{ pulling() ? 'Pulling...' : 'Pull Model' }}
              </button>
            </form>
          </div>
        </section>

        <section lkCard>
          <div lkCardHeader>
            <h2 lkCardTitle>Installed Models ({{ models().length }})</h2>
          </div>
          <div lkCardContent>
            <ul class="space-y-2 text-sm">
              @for (m of models(); track m.name) {
                <li class="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-muted/40 px-3 py-2.5 text-xs">
                  <div class="flex flex-wrap items-center gap-2">
                    <span class="font-mono font-medium">{{ m.name }}</span>
                    @if (m.name === status().default_model) {
                      <span lkBadge variant="default">Active</span>
                    }
                    @if (m.size) {
                      <span lkBadge variant="outline">{{ m.size }}</span>
                    }
                    @if (m.backend) {
                      <span lkBadge variant="secondary">{{ m.backend }}</span>
                    }
                  </div>
                  <div class="flex flex-wrap gap-1.5">
                    <button lkButton type="button" variant="outline" size="sm" (click)="useModel(m.name)">
                      <svg lucideCheck class="size-3.5" aria-hidden="true" />
                      Use
                    </button>
                    <button lkButton type="button" variant="ghost" size="sm" (click)="describe(m.name)">
                      <svg lucideInfo class="size-3.5" aria-hidden="true" />
                      Info
                    </button>
                    <button lkButton type="button" variant="ghost" size="sm" (click)="requestDelete(m.name)">
                      <svg lucideTrash2 class="size-3.5" aria-hidden="true" />
                      Delete
                    </button>
                  </div>
                </li>
              } @empty {
                <li class="text-sm text-muted-foreground">No local models reported yet.</li>
              }
            </ul>
          </div>
        </section>
      </div>
    </div>

    <lk-dialog [open]="describeOpen()" (openChange)="describeOpen.set($event)">
      <lk-dialog-content class="max-w-lg">
        <lk-dialog-header>
          <h2 lkDialogTitle class="font-mono text-sm">{{ describedName() }}</h2>
          <p lkDialogDescription>Model metadata reported by LiteRT-LM.</p>
        </lk-dialog-header>
        <pre class="max-h-72 overflow-auto rounded-md border border-border bg-muted p-3 font-mono text-xs">{{ describedPayload() | json }}</pre>
      </lk-dialog-content>
    </lk-dialog>

    <lk-alert-dialog [open]="deleteOpen()" (openChange)="deleteOpen.set($event)">
      <lk-alert-dialog-content>
        <lk-alert-dialog-header>
          <h2 lkAlertDialogTitle>Delete local model?</h2>
          <p lkAlertDialogDescription>
            Remove <strong class="font-mono">{{ deleteTarget() }}</strong> from local storage.
          </p>
        </lk-alert-dialog-header>
        <lk-alert-dialog-footer>
          <button lkAlertDialogCancel type="button">Cancel</button>
          <button lkAlertDialogAction type="button" variant="destructive" (click)="confirmDelete()">
            Delete
          </button>
        </lk-alert-dialog-footer>
      </lk-alert-dialog-content>
    </lk-alert-dialog>
  `,
})
export class ModelsPageComponent implements OnInit {
  protected readonly rpc = inject(RpcClientService);
  private readonly store = inject(WorkspaceStoreService);
  private readonly toast = inject(LkToastService);

  protected readonly models = signal<ModelEntry[]>([]);
  protected readonly status = signal({
    healthy: false,
    backend: 'gpu',
    default_model: 'gemma-4-E4B-it.litertlm',
  });
  protected pullName = '';
  protected readonly pulling = signal(false);

  protected readonly describeOpen = signal(false);
  protected readonly describedName = signal('');
  protected readonly describedPayload = signal<unknown>(null);

  protected readonly deleteOpen = signal(false);
  protected readonly deleteTarget = signal<string | null>(null);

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
    this.store.activeModelName.set(st.default_model);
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
    this.toast.success('Active model updated', { description: modelName });
    await this.refresh();
  }

  protected async pullModel(): Promise<void> {
    if (!this.rpc.connected() || !this.pullName.trim()) return;
    this.pulling.set(true);
    try {
      await this.rpc.call('model/pull', { model: this.pullName.trim() });
      this.toast.success('Model pulled', { description: this.pullName.trim() });
      this.pullName = '';
      await this.refresh();
    } catch (err) {
      this.toast.error('Pull failed', { description: String(err) });
    } finally {
      this.pulling.set(false);
    }
  }

  protected async describe(modelName: string): Promise<void> {
    if (!this.rpc.connected()) return;
    const info = await this.rpc.call('model/describe', { model: modelName });
    this.describedName.set(modelName);
    this.describedPayload.set(info);
    this.describeOpen.set(true);
  }

  protected requestDelete(modelName: string): void {
    this.deleteTarget.set(modelName);
    this.deleteOpen.set(true);
  }

  protected async confirmDelete(): Promise<void> {
    const target = this.deleteTarget();
    this.deleteOpen.set(false);
    if (!target || !this.rpc.connected()) return;
    await this.rpc.call('model/delete', { model: target });
    this.toast.info('Model deleted', { description: target });
    await this.refresh();
  }

  protected async restart(): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('model/restart');
    this.toast.info('LiteRT-LM runtime restarted');
    await this.refresh();
  }
}
