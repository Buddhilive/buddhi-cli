import {
  afterNextRender,
  Component,
  Directive,
  effect,
  ElementRef,
  inject,
  InjectionToken,
  input,
  signal,
  WritableSignal,
  Signal,
} from '@angular/core';
import { cn } from '../../../lib/utils/cn';

export type AvatarSize = 'default' | 'sm' | 'lg';
export type AvatarStatus = 'loading' | 'loaded' | 'error';

export interface LkAvatarContext {
  size: Signal<AvatarSize>;
  status: WritableSignal<AvatarStatus>;
}

export const LK_AVATAR_CONTEXT = new InjectionToken<LkAvatarContext>('LK_AVATAR_CONTEXT');

@Component({
  selector: 'lk-avatar, [lkAvatar]',
  providers: [
    {
      provide: LK_AVATAR_CONTEXT,
      useFactory: () => {
        const host = inject(LkAvatar);
        return {
          size: host.size,
          status: host.status,
        } satisfies LkAvatarContext;
      },
    },
  ],
  host: {
    'data-slot': 'avatar',
    '[attr.data-size]': 'size()',
    '[class]': 'hostClass()',
  },
  template: `<ng-content />`,
})
export class LkAvatar {
  readonly size = input<AvatarSize>('default');
  readonly class = input<string>('');
  readonly status = signal<AvatarStatus>('loading');

  protected readonly hostClass = () =>
    cn(
      'group/avatar relative flex size-8 shrink-0 overflow-hidden rounded-full select-none data-[size=lg]:size-10 data-[size=sm]:size-6',
      this.class(),
    );
}

@Directive({
  selector: 'img[lkAvatarImage]',
  host: {
    'data-slot': 'avatar-image',
    '[attr.src]': 'src() ?? null',
    '[attr.alt]': 'alt()',
    '[hidden]': "ctx.status() !== 'loaded'",
    '[class]': 'hostClass()',
    '(load)': 'onLoad()',
    '(error)': 'onError()',
  },
})
export class LkAvatarImage {
  protected readonly ctx = inject(LK_AVATAR_CONTEXT);
  private readonly el = inject<ElementRef<HTMLImageElement>>(ElementRef);

  readonly src = input<string | null | undefined>(undefined);
  readonly alt = input.required<string>();
  readonly class = input<string>('');

  protected readonly hostClass = () => cn('aspect-square size-full object-cover', this.class());

  constructor() {
    effect(() => {
      const currentSrc = this.src();
      if (!currentSrc) {
        this.ctx.status.set('error');
      } else {
        this.ctx.status.set('loading');
      }
    });

    afterNextRender(() => {
      const img = this.el.nativeElement;
      if (this.src() && img.complete) {
        this.ctx.status.set(img.naturalWidth > 0 ? 'loaded' : 'error');
      }
    });
  }

  protected onLoad(): void {
    this.ctx.status.set('loaded');
  }

  protected onError(): void {
    this.ctx.status.set('error');
  }
}

@Component({
  selector: 'lk-avatar-fallback, [lkAvatarFallback]',
  host: {
    'data-slot': 'avatar-fallback',
    '[hidden]': "ctx.status() === 'loaded'",
    '[class]': 'hostClass()',
  },
  template: `<ng-content />`,
})
export class LkAvatarFallback {
  protected readonly ctx = inject(LK_AVATAR_CONTEXT);
  readonly class = input<string>('');

  protected readonly hostClass = () =>
    cn(
      'flex size-full items-center justify-center rounded-full bg-muted text-sm text-muted-foreground group-data-[size=sm]/avatar:text-xs',
      this.class(),
    );
}

@Directive({
  selector: 'lk-avatar-badge, [lkAvatarBadge]',
  host: {
    'data-slot': 'avatar-badge',
    '[class]': 'hostClass()',
  },
})
export class LkAvatarBadge {
  readonly class = input<string>('');

  protected readonly hostClass = () =>
    cn(
      'absolute right-0 bottom-0 z-10 inline-flex items-center justify-center rounded-full bg-primary text-primary-foreground ring-2 ring-background select-none',
      'group-data-[size=sm]/avatar:size-2 group-data-[size=sm]/avatar:[&>svg]:hidden',
      'group-data-[size=default]/avatar:size-2.5 group-data-[size=default]/avatar:[&>svg]:size-2',
      'group-data-[size=lg]/avatar:size-3 group-data-[size=lg]/avatar:[&>svg]:size-2',
      this.class(),
    );
}

@Directive({
  selector: 'lk-avatar-group, [lkAvatarGroup]',
  host: {
    'data-slot': 'avatar-group',
    '[class]': 'hostClass()',
  },
})
export class LkAvatarGroup {
  readonly class = input<string>('');

  protected readonly hostClass = () =>
    cn(
      'group/avatar-group flex -space-x-2 *:data-[slot=avatar]:ring-2 *:data-[slot=avatar]:ring-background',
      this.class(),
    );
}

@Directive({
  selector: 'lk-avatar-group-count, [lkAvatarGroupCount]',
  host: {
    'data-slot': 'avatar-group-count',
    '[class]': 'hostClass()',
  },
})
export class LkAvatarGroupCount {
  readonly class = input<string>('');

  protected readonly hostClass = () =>
    cn(
      'relative flex size-8 shrink-0 items-center justify-center rounded-full bg-muted text-sm text-muted-foreground ring-2 ring-background group-has-data-[size=lg]/avatar-group:size-10 group-has-data-[size=sm]/avatar-group:size-6 [&>svg]:size-4 group-has-data-[size=lg]/avatar-group:[&>svg]:size-5 group-has-data-[size=sm]/avatar-group:[&>svg]:size-3',
      this.class(),
    );
}
