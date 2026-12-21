export interface SideBySideDiffRow {
  readonly oldLine: string | null;
  readonly oldText: string;
  readonly oldKind: 'context' | 'removed' | 'empty' | 'meta';
  readonly newLine: string | null;
  readonly newText: string;
  readonly newKind: 'context' | 'added' | 'empty' | 'meta';
}

const HUNK_RE = /^@@\s+-(\d+)(?:,\d+)?\s+\+(\d+)(?:,\d+)?\s+@@/;

/**
 * Parse a unified git diff into aligned side-by-side rows for safe template rendering.
 */
export function parseUnifiedDiff(diff: string): SideBySideDiffRow[] {
  if (!diff || !diff.trim()) return [];
  const lines = diff.replace(/\r\n/g, '\n').split('\n');
  const rows: SideBySideDiffRow[] = [];

  let oldNo = 0;
  let newNo = 0;
  let pendingRemoved: Array<{ line: string; text: string }> = [];
  let pendingAdded: Array<{ line: string; text: string }> = [];

  const flushPending = (): void => {
    const count = Math.max(pendingRemoved.length, pendingAdded.length);
    for (let i = 0; i < count; i++) {
      const rem = pendingRemoved[i];
      const add = pendingAdded[i];
      rows.push({
        oldLine: rem ? rem.line : null,
        oldText: rem ? rem.text : '',
        oldKind: rem ? 'removed' : 'empty',
        newLine: add ? add.line : null,
        newText: add ? add.text : '',
        newKind: add ? 'added' : 'empty',
      });
    }
    pendingRemoved = [];
    pendingAdded = [];
  };

  for (const raw of lines) {
    if (
      raw.startsWith('diff --git ') ||
      raw.startsWith('index ') ||
      raw.startsWith('--- ') ||
      raw.startsWith('+++ ')
    ) {
      flushPending();
      rows.push({
        oldLine: null,
        oldText: raw,
        oldKind: 'meta',
        newLine: null,
        newText: '',
        newKind: 'meta',
      });
      continue;
    }

    const hunk = HUNK_RE.exec(raw);
    if (hunk) {
      flushPending();
      oldNo = Number.parseInt(hunk[1], 10);
      newNo = Number.parseInt(hunk[2], 10);
      rows.push({
        oldLine: null,
        oldText: raw,
        oldKind: 'meta',
        newLine: null,
        newText: '',
        newKind: 'meta',
      });
      continue;
    }

    if (raw.startsWith('-')) {
      pendingRemoved.push({ line: String(oldNo++), text: raw.slice(1) });
    } else if (raw.startsWith('+')) {
      pendingAdded.push({ line: String(newNo++), text: raw.slice(1) });
    } else {
      flushPending();
      const text = raw.startsWith(' ') ? raw.slice(1) : raw;
      rows.push({
        oldLine: String(oldNo++),
        oldText: text,
        oldKind: 'context',
        newLine: String(newNo++),
        newText: text,
        newKind: 'context',
      });
    }
  }

  flushPending();
  return rows;
}
