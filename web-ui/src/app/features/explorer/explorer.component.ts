import { ChangeDetectionStrategy, Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { LkSkeleton } from '../../components/ui/skeleton';
import { DaemonRpcService } from '../../core/rpc/daemon-rpc.service';
import type { GraphEdge, GraphNode, MemoryNote } from '../../core/rpc/rpc.types';

const NODE_KINDS = ['all', 'code_symbol', 'file', 'tool', 'skill', 'agent', 'workflow'] as const;

@Component({
  selector: 'app-explorer',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, LkSkeleton],
  template: `
    <div class="mx-auto flex max-w-6xl flex-col gap-5">
      <div>
        <h1 class="m-0 font-sans text-2xl font-bold tracking-tight">Memory &amp; Graph Explorer</h1>
        <p class="mt-1 text-sm text-muted-foreground">
          Browse projected code/capability graph nodes and linked A-MEM memory notes.
        </p>
      </div>

      <div role="tablist" aria-label="Explorer sections" class="flex gap-2 border-b border-border">
        <button
          id="tab-graph"
          type="button"
          role="tab"
          [attr.aria-selected]="activeTab() === 'graph'"
          aria-controls="panel-graph"
          [attr.tabindex]="activeTab() === 'graph' ? 0 : -1"
          (click)="selectTab('graph')"
          (keydown)="onTabKeydown($event)"
          class="cursor-pointer border-b-2 px-4 py-2 text-sm font-medium transition-colors"
          [class.border-primary]="activeTab() === 'graph'"
          [class.text-foreground]="activeTab() === 'graph'"
          [class.border-transparent]="activeTab() !== 'graph'"
          [class.text-muted-foreground]="activeTab() !== 'graph'"
        >
          Graph Nodes
        </button>
        <button
          id="tab-memory"
          type="button"
          role="tab"
          [attr.aria-selected]="activeTab() === 'memory'"
          aria-controls="panel-memory"
          [attr.tabindex]="activeTab() === 'memory' ? 0 : -1"
          (click)="selectTab('memory')"
          (keydown)="onTabKeydown($event)"
          class="cursor-pointer border-b-2 px-4 py-2 text-sm font-medium transition-colors"
          [class.border-primary]="activeTab() === 'memory'"
          [class.text-foreground]="activeTab() === 'memory'"
          [class.border-transparent]="activeTab() !== 'memory'"
          [class.text-muted-foreground]="activeTab() !== 'memory'"
        >
          A-MEM Notes
        </button>
      </div>

      @if (activeTab() === 'graph') {
        <section
          id="panel-graph"
          role="tabpanel"
          aria-labelledby="tab-graph"
          class="flex flex-col gap-4"
        >
          <div class="flex flex-wrap items-end gap-3">
            <div class="flex min-w-56 flex-1 flex-col gap-1">
              <label for="graph-search" class="text-xs font-medium">Search graph nodes</label>
              <input
                id="graph-search"
                type="search"
                [ngModel]="graphQuery()"
                (ngModelChange)="graphQuery.set($event)"
                placeholder="Search symbol, file, tool, or skill..."
                class="min-h-9 rounded-md border border-border bg-input px-3 text-sm text-foreground"
              />
            </div>

            <div class="flex flex-col gap-1">
              <label for="graph-kind" class="text-xs font-medium">Kind</label>
              <select
                id="graph-kind"
                [ngModel]="kindFilter()"
                (ngModelChange)="kindFilter.set($event); loadGraph()"
                class="min-h-9 rounded-md border border-border bg-input px-3 text-sm text-foreground"
              >
                @for (k of nodeKinds; track k) {
                  <option [value]="k">{{ k }}</option>
                }
              </select>
            </div>

            <button
              type="button"
              (click)="loadGraph()"
              class="min-h-9 cursor-pointer rounded-md bg-primary px-4 text-xs font-semibold text-primary-foreground"
            >
              Search
            </button>
          </div>

          @if (loading()) {
            <div
              aria-busy="true"
              aria-label="Loading graph nodes"
              class="flex flex-col gap-2 rounded-lg border border-border bg-card p-4"
            >
              @for (i of [1, 2, 3, 4]; track i) {
                <lk-skeleton class="h-8 w-full" />
              }
            </div>
          } @else if (errorMsg()) {
            <p role="alert" class="text-sm text-destructive">{{ errorMsg() }}</p>
          } @else if (nodes().length === 0) {
            <p class="rounded-lg border border-border bg-card p-6 text-sm text-muted-foreground">
              No graph nodes matched your query.
            </p>
          } @else {
            <div class="grid gap-4 lg:grid-cols-3">
              <div class="overflow-x-auto rounded-lg border border-border bg-card lg:col-span-2">
                <table class="w-full border-collapse text-left text-xs">
                  <caption class="sr-only">
                    Projected graph nodes
                  </caption>
                  <thead>
                    <tr class="border-b border-border bg-muted text-muted-foreground">
                      <th scope="col" class="px-3 py-2 font-semibold">Name</th>
                      <th scope="col" class="px-3 py-2 font-semibold">Kind</th>
                      <th scope="col" class="px-3 py-2 font-semibold">Summary</th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (node of nodes(); track node.id) {
                      <tr class="border-b border-border last:border-b-0">
                        <td class="px-3 py-2 font-medium">
                          <button
                            type="button"
                            (click)="selectNode(node)"
                            class="cursor-pointer text-left text-accent-foreground hover:underline"
                          >
                            {{ node.name }}
                          </button>
                        </td>
                        <td class="px-3 py-2">{{ node.kind }}</td>
                        <td class="max-w-xs truncate px-3 py-2 text-muted-foreground">
                          {{ node.summary }}
                        </td>
                      </tr>
                    }
                  </tbody>
                </table>
              </div>

              <aside
                aria-label="Connected edges"
                class="rounded-lg border border-border bg-card p-4"
              >
                <h2 class="m-0 font-sans text-sm font-semibold">
                  Edges{{ selectedNode() ? ': ' + selectedNode()!.name : '' }}
                </h2>
                @if (!selectedNode()) {
                  <p class="mt-2 text-xs text-muted-foreground">
                    Select a node to inspect connected edges.
                  </p>
                } @else if (selectedEdges().length === 0) {
                  <p class="mt-2 text-xs text-muted-foreground">No connected edges.</p>
                } @else {
                  <ul class="mt-3 flex list-none flex-col gap-2 p-0 text-xs">
                    @for (edge of selectedEdges(); track $index) {
                      <li class="rounded-sm border border-border bg-background p-2">
                        <span class="font-semibold">{{ edge.relation }}</span>:
                        {{ edge.source_id }} → {{ edge.target_id }}
                      </li>
                    }
                  </ul>
                }
              </aside>
            </div>
          }
        </section>
      } @else {
        <section
          id="panel-memory"
          role="tabpanel"
          aria-labelledby="tab-memory"
          class="flex flex-col gap-4"
        >
          <div class="flex flex-wrap items-end gap-3">
            <div class="flex min-w-56 flex-1 flex-col gap-1">
              <label for="memory-search" class="text-xs font-medium">Search A-MEM notes</label>
              <input
                id="memory-search"
                type="search"
                [ngModel]="memoryQuery()"
                (ngModelChange)="memoryQuery.set($event)"
                placeholder="Search decisions, verifications, keywords..."
                class="min-h-9 rounded-md border border-border bg-input px-3 text-sm text-foreground"
              />
            </div>

            <label class="inline-flex min-h-9 cursor-pointer items-center gap-2 text-xs">
              <input
                type="checkbox"
                [ngModel]="includeArchival()"
                (ngModelChange)="includeArchival.set($event); loadMemory()"
              />
              <span>Include archival</span>
            </label>

            <button
              type="button"
              (click)="loadMemory()"
              class="min-h-9 cursor-pointer rounded-md bg-primary px-4 text-xs font-semibold text-primary-foreground"
            >
              Search
            </button>
          </div>

          @if (loading()) {
            <div
              aria-busy="true"
              aria-label="Loading memory notes"
              class="flex flex-col gap-3"
            >
              @for (i of [1, 2, 3]; track i) {
                <div class="flex flex-col gap-2 rounded-lg border border-border bg-card p-4">
                  <lk-skeleton class="h-4 w-48" />
                  <lk-skeleton class="h-12 w-full" />
                </div>
              }
            </div>
          } @else if (errorMsg()) {
            <p role="alert" class="text-sm text-destructive">{{ errorMsg() }}</p>
          } @else if (notes().length === 0) {
            <p class="rounded-lg border border-border bg-card p-6 text-sm text-muted-foreground">
              No memory notes found.
            </p>
          } @else {
            <ul class="flex list-none flex-col gap-3 p-0">
              @for (note of notes(); track note.id) {
                <li class="rounded-lg border border-border bg-card p-4 text-card-foreground">
                  <div class="flex flex-wrap items-center justify-between gap-2">
                    <p class="m-0 font-sans text-sm font-semibold">
                      {{ note.context_description || note.id }}
                    </p>
                    <div class="flex flex-wrap gap-1.5 text-xs">
                      @if (note.metadata.superseded_by) {
                        <span class="rounded-sm border border-border bg-muted px-2 py-0.5">
                          Superseded by {{ note.metadata.superseded_by }}
                        </span>
                      }
                      <span class="rounded-sm border border-border bg-background px-2 py-0.5">
                        {{ note.metadata.source_type || note.source }}
                      </span>
                    </div>
                  </div>
                  <p class="mt-2 max-w-[65ch] text-xs whitespace-pre-wrap text-foreground">
                    {{ note.content }}
                  </p>
                  <div class="mt-3 flex flex-wrap gap-1.5 text-xs">
                    @for (kw of note.metadata.keywords || []; track kw) {
                      <span class="rounded-sm bg-accent px-2 py-0.5 text-accent-foreground">
                        {{ kw }}
                      </span>
                    }
                    @for (tag of note.metadata.tags || []; track tag) {
                      <span class="rounded-sm border border-border px-2 py-0.5">#{{ tag }}</span>
                    }
                    @for (linkId of note.metadata.linked_note_ids || []; track linkId) {
                      <button
                        type="button"
                        (click)="memoryQuery.set(linkId); loadMemory()"
                        class="cursor-pointer rounded-sm border border-border bg-background px-2 py-0.5 text-accent-foreground hover:underline"
                      >
                        link:{{ linkId }}
                      </button>
                    }
                  </div>
                </li>
              }
            </ul>
          }
        </section>
      }
    </div>
  `,
})
export class ExplorerComponent implements OnInit {
  private readonly rpc = inject(DaemonRpcService);

  protected readonly nodeKinds = NODE_KINDS;
  protected readonly activeTab = signal<'graph' | 'memory'>('graph');
  protected readonly graphQuery = signal('');
  protected readonly kindFilter = signal<string>('all');
  protected readonly memoryQuery = signal('');
  protected readonly includeArchival = signal(false);

  protected readonly loading = signal(false);
  protected readonly errorMsg = signal<string | null>(null);
  protected readonly nodes = signal<GraphNode[]>([]);
  protected readonly edges = signal<GraphEdge[]>([]);
  protected readonly selectedNode = signal<GraphNode | null>(null);
  protected readonly notes = signal<MemoryNote[]>([]);

  protected selectedEdges(): GraphEdge[] {
    const sel = this.selectedNode();
    if (!sel) return [];
    return this.edges().filter((e) => e.source_id === sel.id || e.target_id === sel.id);
  }

  ngOnInit(): void {
    void this.loadGraph();
  }

  protected selectTab(tab: 'graph' | 'memory'): void {
    this.activeTab.set(tab);
    if (tab === 'graph') {
      void this.loadGraph();
    } else {
      void this.loadMemory();
    }
  }

  protected onTabKeydown(event: KeyboardEvent): void {
    if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      event.preventDefault();
      this.selectTab(this.activeTab() === 'graph' ? 'memory' : 'graph');
    }
  }

  protected selectNode(node: GraphNode): void {
    this.selectedNode.set(node);
  }

  protected async loadGraph(): Promise<void> {
    this.loading.set(true);
    this.errorMsg.set(null);
    try {
      const kind = this.kindFilter() === 'all' ? undefined : this.kindFilter();
      const res = await this.rpc.queryGraph(this.graphQuery(), kind, 50);
      this.nodes.set(res.nodes ?? []);
      this.edges.set(res.edges ?? []);
      this.selectedNode.set(null);
    } catch (err) {
      this.errorMsg.set(err instanceof Error ? err.message : 'Failed to query graph');
    } finally {
      this.loading.set(false);
    }
  }

  protected async loadMemory(): Promise<void> {
    this.loading.set(true);
    this.errorMsg.set(null);
    try {
      const res = await this.rpc.searchMemory(this.memoryQuery(), {
        includeArchival: this.includeArchival(),
        includeSuperseded: true,
        topK: 50,
      });
      this.notes.set(res.notes ?? []);
    } catch (err) {
      this.errorMsg.set(err instanceof Error ? err.message : 'Failed to search memory');
    } finally {
      this.loading.set(false);
    }
  }
}
