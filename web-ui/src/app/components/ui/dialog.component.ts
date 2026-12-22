import { A11yModule } from '@angular/cdk/a11y';
import { Component, ElementRef, effect, input, output, viewChild } from '@angular/core';

let nextDialogId = 1;

@Component({
  selector: 'lk-dialog',
  imports: [A11yModule],
  template: `
    <dialog
      #dlg
      aria-modal="true"
      [attr.aria-labelledby]="headingId"
      [cdkTrapFocus]="open()"
      [cdkTrapFocusAutoCapture]="open()"
      class="m-auto w-full max-w-lg rounded-xl border bg-[var(--popover)] p-5 text-[var(--popover-foreground)] shadow-lg backdrop:bg-black/50"
      (cancel)="onCancel($event)"
    >
      <div class="mb-3 flex items-center justify-between gap-4">
        <h2 [id]="headingId" class="text-base font-semibold">{{ label() }}</h2>
        <button
          type="button"
          class="min-h-8 min-w-8 rounded border px-2 py-1 text-xs hover:bg-[var(--muted)]"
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
  protected readonly headingId = `lk-dialog-title-${nextDialogId++}`;
  private readonly dlg = viewChild<ElementRef<HTMLDialogElement>>('dlg');
  private previousFocus: HTMLElement | null = null;

  constructor() {
    effect(() => {
      const el = this.dlg()?.nativeElement;
      if (!el) return;
      if (this.open()) {
        if (typeof document !== 'undefined' && document.activeElement instanceof HTMLElement) {
          this.previousFocus = document.activeElement;
        }
        if (!el.open && typeof el.showModal === 'function') el.showModal();
      } else if (el.open && typeof el.close === 'function') {
        el.close();
        this.previousFocus?.focus();
        this.previousFocus = null;
      }
    });
  }

  protected onCancel(ev: Event): void {
    ev.preventDefault();
    this.closed.emit();
  }
}
