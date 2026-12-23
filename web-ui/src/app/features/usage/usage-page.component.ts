import { Component, OnInit, computed, inject } from '@angular/core';
import { LkBadge } from '../../components/ui/badge';
import {
  LkCard,
  LkCardContent,
  LkCardDescription,
  LkCardHeader,
  LkCardTitle,
} from '../../components/ui/card';
import { LkProgress } from '../../components/ui/progress';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { AppHeaderComponent } from '../shell/app-header.component';

@Component({
  selector: 'app-usage-page',
  imports: [
    AppHeaderComponent,
    LkBadge,
    LkCard,
    LkCardHeader,
    LkCardTitle,
    LkCardDescription,
    LkCardContent,
    LkProgress,
  ],
  host: {
    class: 'flex h-full min-h-0 flex-col bg-background text-foreground',
  },
  template: `
    <app-header pageTitle="Usage" />

    <div class="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
      <div class="mx-auto flex max-w-4xl flex-col gap-6">
        <div class="space-y-1">
          <h1 class="text-2xl font-semibold tracking-tight">Usage</h1>
          <p class="text-sm text-muted-foreground">
            Local token consumption and context budget across threads (zero cloud spend).
          </p>
        </div>

        <div class="grid gap-4 md:grid-cols-3">
          <section lkCard>
            <div lkCardHeader>
              <p lkCardDescription>Threads</p>
              <h2 lkCardTitle class="text-3xl font-semibold tabular-nums">
                {{ store.threads().length }}
              </h2>
            </div>
          </section>
          <section lkCard>
            <div lkCardHeader>
              <p lkCardDescription>Total Tokens</p>
              <h2 lkCardTitle class="text-3xl font-semibold tabular-nums">
                {{ totalTokens() }}
              </h2>
            </div>
          </section>
          <section lkCard>
            <div lkCardHeader>
              <p lkCardDescription>Per-Turn Context Budget</p>
              <h2 lkCardTitle class="text-3xl font-semibold tabular-nums">
                {{ budget() }}
              </h2>
            </div>
          </section>
        </div>

        <section lkCard>
          <div lkCardHeader>
            <h2 lkCardTitle>Per-Thread Token Breakdown</h2>
            <p lkCardDescription>Sorted by most recent thread activity.</p>
          </div>
          <div lkCardContent class="space-y-3">
            @for (t of store.threads(); track t.id) {
              <div class="space-y-1.5 text-xs">
                <div class="flex items-center justify-between gap-2">
                  <span class="min-w-0 flex-1 truncate font-medium">{{ t.title || t.id }}</span>
                  <span lkBadge variant="outline" class="tabular-nums">{{ t.token_usage_total }} tok</span>
                </div>
                <lk-progress [value]="percentOfBudget(t.token_usage_total)" class="h-1.5" />
              </div>
            } @empty {
              <p class="text-sm text-muted-foreground">No thread usage recorded yet.</p>
            }
          </div>
        </section>
      </div>
    </div>
  `,
})
export class UsagePageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  protected readonly budget = computed(() => this.store.systemInfo()?.context_budget ?? 8000);
  protected readonly totalTokens = computed(() =>
    this.store.threads().reduce((acc, t) => acc + (t.token_usage_total ?? 0), 0),
  );

  ngOnInit(): void {
    void this.store.refreshThreads();
    void this.store.refreshSystemInfo();
  }

  protected percentOfBudget(tokens: number): number {
    return Math.min(100, Math.round((tokens / Math.max(1, this.budget())) * 100));
  }
}
