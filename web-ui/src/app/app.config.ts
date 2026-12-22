import { ApplicationConfig, Injectable, inject } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { RouterStateSnapshot, TitleStrategy, provideRouter } from '@angular/router';
import { routes } from './app.routes';

@Injectable({ providedIn: 'root' })
export class BuddhiTitleStrategy extends TitleStrategy {
  private readonly title = inject(Title);

  override updateTitle(snapshot: RouterStateSnapshot): void {
    const pageTitle = this.buildTitle(snapshot);
    this.title.setTitle(pageTitle ? `${pageTitle} · Buddhi` : 'Buddhi Local Agent');
    if (typeof document !== 'undefined') {
      queueMicrotask(() => {
        const main = document.getElementById('main-content');
        if (main instanceof HTMLElement) {
          main.focus({ preventScroll: true });
        }
      });
    }
  }
}

export const appConfig: ApplicationConfig = {
  providers: [
    provideRouter(routes),
    { provide: TitleStrategy, useClass: BuddhiTitleStrategy },
  ],
};
