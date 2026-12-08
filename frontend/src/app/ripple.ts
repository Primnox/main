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

/* Icons with a motion of their own (motion.css, "Icon motion"): a back arrow
 * nudges left, reload turns once, and so on. The class `pnx-i-go` plays it
 * to the end even on a quick click, and pressing again replays it. */
const OWN_MOTION = '[class*="pnx-i-"]';

export function playIcon(button: Element): void {
  for (const icon of button.querySelectorAll<SVGElement | HTMLElement>(OWN_MOTION)) {
    icon.classList.remove('pnx-i-go');
    // Reading layout restarts the animation when the class goes back on.
    void icon.getBoundingClientRect();
    icon.classList.add('pnx-i-go');
    icon.addEventListener('animationend', () => icon.classList.remove('pnx-i-go'), { once: true });
  }
}

export function onPointerDown(e: PointerEvent): void {
  if (e.button !== 0 || reducedMotion()) return;
  const target = e.target instanceof Element ? e.target : null;
  const pressed = target?.closest('button, a[href], [role="button"], [role="tab"]');
  if (pressed && !pressed.matches(':disabled, [aria-disabled="true"]')) playIcon(pressed);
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
