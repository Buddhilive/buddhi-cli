import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  LucideFileCode,
  LucideGitCompare,
  LucideLayers,
  LucidePlay,
  LucideRefreshCw,
  LucideTerminal,
} from '@lucide/angular';
import { LkBadge } from '../../../components/ui/badge';
import { LkButton } from '../../../components/ui/button';
import { LkInput } from '../../../components/ui/input';
import { LkTabs, LkTabsContent, LkTabsList, LkTabsTrigger } from '../../../components/ui/tabs';
import { RpcClientService } from '../../../core/rpc/rpc-client.service';
import { WorkspaceStoreService } from '../../../core/state/workspace-store.service';

@Component({
  selector: 'app-review-inspector',
  imports: [
    FormsModule,
    LucideFileCode,
    LucideGitCompare,
    LucideLayers,
    LucidePlay,
    LucideRefreshCw,
    LucideTerminal,
    LkBadge,
    LkButton,
    LkInput,
    LkTabs,
    LkTabsContent,
    LkTabsList,
    LkTabsTrigger,
  ],
  host: {
    class: 'flex h-full min-h-0 flex-col border-l border-border bg-card',
  },
  template: `
    <lk-tabs
      [value]="activeTab()"
      (valueChange)="activeTab.set($event)"
      class="flex min-h-0 flex-1 flex-col gap-0"
    >
      <div class="shrink-0 border-b border-border px-2">
        <lk-tabs-list variant="line" class="h-10 w-full justify-start" aria-label="Workspace inspector views">
          <button lkTabsTrigger value="changes" class="gap-1 px-2 text-xs">
            <svg lucideGitCompare class="size-3.5" aria-hidden="true" />
            Changes
          </button>
          <button lkTabsTrigger value="files" class="gap-1 px-2 text-xs">
            <svg lucideFileCode class="size-3.5" aria-hidden="true" />
            Files
          </button>
          <button lkTabsTrigger value="terminal" class="gap-1 px-2 text-xs">
            <svg lucideTerminal class="size-3.5" aria-hidden="true" />
            Terminal
          </button>
          <button lkTabsTrigger value="context" class="gap-1 px-2 text-xs">
            <svg lucideLayers class="size-3.5" aria-hidden="true" />
            Context
          </button>
        </lk-tabs-list>
      </div>

      <lk-tabs-content value="changes" class="flex min-h-0 flex-1 flex-col overflow-auto p-3 space-y-3">
        <div class="flex items-center justify-between gap-2">
          <h2 class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Git Status</h2>
          <button lkButton type="button" variant="outline" size="sm" (click)="loadStatus()">
            <svg lucideRefreshCw class="size-3" aria-hidden="true" />
            Refresh
          </button>
        </div>
        <pre class="max-h-40 overflow-auto rounded-md border border-border bg-muted p-2.5 font-mono text-[11px]">{{ gitStatusText() || 'No status loaded yet.' }}</pre>

        <form class="flex gap-1.5" (ngSubmit)="loadDiff()">
          <label for="inspector-diff-path" class="sr-only">File path for diff</label>
          <input
            lkInput
            id="inspector-diff-path"
            name="diffPath"
            [(ngModel)]="diffPath"
            placeholder="path/to/file (optional)"
            class="h-8 flex-1 text-xs font-mono"
          />
          <button lkButton type="submit" variant="secondary" size="sm">Diff</button>
        </form>
        <pre class="min-h-24 flex-1 overflow-auto rounded-md border border-border bg-muted p-2.5 font-mono text-[11px]">{{ gitDiffText() || 'Run Diff to inspect file changes.' }}</pre>
      </lk-tabs-content>

      <lk-tabs-content value="files" class="flex min-h-0 flex-1 flex-col overflow-auto p-3 space-y-3">
        <form class="flex gap-1.5" (ngSubmit)="readFile()">
          <label for="inspector-file-path" class="sr-only">Workspace file path</label>
          <input
            lkInput
            id="inspector-file-path"
            name="filePath"
            [(ngModel)]="filePath"
            placeholder="README.md or src/..."
            class="h-8 flex-1 text-xs font-mono"
          />
          <button lkButton type="submit" variant="secondary" size="sm" [disabled]="!filePath.trim()">Read</button>
        </form>
        <pre class="min-h-40 flex-1 overflow-auto rounded-md border border-border bg-muted p-2.5 font-mono text-[11px]">{{ fileContent() || 'Enter a workspace path to view file contents via file/read.' }}</pre>
      </lk-tabs-content>

      <lk-tabs-content value="terminal" class="flex min-h-0 flex-1 flex-col overflow-auto p-3 space-y-3">
        <form class="flex gap-1.5" (ngSubmit)="runTerminal()">
          <label for="inspector-terminal-cmd" class="sr-only">Shell command</label>
          <input
            lkInput
            id="inspector-terminal-cmd"
            name="terminalCmd"
            [(ngModel)]="terminalCmd"
            placeholder="git log -n 5 --oneline"
            class="h-8 flex-1 text-xs font-mono"
          />
          <button lkButton type="submit" size="sm" [disabled]="runningCmd() || !terminalCmd.trim()">
            <svg lucidePlay class="size-3" aria-hidden="true" />
            Run
          </button>
        </form>
        <pre class="min-h-40 flex-1 overflow-auto rounded-md border border-border bg-muted p-2.5 font-mono text-[11px]">{{ terminalOutput() || 'Command output from terminal/exec appears here.' }}</pre>
      </lk-tabs-content>

      <lk-tabs-content value="context" class="flex min-h-0 flex-1 flex-col overflow-auto p-3 space-y-3 text-xs">
        <div class="rounded-lg border border-border bg-muted/40 p-3 space-y-2">
          <div class="flex items-center justify-between">
            <span class="font-semibold">.agents/ Extensions</span>
            <button lkButton type="button" variant="ghost" size="sm" (click)="store.refreshExtensions()">
              <svg lucideRefreshCw class="size-3" aria-hidden="true" />
            </button>
          </div>
          <div class="grid grid-cols-3 gap-2 text-center">
            <div class="rounded border border-border bg-card p-2">
              <div class="text-base font-semibold tabular-nums">{{ store.skills().length }}</div>
              <div class="text-[11px] text-muted-foreground">Skills</div>
            </div>
            <div class="rounded border border-border bg-card p-2">
              <div class="text-base font-semibold tabular-nums">{{ store.rules().length }}</div>
              <div class="text-[11px] text-muted-foreground">Rules</div>
            </div>
            <div class="rounded border border-border bg-card p-2">
              <div class="text-base font-semibold tabular-nums">{{ store.mcpServers().length }}</div>
              <div class="text-[11px] text-muted-foreground">MCP</div>
            </div>
          </div>
        </div>

        <div class="rounded-lg border border-border bg-muted/40 p-3 space-y-1.5">
          <span class="font-semibold">Hooks Trust</span>
          @if (store.hooksStatus(); as hk) {
            <div>
              <span lkBadge [variant]="hk.trusted ? 'secondary' : 'destructive'">
                {{ hk.has_hooks ? (hk.trusted ? 'Trusted' : 'Untrusted') : 'No hooks.json' }}
              </span>
            </div>
          } @else {
            <p class="text-muted-foreground">Connect daemon to inspect hook trust.</p>
          }
        </div>

        <div class="rounded-lg border border-border bg-muted/40 p-3 space-y-1">
          <span class="font-semibold">Active Thread</span>
          @if (store.activeThread(); as t) {
            <div class="font-mono text-[11px] text-muted-foreground">{{ t.id }}</div>
            <div>Tokens used: <strong class="tabular-nums">{{ t.token_usage_total }}</strong></div>
          } @else {
            <p class="text-muted-foreground">New unsaved conversation</p>
          }
        </div>
      </lk-tabs-content>
    </lk-tabs>
  `,
})
export class ReviewInspectorComponent implements OnInit {
  protected readonly store = inject(WorkspaceStoreService);
  private readonly rpc = inject(RpcClientService);

  protected readonly activeTab = signal('changes');
  protected readonly gitStatusText = signal('');
  protected readonly gitDiffText = signal('');
  protected readonly fileContent = signal('');
  protected readonly terminalOutput = signal('');
  protected readonly runningCmd = signal(false);

  protected diffPath = '';
  protected filePath = '';
  protected terminalCmd = '';

  ngOnInit(): void {
    if (this.rpc.connected()) {
      void this.loadStatus();
    }
  }

  protected async loadStatus(): Promise<void> {
    if (!this.rpc.connected()) return;
    try {
      const res = await this.rpc.call<{ stdout?: string; stderr?: string }>('git/status');
      this.gitStatusText.set(res.stdout || res.stderr || 'Clean working tree.');
    } catch (err) {
      this.gitStatusText.set(`Error: ${String(err)}`);
    }
  }

  protected async loadDiff(): Promise<void> {
    if (!this.rpc.connected()) return;
    try {
      const params: Record<string, unknown> = {};
      if (this.diffPath.trim()) params['path'] = this.diffPath.trim();
      const res = await this.rpc.call<{ diff?: string; stdout?: string; stderr?: string }>('file/diff', params);
      this.gitDiffText.set(res.diff || res.stdout || res.stderr || 'No diff output.');
    } catch (err) {
      this.gitDiffText.set(`Error: ${String(err)}`);
    }
  }

  protected async readFile(): Promise<void> {
    if (!this.rpc.connected() || !this.filePath.trim()) return;
    try {
      const res = await this.rpc.call<{ content?: string; text?: string }>('file/read', {
        path: this.filePath.trim(),
      });
      this.fileContent.set(res.content ?? res.text ?? '(empty file)');
    } catch (err) {
      this.fileContent.set(`Error: ${String(err)}`);
    }
  }

  protected async runTerminal(): Promise<void> {
    if (!this.rpc.connected() || !this.terminalCmd.trim()) return;
    this.runningCmd.set(true);
    try {
      const res = await this.rpc.call<{ stdout?: string; stderr?: string; exit_code?: number }>(
        'terminal/exec',
        { command: this.terminalCmd.trim() },
      );
      const out = [res.stdout, res.stderr].filter(Boolean).join('\n');
      this.terminalOutput.set(`${out || '(no output)'}\n[exit ${res.exit_code ?? 0}]`);
    } catch (err) {
      this.terminalOutput.set(`Error: ${String(err)}`);
    } finally {
      this.runningCmd.set(false);
    }
  }
}
