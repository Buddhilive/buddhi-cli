import { describe, expect, it } from 'vitest';
import { parseUnifiedDiff } from './diff-parser';

describe('parseUnifiedDiff', () => {
  it('returns empty array for blank diff', () => {
    expect(parseUnifiedDiff('')).toEqual([]);
    expect(parseUnifiedDiff('   \n  ')).toEqual([]);
  });

  it('aligns removed and added lines side by side with line numbers', () => {
    const diff = [
      '--- a/target.py',
      '+++ b/target.py',
      '@@ -1,3 +1,3 @@',
      ' HEADER = True',
      '-VALUE = 1',
      '+VALUE = 2',
      ' FOOTER = True',
    ].join('\n');

    const rows = parseUnifiedDiff(diff);
    expect(rows.length).toBe(6);
    expect(rows[0].oldKind).toBe('meta');
    expect(rows[2].oldKind).toBe('meta');
    expect(rows[3]).toEqual({
      oldLine: '1',
      oldText: 'HEADER = True',
      oldKind: 'context',
      newLine: '1',
      newText: 'HEADER = True',
      newKind: 'context',
    });
    expect(rows[4]).toEqual({
      oldLine: '2',
      oldText: 'VALUE = 1',
      oldKind: 'removed',
      newLine: '2',
      newText: 'VALUE = 2',
      newKind: 'added',
    });
  });
});
