import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import { computed, inject, Injectable, PLATFORM_ID, signal } from '@angular/core';
import { MobileService } from './mobile.service';

export const SIDEBAR_COOKIE_NAME = 'sidebar_state';
export const SIDEBAR_STORAGE_KEY = 'lk-sidebar-state';
export const SIDEBAR_COOKIE_MAX_AGE = 60 * 60 * 24 * 7;
export const SIDEBAR_KEYBOARD_SHORTCUT = 'b';

export type SidebarPersistenceMode = 'cookie' | 'storage' | 'none';

export interface SidebarConfig {
  readonly defaultOpen?: boolean;
  readonly persistence?: SidebarPersistenceMode;
  readonly cookieName?: string;
  readonly storageKey?: string;
}

@Injectable()
export class LkSidebarService {
  private readonly mobileService = inject(MobileService);
  private readonly platformId = inject(PLATFORM_ID);
  private readonly document = inject(DOCUMENT);

  readonly isMobile = this.mobileService.isMobile;
  readonly open = signal<boolean>(true);
  readonly openMobile = signal<boolean>(false);
  readonly state = computed<'expanded' | 'collapsed'>(() =>
    this.open() ? 'expanded' : 'collapsed',
  );

  private persistence: SidebarPersistenceMode = 'cookie';
  private cookieName = SIDEBAR_COOKIE_NAME;
  private storageKey = SIDEBAR_STORAGE_KEY;
  private onOpenChange?: (next: boolean) => void;

  configure(config: SidebarConfig, onOpenChange?: (next: boolean) => void): void {
    this.persistence = config.persistence ?? 'cookie';
    this.cookieName = config.cookieName ?? SIDEBAR_COOKIE_NAME;
    this.storageKey = config.storageKey ?? SIDEBAR_STORAGE_KEY;
    this.onOpenChange = onOpenChange;

    const restored = this.readPersistedOpen();
    this.open.set(restored ?? config.defaultOpen ?? true);
  }

  syncControlledOpen(value: boolean): void {
    this.open.set(value);
  }

  setOpen(value: boolean | ((prev: boolean) => boolean)): void {
    const next = typeof value === 'function' ? value(this.open()) : value;
    this.open.set(next);
    this.persistOpen(next);
    this.onOpenChange?.(next);
  }

  setOpenMobile(value: boolean): void {
    this.openMobile.set(value);
  }

  toggleSidebar(): void {
    if (this.isMobile()) {
      this.openMobile.update((v) => !v);
    } else {
      this.setOpen((prev) => !prev);
    }
  }

  private readPersistedOpen(): boolean | null {
    if (!isPlatformBrowser(this.platformId) || this.persistence === 'none') {
      return null;
    }

    if (this.persistence === 'cookie') {
      try {
        const prefix = `${this.cookieName}=`;
        const match = this.document.cookie
          .split(';')
          .map((part) => part.trim())
          .find((part) => part.startsWith(prefix));
        if (!match) return null;
        const val = match.slice(prefix.length);
        if (val === 'true') return true;
        if (val === 'false') return false;
      } catch {
        return null;
      }
      return null;
    }

    try {
      const val = this.document.defaultView?.localStorage?.getItem(this.storageKey);
      if (val === 'true') return true;
      if (val === 'false') return false;
    } catch {
      return null;
    }
    return null;
  }

  private persistOpen(next: boolean): void {
    if (!isPlatformBrowser(this.platformId) || this.persistence === 'none') {
      return;
    }

    if (this.persistence === 'cookie') {
      try {
        this.document.cookie = `${this.cookieName}=${next}; path=/; max-age=${SIDEBAR_COOKIE_MAX_AGE}`;
      } catch {
        // Ignore restricted cookie environments
      }
      return;
    }

    try {
      this.document.defaultView?.localStorage?.setItem(this.storageKey, String(next));
    } catch {
      // Ignore restricted storage environments
    }
  }
}
