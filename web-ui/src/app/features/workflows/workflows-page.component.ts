import { Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RpcClientService } from '../../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkBadgeComponent } from '../../components/ui/badge.component';
import { LkButtonComponent } from '../../components/ui/button.component';
import { LkCardComponent } from '../../components/ui/card.component';

@Component({
  selector: 'app-workflows-page',
  imports: [FormsModule, LkCardComponent, LkButtonComponent, LkBadgeComponent],
  template: `
    <div class="space-y-4">
      <header class="flex items-center justify-between">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">Paper2Code Workflows</h1>
          <p class="text-xs text-[var(--muted-foreground)]">ingest_spec → plan_architecture → extract_components → generate_code → verify</p>
        </div>
        <lk-button variant="outline" size="sm" (click)="store.refreshWorkflows()">Refresh</lk-button>
      </header>

      <lk-card heading="Start Paper2Code Run">
        <form class="flex flex-col gap-2 sm:flex-row sm:items-center" (ngSubmit)="startRun()">
          <label for="wf-title" class="sr-only">Workflow title</label>
          <input
            id="wf-title"
            name="title"
            [(ngModel)]="title"
            placeholder="Paper or spec title..."
            class="flex-1 rounded-md border bg-[var(--input)] px-3 py-2 text-sm"
          />
          <label class="flex items-center gap-1.5 text-xs text-[var(--muted-foreground)]">
            <input type="checkbox" name="dryRun" [(ngModel)]="dryRun" />
            Dry run
          </label>
          <lk-button type="submit" variant="primary" [disabled]="!title.trim()">Run Pipeline</lk-button>
        </form>
      </lk-card>

      <div class="grid gap-3">
        @for (wf of store.workflows(); track wf.id) {
          <lk-card [heading]="wf.title">
            <div class="flex flex-wrap items-center gap-2 text-xs">
              <lk-badge [tone]="wf.status === 'completed' ? 'accent' : 'neutral'">{{ wf.status }}</lk-badge>
              <span>Stage: <code>{{ wf.current_stage ?? 'pending' }}</code></span>
            </div>
          </lk-card>
        } @empty {
          <lk-card heading="No workflow runs yet">
            <p class="text-sm text-[var(--muted-foreground)]">Start a Paper2Code pipeline above or via <code>buddhi workflow run</code>.</p>
          </lk-card>
        }
      </div>
    </div>
  `,
})
export class WorkflowsPageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);
  protected title = '';
  protected dryRun = false;

  ngOnInit(): void {
    void this.store.refreshWorkflows();
  }

  protected async startRun(): Promise<void> {
    if (!this.rpc.connected() || !this.title.trim()) return;
    await this.rpc.call('workflow/run', { title: this.title.trim(), dry_run: this.dryRun });
    this.title = '';
    await this.store.refreshWorkflows();
  }
}
