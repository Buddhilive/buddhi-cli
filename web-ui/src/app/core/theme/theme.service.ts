import { DOCUMENT } from '@angular/common';
import { effect, inject, Injectable, signal } from '@angular/core';

export type ThemeMode = 'light' | 'dark' | 'system';

const STORAGE_KEY = 'buddhi-theme';

@Injectable({ providedIn: 'root' })
export class ThemeService {
  private readonly doc = inject(DOCUMENT);
  readonly mode = signal<ThemeMode>(this.readStoredMode());
  readonly isDark = signal<boolean>(false);

  constructor() {
    effect(() => {
      const current = this.mode();
      this.applyMode(current);
      try {
        localStorage.setItem(STORAGE_KEY, current);
      } catch {
        // Ignore storage errors in restricted contexts.
      }
    });
  }

  setMode(mode: ThemeMode): void {
    this.mode.set(mode);
  }

  cycle(): void {
    const order: ThemeMode[] = ['light', 'dark', 'system'];
    const next = order[(order.indexOf(this.mode()) + 1) % order.length];
    this.mode.set(next);
  }

  private readStoredMode(): ThemeMode {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === 'light' || saved === 'dark' || saved === 'system') {
        return saved;
      }
    } catch {
      // Ignore storage errors.
    }
    return 'system';
  }

  private applyMode(mode: ThemeMode): void {
    const prefersDark =
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-color-scheme: dark)').matches;
    const dark = mode === 'dark' || (mode === 'system' && prefersDark);
    this.isDark.set(dark);
    const root = this.doc?.documentElement;
    if (root) {
      root.classList.toggle('dark', dark);
      root.setAttribute('data-theme-mode', mode);
    }
  }
}
