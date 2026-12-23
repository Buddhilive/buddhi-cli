import { InjectionToken, type Signal } from '@angular/core';

export interface LkFieldContext {
  readonly controlId: Signal<string>;
  readonly describedBy: Signal<string | null>;
  readonly invalid: Signal<boolean>;
  readonly registerDescription: (id: string) => () => void;
  readonly registerError: (id: string) => () => void;
}

export const LK_FIELD_CONTEXT = new InjectionToken<LkFieldContext>('LK_FIELD_CONTEXT');
