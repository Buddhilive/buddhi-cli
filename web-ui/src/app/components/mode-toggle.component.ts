import { Component, inject } from '@angular/core';
import { ThemeService } from '../core/state/theme.service';

@Component({
  selector: 'app-mode-toggle',
  template: `
    <button
      type="button"
      class="rounded-md border px-2 py-1 text-xs font-medium hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)]"
      [attr.aria-label]="'Switch to ' + (theme.resolvedMode() === 'dark' ? 'light' : 'dark') + ' theme'"
      (click)="theme.toggle()"
    >
      {{ theme.resolvedMode() === 'dark' ? 'Light' : 'Dark' }}
    </button>
  `,
})
export class ModeToggleComponent {
  protected readonly theme = inject(ThemeService);
}
