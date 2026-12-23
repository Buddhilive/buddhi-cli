import {
  booleanAttribute,
  Component,
  computed,
  Directive,
  effect,
  ElementRef,
  inject,
  input,
  model,
  output,
  signal,
} from '@angular/core';
import { cn } from '../../../lib/utils/cn';
import { type LkModalContext } from '../../../lib/utils/dialog-controller';
import { buttonVariants, type ButtonSize, type ButtonVariant } from '../button';
import {
  createCommandState,
  LK_COMMAND_CONTEXT,
  LK_COMMAND_GROUP_CONTEXT,
  type LkCommandGroupContext,
  LkCommandEmpty,
  LkCommandInput,
  LkCommandItem,
  LkCommandList,
  LkCommandSeparator,
  LkCommandShortcut,
} from '../command';
import {
  LK_DIALOG_CONTEXT,
  LkDialogContent,
  LkDialogDescription,
  LkDialogHeader,
  LkDialogTitle,
  LkDialogTrigger,
} from '../dialog';

let nextModelDialogId = 0;

/**
 * Root modal dialog for searching and selecting AI models and providers.
 */
@Component({
  selector: 'lk-model-selector',
  providers: [
    {
      provide: LK_DIALOG_CONTEXT,
      useFactory: () => inject(LkModelSelector).dialogContext,
    },
  ],
  host: {
    'data-slot': 'model-selector',
  },
  template: `<ng-content />`,
})
export class LkModelSelector {
  readonly open = model<boolean>(false);

  private readonly uid = ++nextModelDialogId;
  private readonly triggerEl = signal<HTMLElement | null>(null);
  private readonly _hasTitle = signal(false);
  private readonly _hasDescription = signal(false);

  readonly dialogContext: LkModalContext = {
    open: this.open.asReadonly(),
    titleId: computed(() => `lk-model-selector-title-${this.uid}`),
    descriptionId: computed(() => `lk-model-selector-desc-${this.uid}`),
    hasTitle: this._hasTitle.asReadonly(),
    hasDescription: this._hasDescription.asReadonly(),
    setOpen: (value: boolean) => this.open.set(value),
    registerTrigger: (el: HTMLElement | null) => this.triggerEl.set(el),
    registerTitle: (present: boolean) => this._hasTitle.set(present),
    registerDescription: (present: boolean) => this._hasDescription.set(present),
    restoreFocus: () => {
      const el = this.triggerEl();
      if (el && typeof el.focus === 'function' && el.isConnected) {
        el.focus();
      }
    },
  };
}

/**
 * Trigger directive opening `LkModelSelectorContent`.
 */
@Directive({
  selector: '[lkModelSelectorTrigger], button[lkModelSelectorTrigger]',
  hostDirectives: [
    {
      directive: LkDialogTrigger,
      inputs: ['type'],
    },
  ],
  host: {
    'data-slot': 'model-selector-trigger',
    '[class]': 'hostClass()',
  },
})
export class LkModelSelectorTrigger {
  readonly variant = input<ButtonVariant>('outline');
  readonly size = input<ButtonSize>('sm');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(buttonVariants({ variant: this.variant(), size: this.size() }), this.class()),
  );
}

/**
 * Searchable dialog overlay housing the model command list.
 */
@Component({
  selector: 'lk-model-selector-content',
  imports: [
    LkDialogContent,
    LkDialogHeader,
    LkDialogTitle,
    LkDialogDescription,
  ],
  providers: [
    {
      provide: LK_COMMAND_CONTEXT,
      useFactory: () => inject(LkModelSelectorContent).commandContext,
    },
  ],
  template: `
    <lk-dialog-content [class]="dialogClass()" [showCloseButton]="showCloseButton()">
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
  `,
})
export class LkModelSelectorContent {
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly dialogCtx = inject(LK_DIALOG_CONTEXT, { optional: true });
  readonly title = input<string>('Select model');
  readonly description = input<string>('Search and choose an AI model');
  readonly showCloseButton = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');

  readonly commandContext = createCommandState('lk-model-cmd');

  protected readonly dialogClass = computed(() =>
    cn('gap-0 overflow-hidden p-0 sm:max-w-md', this.class()),
  );

  constructor() {
    effect(() => {
      if (this.dialogCtx?.open()) {
        this.commandContext.query.set('');
        setTimeout(() => {
          this.commandContext.moveActive('first');
          const input = this.el.nativeElement.querySelector<HTMLInputElement>(
            'input[data-slot="command-input"]',
          );
          input?.focus();
        }, 0);
      }
    });
  }
}

/**
 * Search input inside `LkModelSelectorContent`.
 */
@Component({
  selector: 'lk-model-selector-input',
  imports: [LkCommandInput],
  template: `<lk-command-input [placeholder]="placeholder()" [ariaLabel]="ariaLabel()" />`,
})
export class LkModelSelectorInput {
  readonly placeholder = input<string>('Search models...');
  readonly ariaLabel = input<string>('Search models');
}

@Directive({
  selector: 'lk-model-selector-list, [lkModelSelectorList]',
  hostDirectives: [LkCommandList],
  host: {
    'data-slot': 'model-selector-list',
  },
})
export class LkModelSelectorList {}

@Component({
  selector: 'lk-model-selector-empty',
  imports: [LkCommandEmpty],
  template: `<lk-command-empty><ng-content>No models found.</ng-content></lk-command-empty>`,
})
export class LkModelSelectorEmpty {}

@Component({
  selector: 'lk-model-selector-group',
  providers: [
    {
      provide: LK_COMMAND_GROUP_CONTEXT,
      useFactory: () => inject(LkModelSelectorGroup).groupContext,
    },
  ],
  host: {
    'data-slot': 'model-selector-group',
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
export class LkModelSelectorGroup {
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
  selector: 'lk-model-selector-item',
  imports: [LkCommandItem],
  host: {
    'data-slot': 'model-selector-item',
    class: 'block',
  },
  template: `
    <lk-command-item
      [value]="value()"
      [keywords]="keywords()"
      [disabled]="disabled()"
      [class]="itemClass()"
      (select)="onSelect($event)"
    >
      <ng-content />
    </lk-command-item>
  `,
})
export class LkModelSelectorItem {
  private readonly dialogCtx = inject(LK_DIALOG_CONTEXT, { optional: true });
  readonly value = input<string | undefined>(undefined);
  readonly keywords = input<string[]>([]);
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly class = input<string>('');
  readonly select = output<string>();

  protected readonly itemClass = computed(() => cn('cursor-pointer', this.class()));

  protected onSelect(val: string): void {
    this.select.emit(val);
    this.dialogCtx?.setOpen(false);
  }
}

@Directive({
  selector: 'lk-model-selector-shortcut, [lkModelSelectorShortcut]',
  hostDirectives: [LkCommandShortcut],
  host: {
    'data-slot': 'model-selector-shortcut',
  },
})
export class LkModelSelectorShortcut {}

@Directive({
  selector: 'lk-model-selector-separator, [lkModelSelectorSeparator]',
  hostDirectives: [LkCommandSeparator],
  host: {
    'data-slot': 'model-selector-separator',
  },
})
export class LkModelSelectorSeparator {}

const PROVIDER_LABELS: Record<string, string> = {
  openai: 'OA',
  anthropic: 'AN',
  google: 'GG',
  gemini: 'GM',
  meta: 'MT',
  mistral: 'MS',
  xai: 'xA',
  deepseek: 'DS',
  cohere: 'CH',
  groq: 'GQ',
};

/**
 * Crisp typographic provider monogram badge inside `LkModelSelectorItem` or trigger.
 */
@Component({
  selector: 'lk-model-selector-logo',
  host: {
    'data-slot': 'model-selector-logo',
    'aria-hidden': 'true',
    '[class]': 'hostClass()',
  },
  template: `{{ monogram() }}`,
})
export class LkModelSelectorLogo {
  readonly provider = input.required<string>();
  readonly class = input<string>('');

  protected readonly monogram = computed(() => {
    const key = this.provider().trim().toLowerCase();
    return PROVIDER_LABELS[key] ?? key.slice(0, 2).toUpperCase();
  });

  protected readonly hostClass = computed(() =>
    cn(
      'inline-flex size-5 shrink-0 items-center justify-center rounded-sm border border-border bg-muted font-mono text-[10px] font-semibold text-foreground uppercase select-none',
      this.class(),
    ),
  );
}

/**
 * Truncated model display name label.
 */
@Directive({
  selector: 'lk-model-selector-name, [lkModelSelectorName]',
  host: {
    'data-slot': 'model-selector-name',
    '[class]': 'hostClass()',
  },
})
export class LkModelSelectorName {
  readonly class = input<string>('');
  protected readonly hostClass = computed(() => cn('flex-1 truncate text-left font-medium', this.class()));
}
