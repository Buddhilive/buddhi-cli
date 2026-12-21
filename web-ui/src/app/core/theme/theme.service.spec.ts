import { TestBed } from '@angular/core/testing';
import { beforeEach, describe, expect, it } from 'vitest';
import { ThemeService } from './theme.service';

describe('ThemeService', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove('dark');
    TestBed.configureTestingModule({});
  });

  it('cycles light -> dark -> system and toggles html.dark class', () => {
    const svc = TestBed.inject(ThemeService);
    svc.setMode('light');
    TestBed.flushEffects();
    expect(document.documentElement.classList.contains('dark')).toBe(false);
    expect(localStorage.getItem('buddhi-theme')).toBe('light');

    svc.cycle();
    TestBed.flushEffects();
    expect(svc.mode()).toBe('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(localStorage.getItem('buddhi-theme')).toBe('dark');

    svc.cycle();
    TestBed.flushEffects();
    expect(svc.mode()).toBe('system');
  });
});
