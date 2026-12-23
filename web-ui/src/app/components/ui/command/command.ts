import { DOCUMENT } from '@angular/common';
import {
  Component,
  computed,
  DestroyRef,
  Directive,
  effect,
  ElementRef,
  inject,
  InjectionToken,
  input,
  model,
  type OnDestroy,
  output,
  signal,
} from '@angular/core';
import { LucideSearch } from '@lucide/angular';
import { cn } from '../../../lib/utils/cn';
import { nextLkId } from '../../../lib/utils/form-control';
import {
  LkDialog,
  LkDialogContent,
  LkDialogDescription,
  LkDialogHeader,
  LkDialogTitle,
} from '../dialog';

export interface LkCommandContext {
  listboxId: string;
  query: ReturnType<typeof signal<string>>;
  activeId: ReturnType<typeof signal<string | null>>;
  activeValue: ReturnType<typeof signal<string | null>>;
  visibleCount: () => number;
  moveActive: (delta: 1 | -1 | 'first' | 'last') => void;
  selectActive: () => void;
  notifyItemSelect: (item: LkCommandItem) => void;
  registerItem?: (item: LkCommandItem) => void;
  unregisterItem?: (item: LkCommandItem) => void;
}

export const LK_COMMAND_CONTEXT = new InjectionToken<LkCommandContext>('LK_COMMAND_CONTEXT');

export interface LkCommandGroupContext {
  registerItem: (item: LkCommandItem) => void;
  unregisterItem: (item: LkCommandItem) => void;
}

export const LK_COMMAND_GROUP_CONTEXT = new InjectionToken<LkCommandGroupContext>(
  'LK_COMMAND_GROUP_CONTEXT',
);

export function createCommandState(
  prefix: string,
  onSelect?: (value: string) => void,
): LkCommandContext {
  const query = signal<string>('');
  const activeId = signal<string | null>(null);
  const activeValue = signal<string | null>(null);
  const registeredItems = signal<readonly LkCommandItem[]>([]);

  const visibleItems = computed(() => registeredItems().filter((i) => i.matchesQuery()));
  const visibleCount = computed(() => visibleItems().length);

  const moveActive = (delta: 1 | -1 | 'first' | 'last'): void => {
    const enabled = visibleItems().filter((i) => !i.disabled());
    if (!enabled.length) {
      activeId.set(null);
      activeValue.set(null);
      return;
    }
    let nextIdx = 0;
    if (delta === 'first') {
      nextIdx = 0;
    } else if (delta === 'last') {
      nextIdx = enabled.length - 1;
    } else {
      const idx = enabled.findIndex((i) => i.itemId === activeId());
      nextIdx =
        idx === -1
          ? delta === 1
            ? 0
            : enabled.length - 1
          : (idx + delta + enabled.length) % enabled.length;
    }
    activeId.set(enabled[nextIdx].itemId);
    activeValue.set(enabled[nextIdx].resolvedValue());
  };

  const context: LkCommandContext = {
    listboxId: nextLkId(prefix),
    query,
    activeId,
    activeValue,
    visibleCount: () => visibleCount(),
    moveActive,
    selectActive: () => {
      const id = activeId();
      const item =
        visibleItems().find((i) => i.itemId === id && !i.disabled()) ??
        visibleItems().find((i) => !i.disabled());
      if (item) {
        context.notifyItemSelect(item);
      }
    },
    notifyItemSelect: (item) => {
      const val = item.resolvedValue();
      item.select.emit(val);
      onSelect?.(val);
    },
    registerItem: (item) => {
      registeredItems.update((list) => (list.includes(item) ? list : [...list, item]));
    },
    unregisterItem: (item) => {
      registeredItems.update((list) => list.filter((x) => x !== item));
    },
  };

  return context;
}

@Component({
  selector: 'lk-command-item',
  host: {
    'data-slot': 'command-item',
    '[id]': 'itemId',
    role: 'option',
    '[attr.aria-selected]': 'isActive()',
    '[attr.aria-disabled]': "disabled() ? 'true' : null",
    '[attr.data-selected]': "isActive() ? 'true' : null",
    '[attr.data-disabled]': "disabled() ? 'true' : null",
    '[hidden]': '!matchesQuery()',
    '[class]': 'hostClass()',
    '(click)': 'onClick()',
    '(mouseenter)': 'onHover()',
  },
  template: `<ng-content />`,
})
export class LkCommandItem implements OnDestroy {
  protected readonly ctx = inject(LK_COMMAND_CONTEXT);
  private readonly groupCtx = inject(LK_COMMAND_GROUP_CONTEXT, { optional: true });
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);

  readonly value = input<string | undefined>(undefined);
  readonly keywords = input<string[]>([]);
  readonly disabled = input<boolean>(false);
  readonly class = input<string>('');
  readonly select = output<string>();

  readonly itemId = nextLkId('lk-cmd-item');

  constructor() {
    this.ctx.registerItem?.(this);
    this.groupCtx?.registerItem(this);
  }

  ngOnDestroy(): void {
    this.ctx.unregisterItem?.(this);
    this.groupCtx?.unregisterItem(this);
  }

  readonly resolvedValue = computed(
    () => this.value() ?? this.el.nativeElement.textContent?.trim() ?? '',
  );

  readonly matchesQuery = computed(() => {
    const q = this.ctx.query().trim().toLowerCase();
    if (!q) return true;
    const text = (this.el.nativeElement.textContent ?? '').toLowerCase();
    const val = (this.value() ?? '').toLowerCase();
    const kws = this.keywords().join(' ').toLowerCase();
    return text.includes(q) || val.includes(q) || kws.includes(q);
  });

  protected readonly isActive = computed(() => this.ctx.activeId() === this.itemId);

  protected readonly hostClass = computed(() =>
    cn(
      "relative flex cursor-default items-center gap-2 rounded-sm px-2 py-1.5 text-sm outline-hidden select-none data-[disabled=true]:pointer-events-none data-[disabled=true]:opacity-50 data-[selected=true]:bg-accent data-[selected=true]:text-accent-foreground [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
      !this.matchesQuery() && 'hidden',
      this.class(),
    ),
  );

  protected onClick(): void {
    if (this.disabled()) return;
    this.ctx.notifyItemSelect(this);
  }

  protected onHover(): void {
    if (this.disabled()) return;
    this.ctx.activeId.set(this.itemId);
    this.ctx.activeValue.set(this.resolvedValue());
  }
}

@Component({
  selector: 'lk-command-group',
  providers: [
    {
      provide: LK_COMMAND_GROUP_CONTEXT,
      useFactory: () => inject(LkCommandGroup).groupContext,
    },
  ],
  host: {
    'data-slot': 'command-group',
    role: 'group',
    '[hidden]': '!hasVisibleItems()',
    '[class]': 'hostClass()',
  },
  template: `
    @if (heading()) {
      <div class="px-2 py-1.5 text-xs font-medium text-muted-foreground">{{ heading() }}</div>
    }
    <ng-content />
  `,
})
export class LkCommandGroup {
  readonly heading = input<string>('');
  readonly class = input<string>('');
  private readonly registeredItems = signal<readonly LkCommandItem[]>([]);

  readonly groupContext: LkCommandGroupContext = {
    registerItem: (item) => {
      this.registeredItems.update((list) => (list.includes(item) ? list : [...list, item]));
    },
    unregisterItem: (item) => {
      this.registeredItems.update((list) => list.filter((x) => x !== item));
    },
  };

  protected readonly hasVisibleItems = computed(() =>
    this.registeredItems().some((item) => item.matchesQuery()),
  );

  protected readonly hostClass = computed(() =>
    cn('block overflow-hidden p-1 text-foreground', !this.hasVisibleItems() && 'hidden', this.class()),
  );
}

@Component({
  selector: 'lk-command-empty',
  host: {
    'data-slot': 'command-empty',
    '[hidden]': 'ctx.visibleCount() > 0',
    '[class]': 'hostClass()',
  },
  template: `<ng-content>No results found.</ng-content>`,
})
export class LkCommandEmpty {
  protected readonly ctx = inject(LK_COMMAND_CONTEXT);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('block py-6 text-center text-sm', this.ctx.visibleCount() > 0 && 'hidden', this.class()),
  );
}

@Directive({
  selector: 'lk-command-list',
  host: {
    'data-slot': 'command-list',
    role: 'listbox',
    '[id]': 'ctx.listboxId',
    '[class]': 'hostClass()',
  },
})
export class LkCommandList {
  protected readonly ctx = inject(LK_COMMAND_CONTEXT);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('block max-h-[300px] scroll-py-1 overflow-x-hidden overflow-y-auto', this.class()),
  );
}

@Directive({
  selector: 'lk-command-separator',
  host: {
    'data-slot': 'command-separator',
    role: 'separator',
    '[class]': 'hostClass()',
  },
})
export class LkCommandSeparator {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() => cn('-mx-1 block h-px bg-border', this.class()));
}

@Directive({
  selector: 'lk-command-shortcut, [lkCommandShortcut]',
  host: {
    'data-slot': 'command-shortcut',
    '[class]': 'hostClass()',
  },
})
export class LkCommandShortcut {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('ml-auto text-xs tracking-widest text-muted-foreground', this.class()),
  );
}

@Component({
  selector: 'lk-command-input',
  imports: [LucideSearch],
  host: {
    'data-slot': 'command-input-wrapper',
    '[class]': 'wrapperClass()',
  },
  template: `
    <svg lucideSearch class="size-4 shrink-0 opacity-50" aria-hidden="true" />
    <input
      type="text"
      data-slot="command-input"
      role="combobox"
      autocomplete="off"
      aria-expanded="true"
      [attr.aria-controls]="ctx.listboxId"
      [attr.aria-activedescendant]="ctx.activeId()"
      [placeholder]="placeholder()"
      [attr.aria-label]="ariaLabel()"
      [value]="ctx.query()"
      [disabled]="disabled()"
      class="flex h-9 w-full rounded-md bg-transparent py-2 text-sm outline-hidden placeholder:text-muted-foreground disabled:cursor-not-allowed disabled:opacity-50"
      (input)="onInput($event)"
      (keydown)="onKeydown($event)"
    />
  `,
})
export class LkCommandInput {
  protected readonly ctx = inject(LK_COMMAND_CONTEXT);
  readonly placeholder = input<string>('Type a command or search...');
  readonly ariaLabel = input<string>('Command search');
  readonly disabled = input<boolean>(false);
  readonly class = input<string>('');


  protected readonly wrapperClass = computed(() =>
    cn('flex h-11 items-center gap-2 border-b px-3', this.class()),
  );

  protected onInput(event: Event): void {
    this.ctx.query.set((event.target as HTMLInputElement).value);
    this.ctx.moveActive('first');
  }

  protected onKeydown(event: KeyboardEvent): void {
    switch (event.key) {
      case 'ArrowDown':
        event.preventDefault();
        this.ctx.moveActive(1);
        break;
      case 'ArrowUp':
        event.preventDefault();
        this.ctx.moveActive(-1);
        break;
      case 'Home':
        event.preventDefault();
        this.ctx.moveActive('first');
        break;
      case 'End':
        event.preventDefault();
        this.ctx.moveActive('last');
        break;
      case 'Enter':
        event.preventDefault();
        this.ctx.selectActive();
        break;
    }
  }
}

@Component({
  selector: 'lk-command',
  providers: [
    {
      provide: LK_COMMAND_CONTEXT,
      useFactory: () => inject(LkCommand).context,
    },
  ],
  host: {
    'data-slot': 'command',
    '[class]': 'hostClass()',
  },
  template: `<ng-content />`,
})
export class LkCommand {
  readonly class = input<string>('');
  readonly valueChange = output<string>();

  readonly query = signal<string>('');
  readonly activeId = signal<string | null>(null);
  readonly activeValue = signal<string | null>(null);

  private readonly registeredItems = signal<readonly LkCommandItem[]>([]);
  readonly visibleItems = computed(() => this.registeredItems().filter((i) => i.matchesQuery()));
  readonly visibleCount = computed(() => this.visibleItems().length);

  protected readonly hostClass = computed(() =>
    cn(
      'flex h-full w-full flex-col overflow-hidden rounded-md bg-popover text-popover-foreground',
      this.class(),
    ),
  );

  readonly context: LkCommandContext = {
    listboxId: nextLkId('lk-cmd-list'),
    query: this.query,
    activeId: this.activeId,
    activeValue: this.activeValue,
    visibleCount: () => this.visibleCount(),
    moveActive: (delta) => this.moveActive(delta),
    selectActive: () => this.selectActive(),
    notifyItemSelect: (item) => {
      const val = item.resolvedValue();
      item.select.emit(val);
      this.valueChange.emit(val);
    },
    registerItem: (item) => {
      this.registeredItems.update((list) => (list.includes(item) ? list : [...list, item]));
    },
    unregisterItem: (item) => {
      this.registeredItems.update((list) => list.filter((x) => x !== item));
    },
  };

  moveActive(delta: 1 | -1 | 'first' | 'last'): void {
    const enabled = this.visibleItems().filter((i) => !i.disabled());
    if (!enabled.length) {
      this.activeId.set(null);
      this.activeValue.set(null);
      return;
    }
    let nextIdx = 0;
    if (delta === 'first') {
      nextIdx = 0;
    } else if (delta === 'last') {
      nextIdx = enabled.length - 1;
    } else {
      const idx = enabled.findIndex((i) => i.itemId === this.activeId());
      nextIdx =
        idx === -1
          ? delta === 1
            ? 0
            : enabled.length - 1
          : (idx + delta + enabled.length) % enabled.length;
    }
    this.activeId.set(enabled[nextIdx].itemId);
    this.activeValue.set(enabled[nextIdx].resolvedValue());
  }

  selectActive(): void {
    const id = this.activeId();
    const item =
      this.visibleItems().find((i) => i.itemId === id && !i.disabled()) ??
      this.visibleItems().find((i) => !i.disabled());
    if (item) {
      this.context.notifyItemSelect(item);
    }
  }
}

@Component({
  selector: 'lk-command-dialog',
  imports: [
    LkDialog,
    LkDialogHeader,
    LkDialogTitle,
    LkDialogDescription,
    LkDialogContent,
  ],
  providers: [
    {
      provide: LK_COMMAND_CONTEXT,
      useFactory: () => inject(LkCommandDialog).context,
    },
  ],
  template: `
    <lk-dialog [(open)]="open">
      <lk-dialog-content [class]="dialogContentClass()" [showCloseButton]="showCloseButton()">
        <lk-dialog-header class="sr-only">
          <lk-dialog-title>{{ title() }}</lk-dialog-title>
          <lk-dialog-description>{{ description() }}</lk-dialog-description>
        </lk-dialog-header>
        <div
          data-slot="command"
          class="flex h-full w-full flex-col overflow-hidden rounded-md bg-popover text-popover-foreground"
        >
          <ng-content />
        </div>
      </lk-dialog-content>
    </lk-dialog>
  `,
})
export class LkCommandDialog {
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly doc = inject(DOCUMENT);
  private readonly destroyRef = inject(DestroyRef);

  readonly open = model<boolean>(false);
  readonly title = input<string>('Command Palette');
  readonly description = input<string>('Search for a command to run...');
  readonly showCloseButton = input<boolean>(true);
  readonly shortcut = input<boolean>(true);
  readonly class = input<string>('');
  readonly valueChange = output<string>();

  readonly query = signal<string>('');
  readonly activeId = signal<string | null>(null);
  readonly activeValue = signal<string | null>(null);

  private readonly registeredItems = signal<readonly LkCommandItem[]>([]);
  readonly visibleItems = computed(() => this.registeredItems().filter((i) => i.matchesQuery()));
  readonly visibleCount = computed(() => this.visibleItems().length);

  private lastFocused: HTMLElement | null = null;

  protected readonly dialogContentClass = computed(() =>
    cn('overflow-hidden p-0', this.class()),
  );

  readonly context: LkCommandContext = {
    listboxId: nextLkId('lk-cmd-dlg-list'),
    query: this.query,
    activeId: this.activeId,
    activeValue: this.activeValue,
    visibleCount: () => this.visibleCount(),
    moveActive: (delta) => this.moveActive(delta),
    selectActive: () => this.selectActive(),
    notifyItemSelect: (item) => {
      const val = item.resolvedValue();
      item.select.emit(val);
      this.valueChange.emit(val);
    },
    registerItem: (item) => {
      this.registeredItems.update((list) => (list.includes(item) ? list : [...list, item]));
    },
    unregisterItem: (item) => {
      this.registeredItems.update((list) => list.filter((x) => x !== item));
    },
  };

  constructor() {
    effect(() => {
      if (this.open()) {
        queueMicrotask(() => {
          const input = this.el.nativeElement.querySelector<HTMLInputElement>(
            'input[data-slot="command-input"]',
          );
          input?.focus();
        });
      }
    });

    const onKeydown = (event: KeyboardEvent) => {
      if (!this.shortcut()) return;
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        if (!this.open()) {
          this.lastFocused = this.doc.activeElement as HTMLElement | null;
          this.open.set(true);
        } else {
          this.open.set(false);
          this.lastFocused?.focus();
        }
      }
    };

    this.doc.addEventListener('keydown', onKeydown);
    this.destroyRef.onDestroy(() => {
      this.doc.removeEventListener('keydown', onKeydown);
    });
  }

  private moveActive(delta: 1 | -1 | 'first' | 'last'): void {
    const enabled = this.visibleItems().filter((i) => !i.disabled());
    if (!enabled.length) {
      this.activeId.set(null);
      this.activeValue.set(null);
      return;
    }
    let nextIdx = 0;
    if (delta === 'first') {
      nextIdx = 0;
    } else if (delta === 'last') {
      nextIdx = enabled.length - 1;
    } else {
      const idx = enabled.findIndex((i) => i.itemId === this.activeId());
      nextIdx =
        idx === -1
          ? delta === 1
            ? 0
            : enabled.length - 1
          : (idx + delta + enabled.length) % enabled.length;
    }
    this.activeId.set(enabled[nextIdx].itemId);
    this.activeValue.set(enabled[nextIdx].resolvedValue());
  }

  private selectActive(): void {
    const id = this.activeId();
    const item =
      this.visibleItems().find((i) => i.itemId === id && !i.disabled()) ??
      this.visibleItems().find((i) => !i.disabled());
    if (item) {
      this.context.notifyItemSelect(item);
    }
  }
}
