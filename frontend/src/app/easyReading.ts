/* A font that is easier to read, with more room between letters and words.
 * Atkinson Hyperlegible or OpenDyslexic are used when installed on the device;
 * otherwise Verdana, which ships with the system: wide shapes, and b/d/p/q that are hard to
 * mix up. Applied as <html data-pnx-reading="easy">, read by styles/density.css. */

const KEY = 'primnox.easyReading';

export function readEasyReading(): boolean {
  try {
    return window.localStorage.getItem(KEY) === 'on';
  } catch {
    return false;
  }
}

/* The face used while easy reading is on. Both are bundled (open-licence
 * fonts from @fontsource) and fetched only when chosen, so they cost nothing
 * for anyone who leaves this off. "system" is Verdana, which ships with the OS. */
export type EasyFont = 'atkinson' | 'opendyslexic' | 'system';
export const EASY_FONTS: { id: EasyFont; label: string }[] = [
  { id: 'atkinson', label: 'Atkinson Hyperlegible' },
  { id: 'opendyslexic', label: 'OpenDyslexic' },
  { id: 'system', label: 'Verdana (from your system)' },
];
const FONT_KEY = 'primnox.easyReadingFont';

export function readEasyFont(): EasyFont {
  try {
    const v = window.localStorage.getItem(FONT_KEY);
    return v === 'opendyslexic' || v === 'system' ? v : 'atkinson';
  } catch {
    return 'atkinson';
  }
}

function loadFont(font: EasyFont) {
  if (font === 'atkinson') {
    void import('@fontsource/atkinson-hyperlegible-next/400.css');
    void import('@fontsource/atkinson-hyperlegible-next/700.css');
  } else if (font === 'opendyslexic') {
    void import('@fontsource/opendyslexic/400.css');
    void import('@fontsource/opendyslexic/700.css');
  }
}

export function setEasyFont(font: EasyFont) {
  try {
    window.localStorage.setItem(FONT_KEY, font);
  } catch {
    /* storage blocked: it holds until a reload */
  }
  document.documentElement.dataset.pnxReadingFont = font;
  loadFont(font);
}

export function applyEasyReading(on: boolean) {
  if (typeof document === 'undefined') return;
  if (on) {
    const font = readEasyFont();
    document.documentElement.dataset.pnxReading = 'easy';
    document.documentElement.dataset.pnxReadingFont = font;
    loadFont(font);
  } else {
    delete document.documentElement.dataset.pnxReading;
    delete document.documentElement.dataset.pnxReadingFont;
  }
}

export function setEasyReading(on: boolean) {
  applyEasyReading(on);
  try {
    if (on) window.localStorage.setItem(KEY, 'on');
    else window.localStorage.removeItem(KEY);
  } catch {
    /* storage blocked: it holds until a reload */
  }
}
