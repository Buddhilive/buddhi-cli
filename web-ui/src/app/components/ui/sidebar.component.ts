import { Component, Injectable, inject, signal } from '@angular/core';
import { LucidePanelLeftClose, LucidePanelLeftOpen } from '@lucide/angular';

@Injectable()
export class LkSidebarState {
  readonly collapsed = signal(false);

  toggle(): void {
    this.collapsed.update((v) => !v);
  }
}

@Component({
  selector: 'lk-sidebar-provider',
  providers: [LkSidebarState],
  template: `
    <div class="flex h-svh w-full overflow-hidden bg-[var(--background)] text-[var(--foreground)]">
      <ng-content />
    </div>
  `,
})
export class LkSidebarProviderComponent {}

@Component({
  selector: 'lk-sidebar',
  imports: [LucidePanelLeftClose, LucidePanelLeftOpen],
  template: `
    <div
      class="flex shrink-0 flex-col border-r bg-[var(--sidebar)] p-3 text-[var(--sidebar-foreground)] transition-[width] duration-150"
      [class.w-60]="!state.collapsed()"
      [class.w-16]="state.collapsed()"
    >
      <div class="mb-4 flex items-center justify-between gap-2 px-1">
        @if (!state.collapsed()) {
          <span class="text-sm font-semibold tracking-tight">Buddhi</span>
        }
        <button
          type="button"
          class="inline-flex min-h-8 min-w-8 items-center justify-center rounded-md border px-1.5 text-xs hover:bg-[var(--sidebar-accent)]"
          [attr.aria-label]="state.collapsed() ? 'Expand sidebar' : 'Collapse sidebar'"
          [attr.aria-expanded]="!state.collapsed()"
          (click)="state.toggle()"
        >
          @if (state.collapsed()) {
            <svg lucidePanelLeftOpen [size]="16" aria-hidden="true"></svg>
          } @else {
            <svg lucidePanelLeftClose [size]="16" aria-hidden="true"></svg>
          }
        </button>
      </div>
      <ng-content />
    </div>
  `,
})
export class LkSidebarComponent {
  protected readonly state = inject(LkSidebarState);
}

@Component({
  selector: 'lk-sidebar-inset',
  template: `
    <div class="flex min-w-0 flex-1 flex-col overflow-hidden">
      <ng-content />
    </div>
  `,
})
export class LkSidebarInsetComponent {}
