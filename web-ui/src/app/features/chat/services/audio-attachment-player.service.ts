import { DestroyRef, inject, Injectable, signal } from '@angular/core';
import { isSafeAttachmentUrl } from '../../../services/ai-engines/multimodal.utils';

/**
 * Coordinates single-active audio attachment playback across the chat input and message thread.
 */
@Injectable({ providedIn: 'root' })
export class AudioAttachmentPlayerService {
  private readonly destroyRef = inject(DestroyRef);
  private audioEl: HTMLAudioElement | null = null;

  readonly playingId = signal<string | null>(null);

  constructor() {
    this.destroyRef.onDestroy(() => {
      this.stop();
    });
  }

  isPlaying(id: string): boolean {
    return this.playingId() === id;
  }

  toggle(id: string, url: string | undefined): void {
    if (!url || !isSafeAttachmentUrl(url)) {
      return;
    }

    if (this.playingId() === id) {
      this.stop();
      return;
    }

    this.stop();

    if (typeof Audio === 'undefined') {
      return;
    }

    const audio = new Audio(url);
    this.audioEl = audio;
    this.playingId.set(id);

    const handleFinish = () => {
      if (this.audioEl === audio) {
        this.playingId.set(null);
        this.audioEl = null;
      }
    };

    audio.addEventListener('ended', handleFinish, { once: true });
    audio.addEventListener('error', handleFinish, { once: true });

    try {
      const playPromise = audio.play();
      if (playPromise && typeof playPromise.catch === 'function') {
        void playPromise.catch(() => {
          handleFinish();
        });
      }
    } catch {
      handleFinish();
    }
  }

  stop(): void {
    if (this.audioEl) {
      try {
        this.audioEl.pause();
        this.audioEl.src = '';
      } catch {
        // Ignore teardown errors on mocked/detached audio elements
      }
      this.audioEl = null;
    }
    this.playingId.set(null);
  }
}
