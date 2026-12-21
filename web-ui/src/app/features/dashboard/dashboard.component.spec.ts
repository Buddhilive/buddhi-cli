import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { DaemonRpcService } from '../../core/rpc/daemon-rpc.service';
import { DashboardComponent } from './dashboard.component';

describe('DashboardComponent', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [DashboardComponent],
      providers: [provideRouter([])],
    }).compileComponents();
  });

  it('renders health, LiteRT-LM badge, 8K gauge threshold, and empty delegations state', () => {
    const rpc = TestBed.inject(DaemonRpcService);
    vi.spyOn(rpc, 'listTasks').mockResolvedValue({ tasks: [] });
    rpc.connectionState.set('connected');
    rpc.health.set({
      status: 'ok',
      draining: false,
      pid: 99,
      workspace: '/repo',
      instance_id: 'i1',
      litert_available: true,
      litert_detail: 'ok',
      model: 'gemma-4-e4b',
      active_tasks: 0,
      ws_clients: 1,
      db_path: '/repo/.buddhi/core.db',
      max_token_budget: 8000,
    });
    rpc.activeTokens.set(5800);

    const fixture = TestBed.createComponent(DashboardComponent);
    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('Dashboard');
    expect(text).toContain('Ready');
    expect(text).toContain('5800 / 8000');
    expect(text).toContain('Memory pressure warning');
  });
});
