import { Component, computed, input } from '@angular/core';
import { cva } from 'class-variance-authority';
import { cn } from './cn';

const buttonVariants = cva(
  'inline-flex min-h-8 min-w-8 items-center justify-center gap-1.5 rounded-md font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed',
  {
    variants: {
      variant: {
        primary: 'bg-[var(--primary)] text-[var(--primary-foreground)] hover:opacity-90',
        secondary: 'bg-[var(--secondary)] text-[var(--secondary-foreground)] hover:opacity-90',
        destructive: 'bg-[var(--destructive)] text-[var(--destructive-foreground)] hover:opacity-90',
        outline:
          'border bg-transparent text-[var(--foreground)] hover:bg-[var(--accent)] hover:text-[var(--accent-foreground)]',
        ghost: 'bg-transparent text-[var(--foreground)] hover:bg-[var(--muted)]',
      },
      size: {
        sm: 'px-2.5 py-1 text-xs',
        md: 'px-3.5 py-2 text-sm',
      },
    },
    defaultVariants: {
      variant: 'secondary',
      size: 'md',
    },
  },
);

@Component({
  selector: 'lk-button',
  template: `
    <button
      [type]="type()"
      [disabled]="disabled()"
      [attr.aria-label]="ariaLabel() || null"
      [attr.aria-expanded]="ariaExpanded() === null ? null : ariaExpanded()"
      [attr.aria-controls]="ariaControls() || null"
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
  readonly ariaExpanded = input<boolean | null>(null);
  readonly ariaControls = input<string | null>(null);
  readonly extraClass = input<string>('');

  protected readonly classes = computed(() =>
    cn(buttonVariants({ variant: this.variant(), size: this.size() }), this.extraClass()),
  );
}
