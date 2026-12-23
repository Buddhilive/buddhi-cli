import { Injectable, signal } from '@angular/core';

export type ToastType = 'default' | 'success' | 'info' | 'warning' | 'error' | 'loading';

export type ToastPosition =
  | 'top-left'
  | 'top-center'
  | 'top-right'
  | 'bottom-left'
  | 'bottom-center'
  | 'bottom-right';

export interface ToastAction {
  readonly label: string;
  readonly onClick: (event: MouseEvent) => void;
}

export interface ToastOptions {
  readonly id?: string;
  readonly description?: string;
  readonly duration?: number;
  readonly dismissible?: boolean;
  readonly action?: ToastAction;
  readonly cancel?: ToastAction;
}

export interface ToastItem {
  readonly id: string;
  readonly type: ToastType;
  readonly title: string;
  readonly description?: string;
  readonly duration: number;
  readonly dismissible: boolean;
  readonly action?: ToastAction;
  readonly cancel?: ToastAction;
}

export interface ToastPromiseMessages<T> {
  readonly loading: string;
  readonly success: string | ((data: T) => string);
  readonly error: string | ((error: unknown) => string);
}

let nextToastId = 0;

@Injectable({ providedIn: 'root' })
export class LkToastService {
  private readonly _toasts = signal<readonly ToastItem[]>([]);
  readonly toasts = this._toasts.asReadonly();

  toast(title: string, options?: ToastOptions): string {
    return this.add('default', title, options);
  }

  success(title: string, options?: ToastOptions): string {
    return this.add('success', title, options);
  }

  info(title: string, options?: ToastOptions): string {
    return this.add('info', title, options);
  }

  warning(title: string, options?: ToastOptions): string {
    return this.add('warning', title, options);
  }

  error(title: string, options?: ToastOptions): string {
    return this.add('error', title, options);
  }

  loading(title: string, options?: ToastOptions): string {
    return this.add('loading', title, { duration: Infinity, ...options });
  }

  dismiss(id?: string): void {
    if (id === undefined) {
      this._toasts.set([]);
      return;
    }
    this._toasts.update((list) => list.filter((item) => item.id !== id));
  }

  async promise<T>(
    promiseOrFn: Promise<T> | (() => Promise<T>),
    messages: ToastPromiseMessages<T>,
    options?: ToastOptions,
  ): Promise<T> {
    const id = this.loading(messages.loading, options);
    try {
      const target = typeof promiseOrFn === 'function' ? promiseOrFn() : promiseOrFn;
      const result = await target;
      const title =
        typeof messages.success === 'function' ? messages.success(result) : messages.success;
      this.add('success', title, { ...options, id });
      return result;
    } catch (err) {
      const title = typeof messages.error === 'function' ? messages.error(err) : messages.error;
      this.add('error', title, { ...options, id });
      throw err;
    }
  }

  private add(type: ToastType, title: string, options?: ToastOptions): string {
    const id = options?.id ?? `lk-toast-${++nextToastId}`;
    const hasInteractiveActions = Boolean(options?.action || options?.cancel);
    const defaultDuration =
      type === 'loading' || hasInteractiveActions ? Infinity : 4000;

    const item: ToastItem = {
      id,
      type,
      title,
      description: options?.description,
      duration: options?.duration ?? defaultDuration,
      dismissible: options?.dismissible ?? true,
      action: options?.action,
      cancel: options?.cancel,
    };

    this._toasts.update((list) => {
      const existingIdx = list.findIndex((t) => t.id === id);
      if (existingIdx >= 0) {
        const next = [...list];
        next[existingIdx] = item;
        return next;
      }
      return [...list, item];
    });

    return id;
  }
}
