import { JsonPipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  LucideCircleStop,
  LucideEye,
  LucidePlay,
  LucideRefreshCw,
} from '@lucide/angular';
import { LkBadge } from '../../components/ui/badge';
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
import {
  LkSheet,
  LkSheetContent,
  LkSheetDescription,
  LkSheetHeader,
  LkSheetTitle,
} from '../../components/ui/sheet';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import type { WorkflowRunRecord } from '../../core/rpc/rpc.types';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkToastService } from '../../services/toast.service';
import { AppHeaderComponent } from '../shell/app-header.component';

const STAGES = [
  'ingest_spec',
  'plan_architecture',
  'extract_components',
  'generate_code',
  'verify',
];

@Component({
  selector: 'app-workflows-page',
  imports: [
    FormsModule,
    JsonPipe,
    LucideCircleStop,
    LucideEye,
    LucidePlay,
    LucideRefreshCw,
    AppHeaderComponent,
    LkBadge,
    LkButton,
    LkCard,
    LkCardHeader,
    LkCardTitle,
    LkCardDescription,
    LkCardContent,
    LkInput,
    LkLabel,
    LkSheet,
    LkSheetContent,
    LkSheetHeader,
    LkSheetTitle,
    LkSheetDescription,
  ],
  host: {
    class: 'flex h-full min-h-0 flex-col bg-background text-foreground',
  },
  template: `
    <app-header pageTitle="Workflows" />

    <div class="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
      <div class="mx-auto flex max-w-5xl flex-col gap-6">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div class="space-y-1">
            <h1 class="text-2xl font-semibold tracking-tight">Paper2Code Workflows</h1>
            <p class="text-sm text-muted-foreground">
              Five-stage spec-to-code pipeline tracked in local SQLite.
            </p>
          </div>
          <button lkButton type="button" variant="outline" size="sm" (click)="store.refreshWorkflows()">
            <svg lucideRefreshCw class="size-4" aria-hidden="true" />
            Refresh
          </button>
        </div>

        <section lkCard>
          <div lkCardHeader>
            <h2 lkCardTitle>Start Pipeline Run</h2>
            <p lkCardDescription>Provide a paper/spec title and optional specification source.</p>
          </div>
          <div lkCardContent>
            <form class="space-y-3" (ngSubmit)="startRun()">
              <div class="grid gap-3 sm:grid-cols-2">
                <div class="space-y-1.5">
                  <label lkLabel for="wf-title">Title</label>
                  <input
                    lkInput
                    id="wf-title"
                    name="title"
                    [(ngModel)]="title"
                    placeholder="Paper or spec title..."
                    class="w-full"
                  />
                </div>
                <div class="space-y-1.5">
                  <label lkLabel for="wf-spec">Input Spec Path or Summary</label>
                  <input
                    lkInput
                    id="wf-spec"
                    name="inputSpec"
                    [(ngModel)]="inputSpec"
                    placeholder="docs/spec.md (optional)"
                    class="w-full font-mono text-xs"
                  />
                </div>
              </div>
              <div class="flex flex-wrap items-center justify-between gap-2">
                <label class="flex items-center gap-2 text-xs text-muted-foreground">
                  <input type="checkbox" name="dryRun" [(ngModel)]="dryRun" />
                  Dry run (skip code writes)
                </label>
                <button lkButton type="submit" [disabled]="!title.trim() || !rpc.connected()">
                  <svg lucidePlay class="size-3.5" aria-hidden="true" />
                  Run Pipeline
                </button>
              </div>
            </form>
          </div>
        </section>

        <div class="grid gap-4">
          @for (wf of store.workflows(); track wf.id) {
            <section lkCard>
              <div lkCardHeader>
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <h2 lkCardTitle class="text-base">{{ wf.title }}</h2>
                  <span
                    lkBadge
                    [variant]="wf.status === 'completed' ? 'default' : wf.status === 'failed' || wf.status === 'cancelled' ? 'destructive' : 'secondary'"
                  >
                    {{ wf.status }}
                  </span>
                </div>
                <p lkCardDescription class="font-mono text-xs">{{ wf.id }}</p>
              </div>
              <div lkCardContent class="space-y-3">
                <ol class="grid grid-cols-2 gap-2 text-xs sm:grid-cols-5" aria-label="Pipeline stages">
                  @for (stage of STAGES; track stage) {
                    <li
                      class="rounded-md border px-2 py-1.5 text-center font-mono"
                      [class.border-primary]="wf.current_stage === stage"
                      [class.bg-accent]="wf.current_stage === stage"
                      [class.text-accent-foreground]="wf.current_stage === stage"
                      [class.text-muted-foreground]="wf.current_stage !== stage"
                    >
                      {{ stage }}
                    </li>
                  }
                </ol>
                <div class="flex flex-wrap gap-2">
                  <button lkButton type="button" variant="outline" size="sm" (click)="inspect(wf.id)">
                    <svg lucideEye class="size-3.5" aria-hidden="true" />
                    Details
                  </button>
                  @if (wf.status === 'running' || wf.status === 'pending') {
                    <button lkButton type="button" variant="destructive" size="sm" (click)="cancel(wf.id)">
                      <svg lucideCircleStop class="size-3.5" aria-hidden="true" />
                      Cancel
                    </button>
                  }
                </div>
              </div>
            </section>
          } @empty {
            <section lkCard>
              <div lkCardHeader>
                <h2 lkCardTitle>No workflow runs yet</h2>
                <p lkCardDescription>Start a Paper2Code run above or via <code>buddhi workflow run</code>.</p>
              </div>
            </section>
          }
        </div>
      </div>
    </div>

    <lk-sheet [open]="detailOpen()" (openChange)="detailOpen.set($event)">
      <lk-sheet-content side="right" class="w-[92vw] max-w-lg overflow-y-auto">
        <lk-sheet-header>
          <lk-sheet-title>{{ selectedWorkflow()?.title || 'Workflow Details' }}</lk-sheet-title>
          <lk-sheet-description class="font-mono text-xs">{{ selectedWorkflow()?.id }}</lk-sheet-description>
        </lk-sheet-header>
        @if (selectedWorkflow(); as detail) {
          <div class="mt-4 space-y-3 px-4 pb-6 text-xs">
            <div class="flex gap-2">
              <span lkBadge variant="secondary">{{ detail.status }}</span>
              <span lkBadge variant="outline">{{ detail.current_stage ?? 'pending' }}</span>
            </div>
            <pre class="overflow-auto rounded-md border border-border bg-muted p-3 font-mono">{{ detail.output_summary | json }}</pre>
          </div>
        }
      </lk-sheet-content>
    </lk-sheet>
  `,
})
export class WorkflowsPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  protected readonly rpc = inject(RpcClientService);
  private readonly toast = inject(LkToastService);

  protected readonly STAGES = STAGES;
  protected title = '';
  protected inputSpec = '';
  protected dryRun = false;

  protected readonly detailOpen = signal(false);
  protected readonly selectedWorkflow = signal<WorkflowRunRecord | null>(null);

  ngOnInit(): void {
    void this.store.refreshWorkflows();
  }

  protected async startRun(): Promise<void> {
    if (!this.rpc.connected() || !this.title.trim()) return;
    await this.rpc.call('workflow/run', {
      title: this.title.trim(),
      dry_run: this.dryRun,
      ...(this.inputSpec.trim() ? { input_spec: this.inputSpec.trim() } : {}),
    });
    this.title = '';
    this.inputSpec = '';
    await this.store.refreshWorkflows();
    this.toast.success('Workflow started');
  }

  protected async inspect(workflowId: string): Promise<void> {
    if (!this.rpc.connected()) return;
    const res = await this.rpc.call<WorkflowRunRecord>('workflow/get', { workflow_id: workflowId });
    this.selectedWorkflow.set(res);
    this.detailOpen.set(true);
  }

  protected async cancel(workflowId: string): Promise<void> {
    if (!this.rpc.connected()) return;
    await this.rpc.call('workflow/cancel', { workflow_id: workflowId });
    await this.store.refreshWorkflows();
    this.toast.info('Workflow cancelled');
  }
}
