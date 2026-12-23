import { type Signal, type WritableSignal } from '@angular/core';

export interface LkModalContext {
  readonly open: Signal<boolean>;
  readonly titleId: Signal<string>;
  readonly descriptionId: Signal<string>;
  readonly hasTitle: Signal<boolean>;
  readonly hasDescription: Signal<boolean>;
  readonly setOpen: (value: boolean) => void;
  readonly registerTrigger: (el: HTMLElement | null) => void;
  readonly registerTitle: (present: boolean) => void;
  readonly registerDescription: (present: boolean) => void;
  readonly restoreFocus: () => void;
}

/**
 * Synchronizes a native `<dialog>` element's top-layer modal state with a boolean signal,
 * with feature-detection guards for SSR and jsdom.
 */
export function syncDialogOpenState(
  dialog: HTMLDialogElement | undefined,
  isOpen: boolean,
  restoreFocus: () => void,
  wasOpen: WritableSignal<boolean>,
): void {
  if (!dialog) return;

  if (isOpen) {
    if (!wasOpen()) {
      wasOpen.set(true);
    }
    if (!dialog.open) {
      if (typeof dialog.showModal === 'function') {
        try {
          dialog.showModal();
        } catch {
          dialog.setAttribute('open', '');
        }
      } else {
        dialog.setAttribute('open', '');
      }
    }
  } else if (wasOpen()) {
    wasOpen.set(false);
    if (dialog.open) {
      if (typeof dialog.close === 'function') {
        try {
          dialog.close();
        } catch {
          dialog.removeAttribute('open');
        }
      } else {
        dialog.removeAttribute('open');
      }
    }
    restoreFocus();
  }
}

/**
 * Determines whether a click event landed on the `<dialog>` backdrop outside its surface bounds.
 */
export function isDialogBackdropClick(
  dialog: HTMLDialogElement | undefined,
  event: MouseEvent,
): boolean {
  if (!dialog || event.target !== dialog) {
    return false;
  }
  const rect = dialog.getBoundingClientRect();
  if (rect.width === 0 && rect.height === 0) {
    return true;
  }
  return (
    event.clientX < rect.left ||
    event.clientX > rect.right ||
    event.clientY < rect.top ||
    event.clientY > rect.bottom
  );
}
