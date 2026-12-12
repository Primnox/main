/* Shortcuts work on layouts whose keys are not Latin, and Dvorak keeps working. */
import { describe, expect, it } from 'vitest';
import { opensShortcuts, pressed } from '../src/app/shortcuts';

describe('shortcut keys across layouts', () => {
  it('matches the letter on a Latin layout, upper or lower case', () => {
    expect(pressed({ key: 'k', code: 'KeyK' }, 'k')).toBe(true);
    expect(pressed({ key: 'K', code: 'KeyK' }, 'k')).toBe(true);
    expect(pressed({ key: 'j', code: 'KeyJ' }, 'k')).toBe(false);
  });
  it('matches the physical key on Russian, Greek, Arabic, Hebrew and Thai layouts', () => {
    expect(pressed({ key: 'л', code: 'KeyK' }, 'k')).toBe(true); // Russian
    expect(pressed({ key: 'κ', code: 'KeyK' }, 'k')).toBe(true); // Greek
    expect(pressed({ key: 'ل', code: 'KeyK' }, 'k')).toBe(true); // Arabic
    expect(pressed({ key: 'ך', code: 'KeyK' }, 'k')).toBe(true); // Hebrew
    expect(pressed({ key: 'า', code: 'KeyK' }, 'k')).toBe(true); // Thai
    expect(pressed({ key: 'л', code: 'KeyK' }, 'b')).toBe(false);
  });
  it('keeps Dvorak: the letter typed wins, not where the key sits', () => {
    // Dvorak: the physical K position types "t". It must not act as Ctrl+K.
    expect(pressed({ key: 't', code: 'KeyK' }, 'k')).toBe(false);
    expect(pressed({ key: 'k', code: 'KeyV' }, 'k')).toBe(true);
  });
  it('handles the punctuation shortcuts', () => {
    expect(pressed({ key: ',', code: 'Comma' }, ',')).toBe(true);
    expect(pressed({ key: 'б', code: 'Comma' }, ',')).toBe(true); // Russian
    expect(pressed({ key: '.', code: 'Slash' }, '/')).toBe(true); // Russian "/" key types "."
    expect(pressed({ key: 'ё', code: 'Backquote' }, '`')).toBe(true);
  });
  it('opens the shortcut list with Ctrl+/ on a non-Latin layout', () => {
    expect(opensShortcuts({ key: '.', code: 'Slash', ctrlKey: true, metaKey: false, altKey: false, target: null })).toBe(true);
  });
});
