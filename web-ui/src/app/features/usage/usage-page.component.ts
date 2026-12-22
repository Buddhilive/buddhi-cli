import { Component, OnInit, computed, inject } from '@angular/core';
import { WorkspaceStoreService } from '../../core/state/workspace-store.service';
import { LkCardComponent } from '../../components/ui/card.component';

@Component({
  selector: 'app-usage-page',
  imports: [LkCardComponent],
  template: `
    <div class="space-y-4">
      <header>
        <h1 class="text-xl font-semibold tracking-tight">Usage</h1>
        <p class="text-xs text-[var(--muted-foreground)]">Local token budget and context pressure (zero cloud spend)</p>
      </header>

      <div class="grid gap-4 md:grid-cols-3">
        <lk-card heading="Threads">
          <div class="text-2xl font-semibold">{{ store.threads().length }}</div>
        </lk-card>
        <lk-card heading="Total Tokens">
          <div class="text-2xl font-semibold">{{ totalTokens() }}</div>
        </lk-card>
        <lk-card heading="Context Budget">
          <div class="text-2xl font-semibold">{{ store.systemInfo()?.context_budget ?? 8000 }}</div>
        </lk-card>
      </div>
    </div>
  `,
})
export class UsagePageComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  protected readonly totalTokens = computed(() =>
    this.store.threads().reduce((acc, t) => acc + (t.token_usage_total ?? 0), 0),
  );

  ngOnInit(): void {
    void this.store.refreshThreads();
    void this.store.refreshSystemInfo();
  }
}
