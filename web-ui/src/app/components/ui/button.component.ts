import { Component, input } from '@angular/core';

@Component({
  selector: 'lk-button',
  template: `
    <button
      [type]="type()"
      [disabled]="disabled()"
      [attr.aria-label]="ariaLabel() || null"
      [class]="classes()"
    >
      <ng-content />
    </button>
  `,
})
export class LkButtonComponent {
  readonly variant = input<'primary' | 'secondary' | 'outline' | 'destructive' | 'ghost'>('secondary');
  readonly size = input<'sm' | 'md'>('md');
  readonly type = input<'button' | 'submit' | 'reset'>('button');
  readonly disabled = input(false);
  readonly ariaLabel = input<string | null>(null);

  protected classes(): string {
    const base =
      'inline-flex items-center justify-center rounded-md font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed';
    const sz = this.size() === 'sm' ? 'px-2.5 py-1 text-xs' : 'px-3.5 py-2 text-sm';
    switch (this.variant()) {
      case 'primary':
        return `${base} ${sz} bg-[var(--primary)] text-[var(--primary-foreground)] hover:opacity-90`;
      case 'destructive':
        return `${base} ${sz} bg-[var(--destructive)] text-[var(--destructive-foreground)] hover:opacity-90`;
      case 'outline':
        return `${base} ${sz} border bg-transparent text-[var(--foreground)] hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)]`;
      case 'ghost':
        return `${base} ${sz} bg-transparent text-[var(--foreground)] hover:bg-[var(--muted)]`;
      default:
        return `${base} ${sz} bg-[var(--secondary)] text-[var(--secondary-foreground)] hover:opacity-90`;
    }
  }
}
