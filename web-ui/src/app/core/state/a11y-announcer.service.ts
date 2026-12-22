import { Injectable, signal } from '@angular/core';

/**
 * Standing polite live-region announcer for discrete status updates.
 * Streaming tokens MUST NOT be routed here.
 */
@Injectable({ providedIn: 'root' })
export class A11yAnnouncerService {
  readonly message = signal('');

  announce(text: string): void {
    this.message.set('');
    queueMicrotask(() => this.message.set(text));
  }

  clear(): void {
    this.message.set('');
  }
}
