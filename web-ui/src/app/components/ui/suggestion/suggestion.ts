import { computed, Directive, ElementRef, inject, input, output } from '@angular/core';
import { cn } from '../../../lib/utils/cn';
import { buttonVariants, type ButtonSize, type ButtonVariant } from '../button';

/**
 * Horizontally scrollable row of one-click prompt suggestions.
 */
@Directive({
  selector: 'lk-suggestions, [lkSuggestions]',
  host: {
    'data-slot': 'suggestions',
    role: 'group',
    'aria-label': 'Suggested prompts',
    '[class]': 'hostClass()',
    '(wheel)': 'onWheel($event)',
  },
})
export class LkSuggestions {
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'flex w-full min-w-0 items-center gap-2 overflow-x-auto overscroll-x-contain py-1 scroll-fade-x scrollbar-none',
      this.class(),
    ),
  );

  protected onWheel(event: WheelEvent): void {
    const node = this.el.nativeElement;
    if (node.scrollWidth <= node.clientWidth) return;
    if (Math.abs(event.deltaY) > Math.abs(event.deltaX) && event.deltaY !== 0) {
      node.scrollLeft += event.deltaY;
      event.preventDefault();
    }
  }
}

/**
 * Clickable suggestion action chip emitting its prompt text when activated.
 */
@Directive({
  selector: 'button[lkSuggestion], lk-suggestion',
  host: {
    'data-slot': 'suggestion',
    type: 'button',
    '[class]': 'hostClass()',
    '(click)': 'handleClick()',
  },
})
export class LkSuggestion {
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);

  readonly suggestion = input<string>('');
  readonly lkSuggestion = input<string>('');
  readonly variant = input<ButtonVariant>('outline');
  readonly size = input<ButtonSize>('sm');
  readonly class = input<string>('');

  readonly suggestionClick = output<string>();

  protected readonly hostClass = computed(() =>
    cn(
      buttonVariants({ variant: this.variant(), size: this.size() }),
      'shrink-0 cursor-pointer rounded-full px-4 font-normal',
      this.class(),
    ),
  );

  protected handleClick(): void {
    const text =
      this.suggestion().trim() ||
      this.lkSuggestion().trim() ||
      this.el.nativeElement.textContent?.trim() ||
      '';
    this.suggestionClick.emit(text);
  }
}
