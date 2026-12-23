import {
  CdkMenu,
  CdkMenuGroup,
  CdkMenuItem,
  CdkMenuItemCheckbox,
  CdkMenuItemRadio,
  CdkMenuTrigger,
} from '@angular/cdk/menu';
import {
  booleanAttribute,
  Component,
  computed,
  Directive,
  effect,
  inject,
  InjectionToken,
  input,
  model,
  signal,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { LucideCheck, LucideChevronRight, LucideCircle } from '@lucide/angular';
import { cn } from '../../../lib/utils/cn';
import {
  buildConnectedPositions,
  type OverlayAlign,
  type OverlaySide,
} from '../../../lib/utils/overlay-positions';
import {
  MENU_INDICATOR_ITEM_CLASSES,
  MENU_SEPARATOR_CLASSES,
  MENU_SHORTCUT_CLASSES,
  menuContentVariants,
  menuItemVariants,
  menuLabelVariants,
  menuSubTriggerVariants,
  type MenuItemVariant,
} from '../menu/menu-variants';

export const LK_DROPDOWN_MENU_RADIO_GROUP = new InjectionToken<LkDropdownMenuRadioGroup>(
  'LK_DROPDOWN_MENU_RADIO_GROUP',
);

/**
 * Trigger directive opening a `LkDropdownMenuContent` template via `@angular/cdk/menu`.
 */
@Directive({
  selector: '[lkDropdownMenuTrigger]',
  hostDirectives: [
    {
      directive: CdkMenuTrigger,
      inputs: ['cdkMenuTriggerFor: lkDropdownMenuTrigger', 'cdkMenuPosition: menuPosition'],
    },
  ],
  host: {
    'data-slot': 'dropdown-menu-trigger',
    '[attr.data-state]': 'isOpen() ? "open" : "closed"',
  },
})
export class LkDropdownMenuTrigger {
  private readonly cdkTrigger = inject(CdkMenuTrigger, { self: true });
  readonly side = input<OverlaySide | undefined>(undefined);
  readonly align = input<OverlayAlign | undefined>(undefined);
  readonly sideOffset = input<number>(4);
  readonly isOpen = signal(false);

  constructor() {
    this.cdkTrigger.opened.pipe(takeUntilDestroyed()).subscribe(() => this.isOpen.set(true));
    this.cdkTrigger.closed.pipe(takeUntilDestroyed()).subscribe(() => this.isOpen.set(false));

    effect(() => {
      const s = this.side();
      const a = this.align();
      if (s !== undefined || a !== undefined) {
        this.cdkTrigger.menuPosition = buildConnectedPositions(
          s ?? 'bottom',
          a ?? 'start',
          this.sideOffset(),
        );
      }
    });
  }
}

/**
 * Dropdown menu overlay panel (`role="menu"`).
 */
@Component({
  selector: 'lk-dropdown-menu-content',
  hostDirectives: [CdkMenu],
  template: `<ng-content />`,
  host: {
    '[class]': 'hostClasses()',
    'data-slot': 'dropdown-menu-content',
  },
})
export class LkDropdownMenuContent {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() => cn(menuContentVariants(), this.class()));
}

/**
 * Semantic group container inside a dropdown menu.
 */
@Directive({
  selector: 'lk-dropdown-menu-group, [lkDropdownMenuGroup]',
  hostDirectives: [CdkMenuGroup],
  host: {
    'data-slot': 'dropdown-menu-group',
  },
})
export class LkDropdownMenuGroup {}

/**
 * Section label inside a dropdown menu.
 */
@Directive({
  selector: 'lk-dropdown-menu-label, [lkDropdownMenuLabel]',
  host: {
    'data-slot': 'dropdown-menu-label',
    '[attr.data-inset]': 'inset() ? "" : null',
    '[class]': 'hostClasses()',
  },
})
export class LkDropdownMenuLabel {
  readonly inset = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(menuLabelVariants({ inset: this.inset() }), 'block', this.class()),
  );
}

/**
 * Actionable menu item (`role="menuitem"`) supporting `default` and `destructive` variants.
 */
@Directive({
  selector: 'button[lkDropdownMenuItem], a[lkDropdownMenuItem], [lkDropdownMenuItem]',
  hostDirectives: [
    {
      directive: CdkMenuItem,
      inputs: ['cdkMenuItemDisabled: disabled'],
      outputs: ['cdkMenuItemTriggered: triggered'],
    },
  ],
  host: {
    'data-slot': 'dropdown-menu-item',
    '[attr.data-variant]': 'variant()',
    '[attr.data-inset]': 'inset() ? "" : null',
    '[class]': 'hostClasses()',
  },
})
export class LkDropdownMenuItem {
  readonly variant = input<MenuItemVariant>('default');
  readonly inset = input(false, { transform: booleanAttribute });
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(
      menuItemVariants({ variant: this.variant(), inset: this.inset() }),
      'w-full text-left',
      this.class(),
    ),
  );
}

/**
 * Checkable menu item (`role="menuitemcheckbox"`) with two-way `checked` `model()`.
 */
@Component({
  selector: 'button[lkDropdownMenuCheckboxItem], [lkDropdownMenuCheckboxItem]',
  imports: [LucideCheck],
  hostDirectives: [
    {
      directive: CdkMenuItemCheckbox,
      inputs: ['cdkMenuItemDisabled: disabled'],
    },
  ],
  template: `
    <span class="pointer-events-none absolute left-2 flex size-3.5 items-center justify-center">
      @if (checked()) {
        <svg lucideCheck aria-hidden="true" class="size-4" />
      }
    </span>
    <ng-content />
  `,
  host: {
    'data-slot': 'dropdown-menu-checkbox-item',
    '[attr.data-state]': 'checked() ? "checked" : "unchecked"',
    '[class]': 'hostClasses()',
  },
})
export class LkDropdownMenuCheckboxItem {
  private readonly cdkCheckbox = inject(CdkMenuItemCheckbox, { self: true });

  readonly checked = model(false);
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(MENU_INDICATOR_ITEM_CLASSES, 'w-full text-left', this.class()),
  );

  constructor() {
    effect(() => {
      this.cdkCheckbox.checked = this.checked();
    });
    this.cdkCheckbox.triggered
      .pipe(takeUntilDestroyed())
      .subscribe(() => this.checked.update((prev) => !prev));
  }
}

/**
 * Radio group coordinating mutually exclusive `LkDropdownMenuRadioItem` selections.
 */
@Directive({
  selector: 'lk-dropdown-menu-radio-group, [lkDropdownMenuRadioGroup]',
  hostDirectives: [CdkMenuGroup],
  providers: [{ provide: LK_DROPDOWN_MENU_RADIO_GROUP, useExisting: LkDropdownMenuRadioGroup }],
  host: {
    'data-slot': 'dropdown-menu-radio-group',
  },
})
export class LkDropdownMenuRadioGroup {
  readonly value = model<string | undefined>(undefined);
}

/**
 * Radio menu item (`role="menuitemradio"`) bound to an enclosing `LkDropdownMenuRadioGroup`.
 */
@Component({
  selector: 'button[lkDropdownMenuRadioItem], [lkDropdownMenuRadioItem]',
  imports: [LucideCircle],
  hostDirectives: [
    {
      directive: CdkMenuItemRadio,
      inputs: ['cdkMenuItemDisabled: disabled'],
    },
  ],
  template: `
    <span class="pointer-events-none absolute left-2 flex size-3.5 items-center justify-center">
      @if (isChecked()) {
        <svg lucideCircle aria-hidden="true" class="size-2 fill-current" />
      }
    </span>
    <ng-content />
  `,
  host: {
    'data-slot': 'dropdown-menu-radio-item',
    '[attr.data-state]': 'isChecked() ? "checked" : "unchecked"',
    '[class]': 'hostClasses()',
  },
})
export class LkDropdownMenuRadioItem {
  private readonly cdkRadio = inject(CdkMenuItemRadio, { self: true });
  private readonly group = inject(LK_DROPDOWN_MENU_RADIO_GROUP);

  readonly value = input.required<string>();
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  readonly isChecked = computed(() => this.group.value() === this.value());
  protected readonly hostClasses = computed(() =>
    cn(MENU_INDICATOR_ITEM_CLASSES, 'w-full text-left', this.class()),
  );

  constructor() {
    effect(() => {
      this.cdkRadio.checked = this.isChecked();
    });
    this.cdkRadio.triggered
      .pipe(takeUntilDestroyed())
      .subscribe(() => this.group.value.set(this.value()));
  }
}

/**
 * Submenu trigger item opening a nested `LkDropdownMenuSubContent` template.
 */
@Component({
  selector: 'button[lkDropdownMenuSubTrigger], [lkDropdownMenuSubTrigger]',
  imports: [LucideChevronRight],
  hostDirectives: [
    {
      directive: CdkMenuItem,
      inputs: ['cdkMenuItemDisabled: disabled'],
    },
    {
      directive: CdkMenuTrigger,
      inputs: ['cdkMenuTriggerFor: lkDropdownMenuSubTrigger'],
    },
  ],
  template: `
    <ng-content />
    <svg lucideChevronRight aria-hidden="true" class="ml-auto size-4" />
  `,
  host: {
    'data-slot': 'dropdown-menu-sub-trigger',
    '[attr.data-inset]': 'inset() ? "" : null',
    '[class]': 'hostClasses()',
  },
})
export class LkDropdownMenuSubTrigger {
  readonly inset = input(false, { transform: booleanAttribute });
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  protected readonly hostClasses = computed(() =>
    cn(menuSubTriggerVariants({ inset: this.inset() }), 'w-full text-left', this.class()),
  );
}

/**
 * Submenu overlay panel.
 */
@Component({
  selector: 'lk-dropdown-menu-sub-content',
  hostDirectives: [CdkMenu],
  template: `<ng-content />`,
  host: {
    '[class]': 'hostClasses()',
    'data-slot': 'dropdown-menu-sub-content',
  },
})
export class LkDropdownMenuSubContent {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() =>
    cn(menuContentVariants(), 'shadow-lg', this.class()),
  );
}

/**
 * Horizontal divider inside a dropdown menu.
 */
@Directive({
  selector: 'lk-dropdown-menu-separator, [lkDropdownMenuSeparator]',
  host: {
    role: 'separator',
    'data-slot': 'dropdown-menu-separator',
    '[class]': 'hostClasses()',
  },
})
export class LkDropdownMenuSeparator {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() => cn(MENU_SEPARATOR_CLASSES, 'block', this.class()));
}

/**
 * Right-aligned keyboard shortcut hint inside a menu item.
 */
@Directive({
  selector: 'span[lkDropdownMenuShortcut], lk-dropdown-menu-shortcut',
  host: {
    'data-slot': 'dropdown-menu-shortcut',
    '[class]': 'hostClasses()',
  },
})
export class LkDropdownMenuShortcut {
  readonly class = input<string>('');
  protected readonly hostClasses = computed(() => cn(MENU_SHORTCUT_CLASSES, this.class()));
}
