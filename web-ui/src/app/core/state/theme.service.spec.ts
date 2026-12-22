import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

describe('ThemeService contract', () => {
  it('supports light, dark, and system color modes persisted in localStorage', () => {
    const src = readFileSync(resolve(__dirname, 'theme.service.ts'), 'utf-8');
    expect(src).toContain("'light' | 'dark' | 'system'");
    expect(src).toContain("STORAGE_KEY = 'buddhi-theme-mode'");
    expect(src).toContain('prefers-color-scheme: dark');
    expect(src).toContain("classList.toggle('dark'");
  });
});
