import {
  booleanAttribute,
  Component,
  computed,
  Directive,
  ElementRef,
  inject,
  InjectionToken,
  input,
  model,
  type Signal,
} from '@angular/core';
import { cn } from '../../../lib/utils/cn';

export interface LkCollapsibleContext {
  readonly open: Signal<boolean>;
  readonly disabled?: Signal<boolean>;
  readonly contentId?: string;
  toggle(): void;
}

export const LK_COLLAPSIBLE = new InjectionToken<LkCollapsibleContext>('LK_COLLAPSIBLE');

let nextCollapsibleId = 0;

/**
 * Interactive disclosure container synchronizing `open` `model()` state,
 * `data-state` attributes, and descendant `LkCollapsibleTrigger` / `LkCollapsibleContent`.
 * Can be used as `<lk-collapsible>` or as an attribute directive (`[lkCollapsible]`).
 */
@Directive({
  selector: 'lk-collapsible, [lkCollapsible]',
  providers: [{ provide: LK_COLLAPSIBLE, useExisting: LkCollapsible }],
  host: {
    'data-slot': 'collapsible',
    '[attr.data-state]': 'open() ? "open" : "closed"',
    '[attr.data-disabled]': 'disabled() ? "" : null',
    '[class.block]': 'isElement',
  },
})
export class LkCollapsible implements LkCollapsibleContext {
  private readonly el = inject(ElementRef<HTMLElement>);
  protected readonly isElement = this.el.nativeElement.tagName === 'LK-COLLAPSIBLE';

  readonly open = model(false);
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly contentId = `lk-collapsible-content-${++nextCollapsibleId}`;

  toggle(): void {
    if (this.disabled()) return;
    this.open.update((prev) => !prev);
  }
}

/**
 * Trigger directive for `LkCollapsible`. Toggles disclosure state on click and keyboard activation.
 */
@Directive({
  selector: '[lkCollapsibleTrigger], lk-collapsible-trigger',
  host: {
    'data-slot': 'collapsible-trigger',
    '[attr.data-state]': 'collapsible.open() ? "open" : "closed"',
    '[attr.aria-expanded]': 'collapsible.open()',
    '[attr.aria-controls]': 'collapsible.contentId ?? null',
    '[attr.aria-disabled]': 'isDisabled() ? "true" : null',
    '[attr.data-disabled]': 'isDisabled() ? "" : null',
    '(click)': 'onClick($event)',
    '(keydown.enter)': 'onKeydown($event)',
    '(keydown.space)': 'onKeydown($event)',
  },
})
export class LkCollapsibleTrigger {
  protected readonly collapsible = inject(LK_COLLAPSIBLE);
  private readonly el = inject(ElementRef<HTMLElement>);

  protected readonly isDisabled = computed(() => this.collapsible.disabled?.() ?? false);

  protected onClick(event: MouseEvent): void {
    if (this.isDisabled()) {
      event.preventDefault();
      return;
    }
    this.collapsible.toggle();
  }

  protected onKeydown(event: Event): void {
    const tag = this.el.nativeElement.tagName;
    if (tag === 'BUTTON' || tag === 'A') {
      return;
    }
    const target = event.target as HTMLElement | null;
    if (target && target !== this.el.nativeElement && target.closest('button, a[href], input, select, textarea')) {
      return;
    }
    event.preventDefault();
    if (!this.isDisabled()) {
      this.collapsible.toggle();
    }
  }
}

/**
 * Collapsible content container with smooth CSS grid-row transition.
 */
@Component({
  selector: 'lk-collapsible-content',
  template: `
    <div
      class="lk-disclosure-panel"
      [attr.id]="collapsible.contentId ?? null"
      [attr.data-state]="collapsible.open() ? 'open' : 'closed'"
      [attr.inert]="!collapsible.open() ? '' : null"
      [attr.aria-hidden]="!collapsible.open() ? 'true' : null"
    >
      <div class="lk-disclosure-inner">
        <ng-content />
      </div>
    </div>
  `,
  host: {
    '[class]': 'hostClasses()',
    'data-slot': 'collapsible-content',
    '[attr.data-state]': 'collapsible.open() ? "open" : "closed"',
  },
})
export class LkCollapsibleContent {
  protected readonly collapsible = inject(LK_COLLAPSIBLE);
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() => cn('block', this.class()));
}
