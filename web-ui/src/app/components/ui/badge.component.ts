import { Component, input } from '@angular/core';

@Component({
  selector: 'lk-badge',
  template: `<span [class]="classes()"><ng-content /></span>`,
})
export class LkBadgeComponent {
  readonly tone = input<'neutral' | 'primary' | 'danger' | 'accent'>('neutral');

  protected classes(): string {
    const base = 'inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium';
    switch (this.tone()) {
      case 'primary':
        return `${base} bg-[var(--primary)] text-[var(--primary-foreground)]`;
      case 'danger':
        return `${base} bg-[var(--destructive)] text-[var(--destructive-foreground)]`;
      case 'accent':
        return `${base} bg-[var(--accent)] text-[var(--accent-foreground)]`;
      default:
        return `${base} border bg-[var(--muted)] text-[var(--foreground)]`;
    }
  }
}
