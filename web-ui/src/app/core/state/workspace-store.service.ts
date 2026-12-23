import { Injectable, computed, effect, inject, signal } from '@angular/core';
import { LkToastService } from '../../services/toast.service';
import { RpcClientService } from '../rpc/rpc-client.service';
import type {
  AgentRuleSummary,
  AgentSkillSummary,
  ApprovalRecord,
  AutomationRecord,
  DaemonHealthPayload,
  GoalRecord,
  SystemInfoPayload,
  TaskStreamEvent,
  ThreadSummary,
  WorkflowRunRecord,
} from '../rpc/rpc.types';
import { A11yAnnouncerService } from './a11y-announcer.service';

@Injectable({ providedIn: 'root' })
export class WorkspaceStoreService {
  private readonly rpc = inject(RpcClientService);
  private readonly announcer = inject(A11yAnnouncerService);
  private readonly toast = inject(LkToastService);

  readonly threads = signal<ThreadSummary[]>([]);
  readonly activeThreadId = signal<string | null>(null);
  readonly approvals = signal<ApprovalRecord[]>([]);
  readonly skills = signal<AgentSkillSummary[]>([]);
  readonly rules = signal<AgentRuleSummary[]>([]);
  readonly mcpServers = signal<Array<{ name: string; command: string; args: string[]; scope: string }>>([]);
  readonly hooksStatus = signal<{ has_hooks: boolean; bundle_sha256: string | null; trusted: boolean } | null>(null);
  readonly activeGoal = signal<GoalRecord | null>(null);
  readonly workflows = signal<WorkflowRunRecord[]>([]);
  readonly automations = signal<AutomationRecord[]>([]);
  readonly systemInfo = signal<SystemInfoPayload | null>(null);
  readonly daemonHealth = signal<DaemonHealthPayload | null>(null);
  readonly pendingApproval = signal<ApprovalRecord | null>(null);
  readonly taskTraces = signal<TaskStreamEvent[]>([]);
  readonly settingsVersion = signal(0);
  readonly activeModelName = signal<string>('gemma-4-E4B-it.litertlm');

  readonly pendingApprovalCount = computed(
    () => this.approvals().filter((a) => a.status === 'pending').length,
  );

  readonly activeThread = computed(() => {
    const id = this.activeThreadId();
    if (!id) return null;
    return this.threads().find((t) => t.id === id) ?? null;
  });

  private hydratedForConnection = false;

  constructor() {
    effect(() => {
      const connected = this.rpc.connected();
      if (connected && !this.hydratedForConnection) {
        this.hydratedForConnection = true;
        void this.hydrateAll();
      } else if (!connected) {
        this.hydratedForConnection = false;
      }
    });

    effect(() => {
      const resync = this.rpc.resyncRequired();
      if (resync > 0 && this.rpc.connected()) {
        void this.hydrateAll();
      }
    });

    effect(() => {
      const ev = this.rpc.lastEvent();
      if (!ev) return;
      switch (ev.method) {
        case 'approval.requested':
          void this.refreshApprovals();
          this.announcer.announce('Approval required for a tool call.');
          this.toast.warning('Approval required', {
            description:
              typeof ev.params['tool_name'] === 'string'
                ? `Tool: ${ev.params['tool_name']}`
                : 'Review the pending tool permission request.',
            duration: Infinity,
          });
          break;
        case 'approval.resolved':
          void this.refreshApprovals();
          break;
        case 'skills.changed':
        case 'mcp.changed':
          void this.refreshExtensions();
          break;
        case 'goal.updated':
          void this.refreshActiveGoal();
          break;
        case 'workflow.updated':
          void this.refreshWorkflows();
          break;
        case 'automation.updated':
          void this.refreshAutomations();
          break;
        case 'thread.updated':
          void this.refreshThreads();
          break;
        case 'settings.changed':
          this.settingsVersion.update((v) => v + 1);
          void this.refreshSystemInfo();
          break;
        case 'task.stream': {
          const entry: TaskStreamEvent = {
            task_id: typeof ev.params['task_id'] === 'string' ? ev.params['task_id'] : 'task',
            phase: typeof ev.params['phase'] === 'string' ? ev.params['phase'] : 'reason',
            token_usage: typeof ev.params['token_usage'] === 'number' ? ev.params['token_usage'] : undefined,
            log_line: typeof ev.params['log_line'] === 'string' ? ev.params['log_line'] : undefined,
            timestamp: new Date().toLocaleTimeString(),
          };
          this.taskTraces.update((list) => [...list.slice(-199), entry]);
          break;
        }
        case 'server.warning': {
          const message =
            typeof ev.params['message'] === 'string'
              ? ev.params['message']
              : 'Context budget or runtime warning received.';
          this.toast.warning('Runtime warning', { description: message, duration: Infinity });
          this.announcer.announce(message);
          break;
        }
      }
    });
  }

  async hydrateAll(): Promise<void> {
    if (!this.rpc.connected()) return;
    await Promise.allSettled([
      this.refreshThreads(),
      this.refreshApprovals(),
      this.refreshExtensions(),
      this.refreshWorkflows(),
      this.refreshAutomations(),
      this.refreshSystemInfo(),
      this.refreshHealth(),
      this.refreshActiveGoal(),
    ]);
  }

  clearTraces(): void {
    this.taskTraces.set([]);
  }

  async refreshThreads(): Promise<void> {
    if (!this.rpc.connected()) return;
    try {
      const res = await this.rpc.call<{ threads: ThreadSummary[] }>('thread/list');
      this.threads.set(res.threads ?? []);
    } catch {
      // Ignore transient RPC error
    }
  }

  async refreshApprovals(): Promise<void> {
    if (!this.rpc.connected()) return;
    try {
      const res = await this.rpc.call<{ approvals: ApprovalRecord[] }>('approval/list');
      const items = res.approvals ?? [];
      this.approvals.set(items);
      const pending = items.find((a) => a.status === 'pending') ?? null;
      this.pendingApproval.set(pending);
    } catch {
      // Ignore transient RPC error
    }
  }

  async refreshExtensions(): Promise<void> {
    if (!this.rpc.connected()) return;
    try {
      const [sk, rl, hk, mcp] = await Promise.all([
        this.rpc.call<{ skills: AgentSkillSummary[] }>('skill/list'),
        this.rpc.call<{ rules: AgentRuleSummary[] }>('rule/list'),
        this.rpc.call<{ has_hooks: boolean; bundle_sha256: string | null; trusted: boolean }>('hook/list'),
        this.rpc.call<{ servers: Array<{ name: string; command: string; args: string[]; scope: string }> }>('mcp/list'),
      ]);
      this.skills.set(sk.skills ?? []);
      this.rules.set(rl.rules ?? []);
      this.hooksStatus.set(hk);
      this.mcpServers.set(mcp.servers ?? []);
    } catch {
      // Ignore transient RPC error
    }
  }

  async refreshActiveGoal(): Promise<void> {
    const tid = this.activeThreadId();
    if (!this.rpc.connected() || !tid) {
      if (!tid) this.activeGoal.set(null);
      return;
    }
    try {
      const res = await this.rpc.call<{ goal: GoalRecord | null }>('thread/goal/get', { thread_id: tid });
      this.activeGoal.set(res.goal ?? null);
    } catch {
      // Ignore transient RPC error
    }
  }

  async refreshWorkflows(): Promise<void> {
    if (!this.rpc.connected()) return;
    try {
      const res = await this.rpc.call<{ workflows: WorkflowRunRecord[] }>('workflow/list');
      this.workflows.set(res.workflows ?? []);
    } catch {
      // Ignore transient RPC error
    }
  }

  async refreshAutomations(): Promise<void> {
    if (!this.rpc.connected()) return;
    try {
      const res = await this.rpc.call<{ automations: AutomationRecord[] }>('automation/list');
      this.automations.set(res.automations ?? []);
    } catch {
      // Ignore transient RPC error
    }
  }

  async refreshSystemInfo(): Promise<void> {
    if (!this.rpc.connected()) return;
    try {
      const info = await this.rpc.call<SystemInfoPayload>('system.info');
      this.systemInfo.set(info);
    } catch {
      // Ignore transient RPC error
    }
  }

  async refreshHealth(): Promise<void> {
    if (!this.rpc.connected()) return;
    try {
      const health = await this.rpc.call<DaemonHealthPayload>('daemon.health');
      this.daemonHealth.set(health);
    } catch {
      // Ignore transient RPC error
    }
  }
}
