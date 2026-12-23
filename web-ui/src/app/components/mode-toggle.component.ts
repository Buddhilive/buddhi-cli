import { Component, inject } from '@angular/core';
import { LucideMoon, LucideSun } from '@lucide/angular';
import { type ColorMode, ThemeService } from '../core/state/theme.service';
import { LkButton } from './ui/button';
import {
  LkDropdownMenuContent,
  LkDropdownMenuRadioGroup,
  LkDropdownMenuRadioItem,
  LkDropdownMenuTrigger,
} from './ui/dropdown-menu';

@Component({
  selector: 'app-mode-toggle',
  imports: [
    LucideMoon,
    LucideSun,
    LkButton,
    LkDropdownMenuTrigger,
    LkDropdownMenuContent,
    LkDropdownMenuRadioGroup,
    LkDropdownMenuRadioItem,
  ],
  template: `
    <button
      lkButton
      variant="outline"
      size="icon-sm"
      type="button"
      class="relative"
      [lkDropdownMenuTrigger]="modeMenu"
      aria-label="Toggle theme"
    >
      <svg
        lucideSun
        class="size-4 scale-100 rotate-0 transition-all dark:scale-0 dark:-rotate-90"
        aria-hidden="true"
      />
      <svg
        lucideMoon
        class="absolute size-4 scale-0 rotate-90 transition-all dark:scale-100 dark:rotate-0"
        aria-hidden="true"
      />
      <span class="sr-only">Toggle theme</span>
    </button>

    <ng-template #modeMenu>
      <lk-dropdown-menu-content class="min-w-32">
        <lk-dropdown-menu-radio-group
          [value]="theme.mode()"
          (valueChange)="onModeChange($event)"
        >
          <button lkDropdownMenuRadioItem value="light" type="button" [class]="itemClasses">
            Light
          </button>
          <button lkDropdownMenuRadioItem value="dark" type="button" [class]="itemClasses">
            Dark
          </button>
          <button lkDropdownMenuRadioItem value="system" type="button" [class]="itemClasses">
            System
          </button>
        </lk-dropdown-menu-radio-group>
      </lk-dropdown-menu-content>
    </ng-template>
  `,
})
export class ModeToggleComponent {
  protected readonly theme = inject(ThemeService);
  protected readonly itemClasses =
    'focus:bg-transparent focus:text-foreground hover:bg-accent/50 hover:text-accent-foreground focus-visible:ring-2 focus-visible:ring-ring data-[state=checked]:bg-accent data-[state=checked]:text-accent-foreground data-[state=checked]:font-medium';

  protected onModeChange(mode: string | undefined): void {
    if (mode === 'light' || mode === 'dark' || mode === 'system') {
      this.theme.setMode(mode satisfies ColorMode);
    }
  }
}
