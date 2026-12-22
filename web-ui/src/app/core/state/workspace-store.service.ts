import { Injectable, effect, inject, signal } from '@angular/core';
import { RpcClientService } from '../rpc/rpc-client.service';
import type {
  AgentSkillSummary,
  ApprovalRecord,
  AutomationRecord,
  GoalRecord,
  SystemInfoPayload,
  ThreadSummary,
  WorkflowRunRecord,
} from '../rpc/rpc.types';
import { A11yAnnouncerService } from './a11y-announcer.service';

@Injectable({ providedIn: 'root' })
export class WorkspaceStoreService {
  private readonly rpc = inject(RpcClientService);
  private readonly announcer = inject(A11yAnnouncerService);

  readonly threads = signal<ThreadSummary[]>([]);
  readonly activeThreadId = signal<string | null>(null);
  readonly approvals = signal<ApprovalRecord[]>([]);
  readonly skills = signal<AgentSkillSummary[]>([]);
  readonly rules = signal<Array<{ name: string; scope: string; path: string }>>([]);
  readonly mcpServers = signal<Array<{ name: string; command: string; args: string[]; scope: string }>>([]);
  readonly hooksStatus = signal<{ has_hooks: boolean; bundle_sha256: string | null; trusted: boolean } | null>(null);
  readonly activeGoal = signal<GoalRecord | null>(null);
  readonly workflows = signal<WorkflowRunRecord[]>([]);
  readonly automations = signal<AutomationRecord[]>([]);
  readonly systemInfo = signal<SystemInfoPayload | null>(null);
  readonly pendingApproval = signal<ApprovalRecord | null>(null);

  constructor() {
    effect(() => {
      const ev = this.rpc.lastEvent();
      if (!ev) return;
      if (ev.method === 'approval.requested') {
        void this.refreshApprovals();
        this.announcer.announce('Approval required for a tool call.');
      } else if (ev.method === 'skills.changed' || ev.method === 'mcp.changed') {
        void this.refreshExtensions();
      } else if (ev.method === 'goal.updated') {
        void this.refreshActiveGoal();
      } else if (ev.method === 'workflow.updated') {
        void this.refreshWorkflows();
      } else if (ev.method === 'automation.updated') {
        void this.refreshAutomations();
      }
    });
  }

  async refreshThreads(): Promise<void> {
    if (!this.rpc.connected()) return;
    const res = await this.rpc.call<{ threads: ThreadSummary[] }>('thread/list');
    this.threads.set(res.threads ?? []);
  }

  async refreshApprovals(): Promise<void> {
    if (!this.rpc.connected()) return;
    const res = await this.rpc.call<{ approvals: ApprovalRecord[] }>('approval/list');
    const items = res.approvals ?? [];
    this.approvals.set(items);
    const pending = items.find((a) => a.status === 'pending') ?? null;
    this.pendingApproval.set(pending);
  }

  async refreshExtensions(): Promise<void> {
    if (!this.rpc.connected()) return;
    const [sk, rl, hk, mcp] = await Promise.all([
      this.rpc.call<{ skills: AgentSkillSummary[] }>('skill/list'),
      this.rpc.call<{ rules: Array<{ name: string; scope: string; path: string }> }>('rule/list'),
      this.rpc.call<{ has_hooks: boolean; bundle_sha256: string | null; trusted: boolean }>('hook/list'),
      this.rpc.call<{ servers: Array<{ name: string; command: string; args: string[]; scope: string }> }>('mcp/list'),
    ]);
    this.skills.set(sk.skills ?? []);
    this.rules.set(rl.rules ?? []);
    this.hooksStatus.set(hk);
    this.mcpServers.set(mcp.servers ?? []);
  }

  async refreshActiveGoal(): Promise<void> {
    const tid = this.activeThreadId();
    if (!this.rpc.connected() || !tid) return;
    const res = await this.rpc.call<{ goal: GoalRecord | null }>('thread/goal/get', { thread_id: tid });
    this.activeGoal.set(res.goal ?? null);
  }

  async refreshWorkflows(): Promise<void> {
    if (!this.rpc.connected()) return;
    const res = await this.rpc.call<{ workflows: WorkflowRunRecord[] }>('workflow/list');
    this.workflows.set(res.workflows ?? []);
  }

  async refreshAutomations(): Promise<void> {
    if (!this.rpc.connected()) return;
    const res = await this.rpc.call<{ automations: AutomationRecord[] }>('automation/list');
    this.automations.set(res.automations ?? []);
  }

  async refreshSystemInfo(): Promise<void> {
    if (!this.rpc.connected()) return;
    const info = await this.rpc.call<SystemInfoPayload>('system.info');
    this.systemInfo.set(info);
  }
}
