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

export function applyEasyReading(on: boolean) {
  if (typeof document === 'undefined') return;
  if (on) document.documentElement.dataset.pnxReading = 'easy';
  else delete document.documentElement.dataset.pnxReading;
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
