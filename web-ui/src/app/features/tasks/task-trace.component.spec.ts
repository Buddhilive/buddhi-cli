import { TestBed } from '@angular/core/testing';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { DaemonRpcService } from '../../core/rpc/daemon-rpc.service';
import { TaskTraceComponent } from './task-trace.component';

describe('TaskTraceComponent', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [TaskTraceComponent],
    }).compileComponents();
  });

  it('renders task status badge, attempts, diff preview, and verification log', async () => {
    const rpc = TestBed.inject(DaemonRpcService);
    vi.spyOn(rpc, 'listTasks').mockResolvedValue({
      tasks: [
        {
          id: 'task:1',
          parent_source: 'antigravity_mcp',
          goal: 'Fix login bug',
          verify_cmd: 'pytest',
          status: 'escalated',
          attempts: 3,
          max_attempts: 3,
          last_diff: '+fixed line',
          last_error_summary: 'AssertionError on line 10',
          created_at: '2026-12-21T00:00:00Z',
          completed_at: '2026-12-21T00:01:00Z',
        },
      ],
    });

    const fixture = TestBed.createComponent(TaskTraceComponent);
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();

    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('Fix login bug');
    expect(text).toContain('escalated');
    expect(text).toContain('3/3');
    expect(text).toContain('+fixed line');
    expect(text).toContain('AssertionError on line 10');
  });
});
