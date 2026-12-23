import { forwardRef, type Provider, signal, type Signal, type Type } from '@angular/core';
import { type ControlValueAccessor, NG_VALUE_ACCESSOR } from '@angular/forms';

let nextUniqueId = 0;

/**
 * Generates a deterministic unique DOM id with the given prefix.
 */
export function nextLkId(prefix = 'lk'): string {
  nextUniqueId += 1;
  return `${prefix}-${nextUniqueId}`;
}

/**
 * Registers `NG_VALUE_ACCESSOR` for a custom form control component.
 */
export function provideValueAccessor<T extends ControlValueAccessor>(component: Type<T>): Provider {
  return {
    provide: NG_VALUE_ACCESSOR,
    useExisting: forwardRef(() => component),
    multi: true,
  };
}

export interface LkCvaAdapter<T> {
  readonly cvaDisabled: Signal<boolean>;
  readonly onChange: (value: T) => void;
  readonly onTouched: () => void;
  readonly registerOnChange: (fn: (value: T) => void) => void;
  readonly registerOnTouched: (fn: () => void) => void;
  readonly setDisabledState: (isDisabled: boolean) => void;
}

/**
 * Shared ControlValueAccessor state adapter for custom `lk` form controls.
 */
export function createCvaAdapter<T>(): LkCvaAdapter<T> {
  const disabledSignal = signal(false);
  let onChangeFn: (value: T) => void = () => {};
  let onTouchedFn: () => void = () => {};

  return {
    cvaDisabled: disabledSignal.asReadonly(),
    onChange: (value: T) => onChangeFn(value),
    onTouched: () => onTouchedFn(),
    registerOnChange: (fn: (value: T) => void) => {
      onChangeFn = fn;
    },
    registerOnTouched: (fn: () => void) => {
      onTouchedFn = fn;
    },
    setDisabledState: (isDisabled: boolean) => {
      disabledSignal.set(isDisabled);
    },
  };
}
