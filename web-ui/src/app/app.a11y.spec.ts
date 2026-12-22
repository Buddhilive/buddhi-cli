import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

const appHtml = readFileSync(resolve(__dirname, 'app.html'), 'utf-8');
const stylesCss = readFileSync(resolve(__dirname, '../styles.css'), 'utf-8');
const chatComp = readFileSync(resolve(__dirname, 'features/chat/chat-page.component.ts'), 'utf-8');

describe('WebUI Accessibility Contracts', () => {
  it('includes skip link targeting #main-content and primary nav landmark', () => {
    expect(appHtml).toContain('href="#main-content"');
    expect(appHtml).toContain('<main id="main-content" tabindex="-1"');
    expect(appHtml).toContain('<nav aria-label="Primary navigation"');
    expect(appHtml).toContain('ariaCurrentWhenActive="page"');
  });

  it('uses standing role="status" announcer and no aria-live on chat log', () => {
    expect(appHtml).toContain('role="status" aria-live="polite"');
    expect(chatComp).toContain('role="log"');
    expect(chatComp).not.toContain('aria-live="assertive"');
  });

  it('honors prefers-reduced-motion in global stylesheet', () => {
    expect(stylesCss).toContain('prefers-reduced-motion: reduce');
  });
});
