import { Component, input } from '@angular/core';

@Component({
  selector: 'lk-card',
  template: `
    <section
      class="rounded-xl border bg-[var(--card)] p-4 text-[var(--card-foreground)]"
      [attr.aria-label]="heading() || null"
    >
      @if (heading()) {
        <h2 class="mb-2 text-sm font-semibold tracking-tight">{{ heading() }}</h2>
      }
      <ng-content />
    </section>
  `,
})
export class LkCardComponent {
  readonly heading = input<string>('');
}
