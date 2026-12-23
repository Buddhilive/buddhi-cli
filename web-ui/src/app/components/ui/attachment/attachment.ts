import { computed, Directive, ElementRef, inject, input } from '@angular/core';
import { cn, cva, type VariantProps } from '../../../lib/utils/cn';
import { type ButtonSize, type ButtonVariant, buttonVariants } from '../button';

export const attachmentVariants = cva(
  'group/attachment relative flex w-fit max-w-full min-w-0 shrink-0 flex-wrap rounded-xl border bg-card text-card-foreground transition-colors focus-within:ring-1 focus-within:ring-ring/50 has-[>a,>button]:hover:bg-muted/50 data-[state=error]:border-destructive/30 data-[state=idle]:border-dashed',
  {
    variants: {
      size: {
        default:
          'gap-2 text-sm has-data-[slot=attachment-content]:px-2.5 has-data-[slot=attachment-content]:py-2 has-data-[slot=attachment-media]:p-2',
        sm: 'gap-2.5 text-xs has-data-[slot=attachment-content]:px-2 has-data-[slot=attachment-content]:py-1.5 has-data-[slot=attachment-media]:p-1.5',
        xs: 'gap-1.5 rounded-lg text-xs has-data-[slot=attachment-content]:px-1.5 has-data-[slot=attachment-content]:py-1 has-data-[slot=attachment-media]:p-1',
      },
      orientation: {
        horizontal: 'min-w-40 items-center',
        vertical: 'w-24 flex-col has-data-[slot=attachment-content]:w-30',
      },
    },
    defaultVariants: {
      size: 'default',
      orientation: 'horizontal',
    },
  },
);

export const attachmentMediaVariants = cva(
  "relative flex aspect-square w-10 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-muted text-foreground group-data-[orientation=vertical]/attachment:w-full group-data-[size=sm]/attachment:w-8 group-data-[size=xs]/attachment:w-7 group-data-[size=xs]/attachment:rounded-md group-data-[state=error]/attachment:bg-destructive/10 group-data-[state=error]/attachment:text-destructive group-data-[orientation=vertical]/attachment:*:data-[slot=spinner]:size-6! [&_svg]:pointer-events-none [&_svg:not([class*='size-'])]:size-4 group-data-[orientation=vertical]/attachment:[&_svg:not([class*='size-'])]:size-6 group-data-[size=xs]/attachment:[&_svg:not([class*='size-'])]:size-3.5",
  {
    variants: {
      variant: {
        icon: '',
        image:
          'opacity-60 group-data-[state=done]/attachment:opacity-100 group-data-[state=idle]/attachment:opacity-100 *:[img]:aspect-square *:[img]:w-full *:[img]:object-cover',
      },
    },
    defaultVariants: {
      variant: 'icon',
    },
  },
);

export type AttachmentState = 'idle' | 'uploading' | 'processing' | 'error' | 'done';
export type AttachmentSize = NonNullable<VariantProps<typeof attachmentVariants>['size']>;
export type AttachmentOrientation = NonNullable<
  VariantProps<typeof attachmentVariants>['orientation']
>;
export type AttachmentMediaVariant = NonNullable<
  VariantProps<typeof attachmentMediaVariants>['variant']
>;

/**
 * File or media attachment chip/card supporting upload states, sizes, and orientations.
 */
@Directive({
  selector: 'lk-attachment, [lkAttachment]',
  host: {
    'data-slot': 'attachment',
    '[attr.data-state]': 'state()',
    '[attr.data-size]': 'size()',
    '[attr.data-orientation]': 'orientation()',
    '[class]': 'hostClass()',
  },
})
export class LkAttachment {
  readonly state = input<AttachmentState>('done');
  readonly size = input<AttachmentSize>('default');
  readonly orientation = input<AttachmentOrientation>('horizontal');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(attachmentVariants({ size: this.size(), orientation: this.orientation() }), this.class()),
  );
}

/**
 * Icon or image thumbnail slot inside `LkAttachment`.
 */
@Directive({
  selector: 'lk-attachment-media, [lkAttachmentMedia]',
  host: {
    'data-slot': 'attachment-media',
    '[attr.data-variant]': 'variant()',
    '[class]': 'hostClass()',
  },
})
export class LkAttachmentMedia {
  readonly variant = input<AttachmentMediaVariant>('icon');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(attachmentMediaVariants({ variant: this.variant() }), this.class()),
  );
}

/**
 * Text content column inside `LkAttachment`.
 */
@Directive({
  selector: 'lk-attachment-content, [lkAttachmentContent]',
  host: {
    'data-slot': 'attachment-content',
    '[class]': 'hostClass()',
  },
})
export class LkAttachmentContent {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'max-w-full min-w-0 flex-1 leading-tight group-data-[orientation=vertical]/attachment:px-1',
      this.class(),
    ),
  );
}

/**
 * Primary filename or label inside `LkAttachmentContent` with shimmer on active upload/processing.
 */
@Directive({
  selector: 'lk-attachment-title, [lkAttachmentTitle]',
  host: {
    'data-slot': 'attachment-title',
    '[class]': 'hostClass()',
  },
})
export class LkAttachmentTitle {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'block max-w-full min-w-0 truncate font-medium group-data-[state=processing]/attachment:shimmer group-data-[state=uploading]/attachment:shimmer',
      this.class(),
    ),
  );
}

/**
 * Secondary metadata (file size, error message) inside `LkAttachmentContent`.
 */
@Directive({
  selector: 'lk-attachment-description, [lkAttachmentDescription]',
  host: {
    'data-slot': 'attachment-description',
    '[class]': 'hostClass()',
  },
})
export class LkAttachmentDescription {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'mt-0.5 block max-w-full min-w-0 truncate text-xs text-muted-foreground group-data-[state=error]/attachment:text-red-800 dark:group-data-[state=error]/attachment:text-red-200',
      this.class(),
    ),
  );
}

/**
 * Action button container positioned above `LkAttachmentTrigger`.
 */
@Directive({
  selector: 'lk-attachment-actions, [lkAttachmentActions]',
  host: {
    'data-slot': 'attachment-actions',
    '[class]': 'hostClass()',
  },
})
export class LkAttachmentActions {
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'relative z-20 flex shrink-0 items-center group-data-[orientation=vertical]/attachment:absolute group-data-[orientation=vertical]/attachment:top-3 group-data-[orientation=vertical]/attachment:right-3 group-data-[orientation=vertical]/attachment:gap-1',
      this.class(),
    ),
  );
}

/**
 * Icon action button inside `LkAttachmentActions` reusing `buttonVariants`.
 */
@Directive({
  selector: 'button[lkAttachmentAction], a[lkAttachmentAction]',
  host: {
    'data-slot': 'attachment-action',
    '[attr.type]': 'isNativeButton ? "button" : null',
    '[attr.data-variant]': 'variant()',
    '[attr.data-size]': 'size()',
    '[class]': 'hostClass()',
  },
})
export class LkAttachmentAction {
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);
  protected readonly isNativeButton = this.elementRef.nativeElement.tagName === 'BUTTON';

  readonly variant = input<ButtonVariant>('ghost');
  readonly size = input<ButtonSize>('icon-xs');
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(buttonVariants({ variant: this.variant(), size: this.size() }), this.class()),
  );
}

/**
 * Full-card interactive trigger overlay inside `LkAttachment`.
 */
@Directive({
  selector: 'button[lkAttachmentTrigger], a[lkAttachmentTrigger], [lkAttachmentTrigger]',
  host: {
    'data-slot': 'attachment-trigger',
    '[attr.type]': 'isNativeButton ? (type() ?? "button") : null',
    '[class]': 'hostClass()',
  },
})
export class LkAttachmentTrigger {
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);
  protected readonly isNativeButton = this.elementRef.nativeElement.tagName === 'BUTTON';

  readonly type = input<'button' | 'submit' | 'reset' | undefined>(undefined);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn('absolute inset-0 z-10 outline-none', this.class()),
  );
}

/**
 * Horizontally scrollable snap row of `LkAttachment` items.
 */
@Directive({
  selector: 'lk-attachment-group, [lkAttachmentGroup]',
  host: {
    'data-slot': 'attachment-group',
    '[class]': 'hostClass()',
    '(wheel)': 'onWheel($event)',
  },
})
export class LkAttachmentGroup {
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly class = input<string>('');

  protected readonly hostClass = computed(() =>
    cn(
      'flex min-w-0 scroll-fade-x snap-x snap-mandatory scroll-px-1 scrollbar-none gap-3 overflow-x-auto overscroll-x-contain py-1 *:data-[slot=attachment]:flex-none *:data-[slot=attachment]:snap-start',
      this.class(),
    ),
  );

  protected onWheel(event: WheelEvent): void {
    const node = this.el.nativeElement;
    if (node.scrollWidth <= node.clientWidth) return;
    if (Math.abs(event.deltaY) > Math.abs(event.deltaX) && event.deltaY !== 0) {
      event.preventDefault();
      node.scrollLeft += event.deltaY;
    }
  }
}
