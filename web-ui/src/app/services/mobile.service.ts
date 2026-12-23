import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import {
  DestroyRef,
  inject,
  Injectable,
  PLATFORM_ID,
  signal,
  type Signal,
} from '@angular/core';

export const MOBILE_BREAKPOINT = 768;

/**
 * SSR-safe, signal-based responsive viewport service defaulting to `< 768px`.
 */
@Injectable({ providedIn: 'root' })
export class MobileService {
  private readonly platformId = inject(PLATFORM_ID);
  private readonly document = inject(DOCUMENT);
  private readonly destroyRef = inject(DestroyRef);

  readonly isMobile = this.observeBreakpoint(MOBILE_BREAKPOINT);

  observeBreakpoint(maxWidthPx = MOBILE_BREAKPOINT): Signal<boolean> {
    const state = signal(false);

    if (!isPlatformBrowser(this.platformId)) {
      return state.asReadonly();
    }

    const win = this.document.defaultView;
    if (!win || typeof win.matchMedia !== 'function') {
      return state.asReadonly();
    }

    const mql = win.matchMedia(`(max-width: ${maxWidthPx - 1}px)`);
    state.set(mql.matches);

    const onChange = (event: MediaQueryListEvent) => {
      state.set(event.matches);
    };

    if (typeof mql.addEventListener === 'function') {
      mql.addEventListener('change', onChange);
      this.destroyRef.onDestroy(() => mql.removeEventListener('change', onChange));
    } else if (typeof mql.addListener === 'function') {
      mql.addListener(onChange);
      this.destroyRef.onDestroy(() => mql.removeListener(onChange));
    }

    return state.asReadonly();
  }
}

/**
 * Injects a reactive signal tracking whether the viewport is narrower than `breakpointPx`.
 */
export function injectIsMobile(breakpointPx = MOBILE_BREAKPOINT): Signal<boolean> {
  const service = inject(MobileService);
  return breakpointPx === MOBILE_BREAKPOINT
    ? service.isMobile
    : service.observeBreakpoint(breakpointPx);
}
