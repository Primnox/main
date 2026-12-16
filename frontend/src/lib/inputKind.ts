/* How the person last asked for something. A shortcut is pressed a hundred times a day by
 * someone who already knows what comes, so what it opens is just there; the same thing
 * reached with the pointer arrives with its motion. (backend/primnox2/skills/ui-feel) */
let shortcutAt = -Infinity;
const FRESH_MS = 400;

/** Whether what is happening now was asked for with a shortcut (Ctrl+K, Alt+2), not a click.
 *  Enter doesn't count: sending a message should still feel like sending one. */
export const byShortcut = (): boolean => performance.now() - shortcutAt < FRESH_MS;

/* Said on <html> for a moment, so the stylesheet (motion.css) can leave the motion out from
 * the first frame. Stopping it once it has begun showed one frame of it. */
const NEXT_TIP_MS = 350;
const off: Record<string, number> = {};
function mark(name: 'pnxShortcut' | 'pnxTips', ms: number): void {
  const root = document.documentElement;
  if (root.dataset[name] === undefined) root.dataset[name] = '';
  window.clearTimeout(off[name]);
  off[name] = window.setTimeout(() => delete root.dataset[name], ms);
}

let on = false;
export function watchInput(): void {
  if (on || typeof document === 'undefined') return;
  on = true;
  document.addEventListener('keydown', (e) => {
    if (!(e.ctrlKey || e.metaKey || e.altKey) || ['Control', 'Meta', 'Alt', 'AltGraph'].includes(e.key)) return;
    shortcutAt = performance.now();
    mark('pnxShortcut', FRESH_MS);
  }, true);
  document.addEventListener('pointerdown', () => {
    shortcutAt = -Infinity;
    delete document.documentElement.dataset.pnxShortcut;
  }, true);
  // A tooltip that follows straight after another is simply there. Fluent drops the wait by
  // itself; this drops the motion.
  const tips = document.getElementsByClassName('fui-Tooltip__content'); // live: no search on each move
  document.addEventListener('pointerover', () => { if (tips.length) mark('pnxTips', NEXT_TIP_MS); }, { capture: true, passive: true });
}
