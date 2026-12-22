import { Component, Injectable, inject, signal } from '@angular/core';
import { LkButtonComponent } from './button.component';

export interface LkToastItem {
  id: string;
  title: string;
  description?: string;
  tone: 'info' | 'warning' | 'danger';
  actionable?: boolean;
}

@Injectable({ providedIn: 'root' })
export class LkToasterService {
  readonly toasts = signal<LkToastItem[]>([]);

  push(item: Omit<LkToastItem, 'id'>): string {
    const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    this.toasts.update((list) => [...list, { ...item, id }]);
    if (!item.actionable) {
      setTimeout(() => this.dismiss(id), 6000);
    }
    return id;
  }

  dismiss(id: string): void {
    this.toasts.update((list) => list.filter((t) => t.id !== id));
  }
}

@Component({
  selector: 'lk-toaster',
  imports: [LkButtonComponent],
  template: `
    <div
      aria-label="Notifications"
      class="pointer-events-none fixed right-4 bottom-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2"
    >
      @for (toast of toaster.toasts(); track toast.id) {
        <div
          [attr.role]="toast.tone === 'danger' ? 'alert' : 'status'"
          class="pointer-events-auto rounded-lg border bg-[var(--popover)] p-3 text-xs text-[var(--popover-foreground)] shadow-md"
        >
          <div class="flex items-start justify-between gap-2">
            <div>
              <p class="font-semibold">{{ toast.title }}</p>
              @if (toast.description) {
                <p class="mt-0.5 text-[var(--muted-foreground)]">{{ toast.description }}</p>
              }
            </div>
            <lk-button
              variant="ghost"
              size="sm"
              ariaLabel="Dismiss notification"
              (click)="toaster.dismiss(toast.id)"
            >
              Dismiss
            </lk-button>
          </div>
        </div>
      }
    </div>
  `,
})
export class LkToasterComponent {
  protected readonly toaster = inject(LkToasterService);
}
