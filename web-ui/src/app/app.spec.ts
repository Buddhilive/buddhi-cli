import { TestBed } from '@angular/core/testing';
import { App } from './app';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
    }).compileComponents();
  });

  it('should create the app', () => {
    const fixture = TestBed.createComponent(App);
    expect(fixture.componentInstance).toBeTruthy();
  });

  it('should render accessible shell landmarks and skip link', async () => {
    const fixture = TestBed.createComponent(App);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;

    const skipLink = el.querySelector('a.skip-link');
    expect(skipLink?.getAttribute('href')).toBe('#main-content');

    const nav = el.querySelector('nav[aria-label="Primary"]');
    expect(nav).not.toBeNull();

    const main = el.querySelector('main#main-content');
    expect(main).not.toBeNull();

    const headings = el.querySelectorAll('h1');
    expect(headings.length).toBe(1);
    expect(headings[0].textContent?.trim()).toBe('BuddhiAI CLI 2.0');
  });
});
