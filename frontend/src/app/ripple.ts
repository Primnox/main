/* A lilac drop spreads from where you pressed a main action (send, new chat,
 * new session): the liquid look's answer to a click. One listener for the
 * whole app; a button opts in with the `pnx-ripple` class (send buttons have
 * `pnx-send`, which counts too). The ring is drawn by motion.css and removes
 * itself when its animation ends. Nothing is added for someone who asked for
 * less motion. */

const OPT_IN = '.pnx-ripple, .pnx-send';

export function rippleAt(button: HTMLElement, clientX: number, clientY: number): HTMLSpanElement {
  const box = button.getBoundingClientRect();
  const size = Math.max(box.width, box.height) * 2.2;
  const drop = document.createElement('span');
  drop.className = 'pnx-ripple-drop';
  drop.setAttribute('aria-hidden', 'true');
  drop.style.width = drop.style.height = `${size}px`;
  drop.style.left = `${clientX - box.left - size / 2}px`;
  drop.style.top = `${clientY - box.top - size / 2}px`;
  drop.addEventListener('animationend', () => drop.remove(), { once: true });
  // A safety net where animations never run (jsdom, a hidden tab).
  window.setTimeout(() => drop.remove(), 1200);
  button.appendChild(drop);
  return drop;
}

function reducedMotion(): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export function onPointerDown(e: PointerEvent): void {
  if (e.button !== 0 || reducedMotion()) return;
  const target = e.target instanceof Element ? e.target : null;
  const button = target?.closest<HTMLElement>(OPT_IN);
  if (!button || button.matches(':disabled, [aria-disabled="true"]')) return;
  rippleAt(button, e.clientX, e.clientY);
}

let installed = false;
export function installRipple(): void {
  if (installed || typeof document === 'undefined') return;
  installed = true;
  document.addEventListener('pointerdown', onPointerDown, { passive: true });
}
