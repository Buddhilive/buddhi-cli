import { cva, type VariantProps } from '../../../lib/utils/cn';

/**
 * Shared overlay panel classes for CDK-backed menus (DropdownMenu, ContextMenu, Menubar).
 */
export const menuContentVariants = cva(
  'bg-popover text-popover-foreground z-50 min-w-[8rem] overflow-x-hidden overflow-y-auto rounded-md border p-1 shadow-md outline-none animate-in fade-in-0 zoom-in-95',
);

/**
 * Shared menu item classes supporting `default` and `destructive` variants plus `inset` padding.
 */
export const menuItemVariants = cva(
  "relative flex cursor-default items-center gap-2 rounded-sm px-2 py-1.5 text-sm outline-hidden select-none hover:bg-accent hover:text-accent-foreground focus-visible:bg-accent focus-visible:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50 aria-disabled:pointer-events-none aria-disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4 [&_svg:not([class*='text-'])]:text-muted-foreground",
  {
    variants: {
      variant: {
        default: '',
        destructive:
          'text-destructive hover:bg-destructive/10 dark:hover:bg-destructive/20 hover:text-destructive focus-visible:bg-destructive/10 dark:focus-visible:bg-destructive/20 focus-visible:text-destructive *:[svg]:!text-destructive',
      },
      inset: {
        true: 'pl-8',
        false: '',
      },
    },
    defaultVariants: {
      variant: 'default',
      inset: false,
    },
  },
);

export type MenuItemVariant = NonNullable<VariantProps<typeof menuItemVariants>['variant']>;

/**
 * Shared checkbox/radio menu item classes with left indicator slot (`pl-8`).
 */
export const MENU_INDICATOR_ITEM_CLASSES =
  "relative flex cursor-default items-center gap-2 rounded-sm py-1.5 pr-2 pl-8 text-sm outline-hidden select-none hover:bg-accent hover:text-accent-foreground focus:bg-accent focus:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50 aria-disabled:pointer-events-none aria-disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4";

/**
 * Shared submenu trigger classes supporting `inset` alignment.
 */
export const menuSubTriggerVariants = cva(
  "flex cursor-default items-center gap-2 rounded-sm px-2 py-1.5 text-sm outline-hidden select-none hover:bg-accent hover:text-accent-foreground focus:bg-accent focus:text-accent-foreground data-[state=open]:bg-accent data-[state=open]:text-accent-foreground [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4 [&_svg:not([class*='text-'])]:text-muted-foreground",
  {
    variants: {
      inset: {
        true: 'pl-8',
        false: '',
      },
    },
    defaultVariants: {
      inset: false,
    },
  },
);

/**
 * Shared menu section label classes supporting `inset` alignment.
 */
export const menuLabelVariants = cva('px-2 py-1.5 text-sm font-medium', {
  variants: {
    inset: {
      true: 'pl-8',
      false: '',
    },
  },
  defaultVariants: {
    inset: false,
  },
});

export const MENU_SEPARATOR_CLASSES = 'bg-border -mx-1 my-1 h-px';

export const MENU_SHORTCUT_CLASSES = 'text-muted-foreground ml-auto text-xs tracking-widest';
