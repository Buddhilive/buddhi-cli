import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import { inject, Injectable, PLATFORM_ID } from '@angular/core';
import { Marked } from 'marked';
import type { HighlighterGeneric } from 'shiki';

export type ShikiThemeMode = 'light' | 'dark';

const ALLOWED_TAGS = new Set([
  'a',
  'abbr',
  'b',
  'blockquote',
  'br',
  'code',
  'del',
  'div',
  'em',
  'h1',
  'h2',
  'h3',
  'h4',
  'h5',
  'h6',
  'hr',
  'i',
  'img',
  'li',
  'ol',
  'p',
  'pre',
  's',
  'span',
  'strong',
  'sub',
  'sup',
  'table',
  'tbody',
  'td',
  'th',
  'thead',
  'tr',
  'u',
  'ul',
]);

const ALLOWED_ATTRS = new Set([
  'alt',
  'class',
  'colspan',
  'data-language',
  'href',
  'rel',
  'rowspan',
  'src',
  'style',
  'target',
  'title',
]);

const DEFAULT_LANGS = [
  'typescript',
  'javascript',
  'html',
  'css',
  'json',
  'bash',
  'shellscript',
  'python',
  'sql',
  'yaml',
  'markdown',
  'tsx',
  'jsx',
] as const;

const LANG_ALIASES: Record<string, string> = {
  ts: 'typescript',
  js: 'javascript',
  sh: 'bash',
  shell: 'bash',
  zsh: 'bash',
  py: 'python',
  yml: 'yaml',
  md: 'markdown',
  txt: 'text',
  plaintext: 'text',
};

export function escapeHtml(input: string): string {
  return input
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

export function normalizeCodeLanguage(lang?: string | null): string {
  if (!lang) return 'text';
  const clean = lang.trim().toLowerCase();
  if (!clean) return 'text';
  return LANG_ALIASES[clean] ?? clean;
}

/**
 * Closes incomplete fenced code blocks during token-by-token AI streaming
 * so partial code blocks render cleanly instead of flickering raw backticks.
 */
export function healStreamingMarkdown(markdown: string): string {
  const fenceMatches = markdown.match(/```/g);
  if (fenceMatches && fenceMatches.length % 2 === 1) {
    return `${markdown}\n\`\`\``;
  }
  return markdown;
}

export function isSafeUrl(url: string): boolean {
  const trimmed = url.trim().toLowerCase();
  if (!trimmed) return false;
  if (
    trimmed.startsWith('http://') ||
    trimmed.startsWith('https://') ||
    trimmed.startsWith('mailto:') ||
    trimmed.startsWith('/') ||
    trimmed.startsWith('#') ||
    trimmed.startsWith('data:image/')
  ) {
    return true;
  }
  return !trimmed.includes(':');
}

export interface InternalRouteTarget {
  readonly path: string;
  readonly queryParams: Record<string, string>;
  readonly fragment?: string;
}

/**
 * Parses a safe app-relative URL (e.g. `/app/knowledge-base?doc=123`) into
 * `RouterLink` inputs, returning `null` for external URLs or `#` anchors.
 */
export function parseInternalRoute(url: string): InternalRouteTarget | null {
  const trimmed = url.trim();
  if (!trimmed || !isSafeUrl(trimmed) || !trimmed.startsWith('/') || trimmed.startsWith('//')) {
    return null;
  }
  const [pathWithQuery, fragment] = trimmed.split('#');
  const [path, query] = pathWithQuery.split('?');
  const queryParams: Record<string, string> = {};
  if (query) {
    for (const [k, v] of new URLSearchParams(query).entries()) {
      queryParams[k] = v;
    }
  }
  return {
    path: path || '/',
    queryParams,
    fragment: fragment || undefined,
  };
}

/**
 * Shared Angular service providing Shiki syntax highlighting and XSS-sanitized
 * Marked markdown rendering for AI Elements (`MessageResponse`, `CodeBlock`,
 * `Reasoning`, `Tool`, `SchemaDisplay`, `Artifact`).
 */
@Injectable({ providedIn: 'root' })
export class AiMarkdownService {
  private readonly doc = inject(DOCUMENT);
  private readonly isBrowser = isPlatformBrowser(inject(PLATFORM_ID));

  private readonly marked = new Marked({
    gfm: true,
    breaks: true,
  });

  private highlighterPromise: Promise<HighlighterGeneric<string, string>> | null = null;
  private highlighterInstance: HighlighterGeneric<string, string> | null = null;

  async getHighlighter(): Promise<HighlighterGeneric<string, string> | null> {
    if (!this.isBrowser) return null;
    if (this.highlighterInstance) return this.highlighterInstance;
    if (!this.highlighterPromise) {
      this.highlighterPromise = import('shiki')
        .then((mod) =>
          mod.createHighlighter({
            themes: ['github-light', 'github-dark'],
            langs: [...DEFAULT_LANGS],
            engine: mod.createJavaScriptRegexEngine({ forgiving: true }),
          }),
        )
        .then((hl) => {
          this.highlighterInstance = hl as unknown as HighlighterGeneric<string, string>;
          return this.highlighterInstance;
        })
        .catch(() => null as unknown as HighlighterGeneric<string, string>);
    }
    return this.highlighterPromise;
  }

  renderPlainCodeHtml(code: string, showLineNumbers = false): string {
    const lines = code.split('\n');
    const lineHtml = lines
      .map((line, index) => {
        const num = showLineNumbers
          ? `<span class="lk-code-line-number select-none pr-4 text-right text-muted-foreground/60 tabular-nums">${index + 1}</span>`
          : '';
        return `<span class="line block">${num}${escapeHtml(line) || ' '}</span>`;
      })
      .join('');
    return `<pre class="shiki lk-shiki-fallback overflow-x-auto p-4 font-mono text-xs leading-relaxed"><code>${lineHtml}</code></pre>`;
  }

  async highlightCode(
    code: string,
    language?: string | null,
    mode: ShikiThemeMode = 'light',
    showLineNumbers = false,
  ): Promise<string> {
    const normalized = normalizeCodeLanguage(language);
    if (normalized === 'text') {
      return this.renderPlainCodeHtml(code, showLineNumbers);
    }

    const hl = await this.getHighlighter();
    if (!hl) {
      return this.renderPlainCodeHtml(code, showLineNumbers);
    }

    try {
      const loaded = hl.getLoadedLanguages();
      if (!loaded.includes(normalized)) {
        try {
          await hl.loadLanguage(normalized as never);
        } catch {
          return this.renderPlainCodeHtml(code, showLineNumbers);
        }
      }

      const html = hl.codeToHtml(code, {
        lang: normalized,
        themes: {
          light: 'github-light',
          dark: 'github-dark',
        },
        defaultColor: 'light',
      });
      void mode;

      return this.sanitizeHtml(html, showLineNumbers);
    } catch {
      return this.renderPlainCodeHtml(code, showLineNumbers);
    }
  }

  renderMarkdownSync(markdown: string, streaming = false): string {
    const source = streaming ? healStreamingMarkdown(markdown) : markdown;
    const raw = this.marked.parse(source, { async: false });
    return this.sanitizeHtml(typeof raw === 'string' ? raw : '');
  }

  async renderMarkdown(
    markdown: string,
    options: { streaming?: boolean; mode?: ShikiThemeMode } = {},
  ): Promise<string> {
    const source = options.streaming ? healStreamingMarkdown(markdown) : markdown;
    const raw = this.marked.parse(source, { async: false });
    const sanitized = this.sanitizeHtml(typeof raw === 'string' ? raw : '');

    if (!this.isBrowser) return sanitized;
    const hl = await this.getHighlighter();
    if (!hl) return sanitized;

    const parser = new DOMParser();
    const parsedDoc = parser.parseFromString(sanitized, 'text/html');
    const codeEls = Array.from(parsedDoc.body.querySelectorAll('pre > code'));

    await Promise.all(
      codeEls.map(async (codeEl) => {
        const preEl = codeEl.parentElement;
        if (!preEl) return;
        const langClass = Array.from(codeEl.classList).find((c) => c.startsWith('language-'));
        const lang = normalizeCodeLanguage(langClass?.slice('language-'.length));
        const text = codeEl.textContent ?? '';
        if (!text) return;
        const highlighted = await this.highlightCode(
          text,
          lang,
          options.mode ?? 'light',
          false,
        );
        const wrapper = parsedDoc.createElement('div');
        wrapper.innerHTML = highlighted;
        const nextPre = wrapper.firstElementChild;
        if (nextPre) {
          preEl.replaceWith(nextPre);
        }
      }),
    );

    return parsedDoc.body.innerHTML;
  }

  sanitizeHtml(html: string, addLineNumbers = false): string {
    if (!html) return '';
    if (typeof DOMParser === 'undefined') {
      return html
        .replace(/<script\b[^<]*(?:(?!<\/script>)<[^<]*)*<\/script>/gi, '')
        .replace(/\son\w+\s*=\s*(['"]).*?\1/gi, '');
    }

    const parsed = new DOMParser().parseFromString(html, 'text/html');
    this.cleanNodeTree(parsed.body);

    if (addLineNumbers) {
      const lines = parsed.body.querySelectorAll('pre code .line');
      lines.forEach((line, idx) => {
        const num = this.doc.createElement('span');
        num.className =
          'lk-code-line-number select-none pr-4 text-right text-muted-foreground/60 tabular-nums';
        num.textContent = String(idx + 1);
        line.prepend(num);
      });
    }

    return parsed.body.innerHTML;
  }

  private cleanNodeTree(root: Element): void {
    const children = Array.from(root.children);
    for (const el of children) {
      const tag = el.tagName.toLowerCase();
      if (!ALLOWED_TAGS.has(tag)) {
        el.remove();
        continue;
      }

      for (const attr of Array.from(el.attributes)) {
        const name = attr.name.toLowerCase();
        if (name.startsWith('on') || !ALLOWED_ATTRS.has(name)) {
          el.removeAttribute(attr.name);
          continue;
        }
        if ((name === 'href' || name === 'src') && !isSafeUrl(attr.value)) {
          el.removeAttribute(attr.name);
        }
      }

      if (tag === 'a') {
        const href = el.getAttribute('href') ?? '';
        if (href.startsWith('http://') || href.startsWith('https://')) {
          el.setAttribute('target', '_blank');
          el.setAttribute('rel', 'noopener noreferrer');
        }
      }

      this.cleanNodeTree(el);
    }
  }
}
