import { TestBed } from '@angular/core/testing';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { DaemonRpcService } from '../../core/rpc/daemon-rpc.service';
import { ExplorerComponent } from './explorer.component';

describe('ExplorerComponent', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ExplorerComponent],
    }).compileComponents();
  });

  it('renders graph nodes, edges on select, and memory notes with superseded lineage', async () => {
    const rpc = TestBed.inject(DaemonRpcService);
    vi.spyOn(rpc, 'queryGraph').mockResolvedValue({
      nodes: [
        {
          id: 'tool:a',
          kind: 'tool',
          name: 'alpha_tool',
          summary: 'Alpha summary',
          reliability_score: 1,
          distance: 0,
        },
      ],
      edges: [
        {
          source_id: 'tool:a',
          target_id: 'skill:b',
          relation: 'calls',
          weight: 1,
          is_valid: 1,
        },
      ],
    });
    vi.spyOn(rpc, 'searchMemory').mockResolvedValue({
      notes: [
        {
          id: 'n1',
          source: 'memory_note',
          content: 'Old decision',
          context_description: 'Old ctx',
          score: 1,
          metadata: {
            keywords: ['k1'],
            tags: ['t1'],
            linked_note_ids: ['n2'],
            superseded_by: 'n2',
          },
        },
      ],
    });

    const fixture = TestBed.createComponent(ExplorerComponent);
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();

    const el = fixture.nativeElement as HTMLElement;
    const nodeBtn = Array.from(el.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('alpha_tool'),
    );
    expect(nodeBtn).toBeTruthy();
    nodeBtn?.click();
    fixture.detectChanges();
    expect(el.textContent).toContain('skill:b');

    const memTab = el.querySelector('#tab-memory') as HTMLButtonElement;
    memTab.click();
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();
    expect(el.textContent).toContain('Superseded by n2');
    expect(el.textContent).toContain('link:n2');
  });
});
