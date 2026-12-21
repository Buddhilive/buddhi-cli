import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import { computed, inject, Injectable, PLATFORM_ID, signal } from '@angular/core';
import { MobileService } from './mobile.service';

export const SIDEBAR_STORAGE_KEY = 'lk-sidebar-state';
export const SIDEBAR_KEYBOARD_SHORTCUT = 'b';

export type SidebarPersistenceMode = 'storage' | 'none';

export interface SidebarConfig {
  readonly defaultOpen?: boolean;
  readonly persistence?: SidebarPersistenceMode;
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

  private persistence: SidebarPersistenceMode = 'storage';
  private storageKey = SIDEBAR_STORAGE_KEY;

  configure(config: SidebarConfig = {}): void {
    this.persistence = config.persistence ?? 'storage';
    this.storageKey = config.storageKey ?? SIDEBAR_STORAGE_KEY;
    const restored = this.readPersistedOpen();
    this.open.set(restored ?? config.defaultOpen ?? true);
  }

  setOpen(value: boolean | ((prev: boolean) => boolean)): void {
    const next = typeof value === 'function' ? value(this.open()) : value;
    this.open.set(next);
    this.persistOpen(next);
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
    try {
      this.document.defaultView?.localStorage?.setItem(this.storageKey, String(next));
    } catch {
      // Ignore restricted storage environments.
    }
  }
}
