import { Component, ElementRef, effect, input, output, viewChild } from '@angular/core';

@Component({
  selector: 'lk-dialog',
  template: `
    <dialog
      #dlg
      aria-modal="true"
      [attr.aria-label]="label()"
      class="m-auto w-full max-w-lg rounded-xl border bg-[var(--popover)] p-5 text-[var(--popover-foreground)] shadow-lg backdrop:bg-black/50"
      (cancel)="onCancel($event)"
    >
      <div class="mb-3 flex items-center justify-between gap-4">
        <h2 class="text-base font-semibold">{{ label() }}</h2>
        <button
          type="button"
          class="rounded border px-2 py-1 text-xs hover:bg-[var(--muted)]"
          aria-label="Close dialog (Esc)"
          (click)="closed.emit()"
        >
          Esc
        </button>
      </div>
      <ng-content />
    </dialog>
  `,
})
export class LkDialogComponent {
  readonly open = input(false);
  readonly label = input('Dialog');
  readonly closed = output<void>();
  private readonly dlg = viewChild<ElementRef<HTMLDialogElement>>('dlg');

  constructor() {
    effect(() => {
      const el = this.dlg()?.nativeElement;
      if (!el) return;
      if (this.open()) {
        if (!el.open && typeof el.showModal === 'function') el.showModal();
      } else if (el.open && typeof el.close === 'function') {
        el.close();
      }
    });
  }

  protected onCancel(ev: Event): void {
    ev.preventDefault();
    this.closed.emit();
  }
}
