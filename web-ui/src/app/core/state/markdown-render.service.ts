import { Injectable, inject } from '@angular/core';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { Marked } from 'marked';
import type { HighlighterGeneric } from 'shiki';
import { ThemeService } from './theme.service';

@Injectable({ providedIn: 'root' })
export class MarkdownRenderService {
  private readonly sanitizer = inject(DomSanitizer);
  private readonly theme = inject(ThemeService);
  private readonly marked = new Marked({ gfm: true, breaks: true });
  private highlighterPromise: Promise<HighlighterGeneric<any, any>> | null = null;
  private highlighter: HighlighterGeneric<any, any> | null = null;

  constructor() {
    void this.ensureHighlighter();
  }

  private async ensureHighlighter(): Promise<HighlighterGeneric<any, any> | null> {
    if (this.highlighter) return this.highlighter;
    if (!this.highlighterPromise) {
      this.highlighterPromise = import('shiki').then(({ createHighlighter }) =>
        createHighlighter({
          themes: ['github-dark', 'github-light'],
          langs: ['typescript', 'python', 'rust', 'bash', 'json', 'html', 'css', 'markdown'],
        }),
      );
    }
    try {
      this.highlighter = await this.highlighterPromise;
      return this.highlighter;
    } catch {
      return null;
    }
  }

  renderHtml(markdown: string): string {
    const hl = this.highlighter;
    const shikiTheme = this.theme.resolvedMode() === 'dark' ? 'github-dark' : 'github-light';
    const rendered = this.marked.parse(markdown || '', {
      async: false,
      renderer: hl
        ? Object.assign(new this.marked.Renderer(), {
            code({ text, lang }: { text: string; lang?: string }) {
              const safeLang = (lang || 'text').toLowerCase();
              try {
                if (hl.getLoadedLanguages().includes(safeLang)) {
                  return hl.codeToHtml(text, { lang: safeLang, theme: shikiTheme });
                }
              } catch {
                // fallback below
              }
              const escaped = text
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;');
              return `<pre class="overflow-x-auto rounded bg-[var(--muted)] p-2 text-xs"><code>${escaped}</code></pre>`;
            },
          })
        : undefined,
    });
    return typeof rendered === 'string' ? rendered : '';
  }

  renderSafe(markdown: string): SafeHtml {
    return this.sanitizer.bypassSecurityTrustHtml(this.renderHtml(markdown));
  }
}
