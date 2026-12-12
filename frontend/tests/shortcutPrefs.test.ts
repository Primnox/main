import { beforeEach, describe, expect, it } from 'vitest';
import { bindingFor, comboFrom, isDefault, matches, resetBinding, setBinding, takenBy } from '../src/app/shortcutPrefs';

const key = (k: string, mods: Partial<KeyboardEvent> = {}) =>
  new KeyboardEvent('keydown', { key: k, code: /^[a-z]$/i.test(k) ? `Key${k.toUpperCase()}` : '', ...mods });

describe('changeable shortcuts', () => {
  beforeEach(() => localStorage.clear());

  it('start at their defaults and match exactly', () => {
    expect(bindingFor('search')).toEqual(['Ctrl', 'K']);
    expect(matches(key('k', { ctrlKey: true }), 'search')).toBe(true);
    expect(matches(key('k', { ctrlKey: true, shiftKey: true }), 'search')).toBe(false);
    expect(matches(key('c', { metaKey: true, shiftKey: true }), 'copyLast')).toBe(true);
  });

  it('can be changed, turned off and reset', () => {
    setBinding('search', ['Ctrl', 'Alt', 'F']);
    expect(matches(key('k', { ctrlKey: true }), 'search')).toBe(false);
    expect(matches(key('f', { ctrlKey: true, altKey: true }), 'search')).toBe(true);
    setBinding('search', null);
    expect(bindingFor('search')).toBeNull();
    expect(matches(key('f', { ctrlKey: true, altKey: true }), 'search')).toBe(false);
    resetBinding('search');
    expect(isDefault('search')).toBe(true);
  });

  it('records only combinations that cannot fire while typing', () => {
    expect(comboFrom(key('k'))).toBeNull();
    expect(comboFrom(key('Shift', { shiftKey: true }))).toBeNull();
    expect(comboFrom(key('j', { ctrlKey: true, shiftKey: true }))).toEqual(['Ctrl', 'Shift', 'J']);
  });

  it('says which action already uses a combination', () => {
    expect(takenBy(['Ctrl', 'B'], 'search')).toBe('sidebar');
    expect(takenBy(['Ctrl', 'J'], 'search')).toBeNull();
  });
});
