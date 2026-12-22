import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import { Injectable, PLATFORM_ID, computed, effect, inject, signal } from '@angular/core';

export type ColorMode = 'light' | 'dark' | 'system';

const STORAGE_KEY = 'buddhi-theme-mode';

@Injectable({ providedIn: 'root' })
export class ThemeService {
  private readonly doc = inject(DOCUMENT);
  private readonly isBrowser = isPlatformBrowser(inject(PLATFORM_ID));
  private readonly systemDark = signal(false);
  private readonly _mode = signal<ColorMode>('dark');

  readonly mode = this._mode.asReadonly();
  readonly resolvedMode = computed<'light' | 'dark'>(() => {
    const m = this._mode();
    if (m === 'dark') return 'dark';
    if (m === 'light') return 'light';
    return this.systemDark() ? 'dark' : 'light';
  });

  constructor() {
    if (this.isBrowser) {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === 'light' || saved === 'dark' || saved === 'system') {
        this._mode.set(saved);
      }
      const mq = window.matchMedia?.('(prefers-color-scheme: dark)');
      if (mq) {
        this.systemDark.set(mq.matches);
        mq.addEventListener('change', (ev) => this.systemDark.set(ev.matches));
      }
    }
    effect(() => {
      if (!this.isBrowser) return;
      this.doc.documentElement.classList.toggle('dark', this.resolvedMode() === 'dark');
    });
  }

  setMode(mode: ColorMode): void {
    this._mode.set(mode);
    if (this.isBrowser) {
      window.localStorage.setItem(STORAGE_KEY, mode);
    }
  }

  toggle(): void {
    this.setMode(this.resolvedMode() === 'dark' ? 'light' : 'dark');
  }
}
