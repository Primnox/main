import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { onPointerDown, rippleAt } from '../src/app/ripple';

/* The drop that spreads from a pressed main action (ripple.ts). */

function press(el: Element, init: Partial<PointerEventInit> = {}) {
  const e = new MouseEvent('pointerdown', { bubbles: true, button: 0, clientX: 30, clientY: 20, ...init }) as PointerEvent;
  Object.defineProperty(e, 'target', { value: el });
  onPointerDown(e);
}

function button(cls = 'pnx-ripple'): HTMLButtonElement {
  const b = document.createElement('button');
  b.className = cls;
  b.getBoundingClientRect = () => ({ left: 10, top: 10, width: 40, height: 20, right: 50, bottom: 30, x: 10, y: 10, toJSON: () => ({}) });
  document.body.appendChild(b);
  return b;
}

const drops = (el: Element) => el.querySelectorAll('.pnx-ripple-drop').length;
let reduce = false;

beforeEach(() => {
  reduce = false;
  window.matchMedia = vi.fn().mockImplementation((q: string) => ({ matches: q.includes('reduce') && reduce, media: q })) as never;
});
afterEach(() => {
  document.body.innerHTML = '';
  vi.useRealTimers();
});

describe('ripple', () => {
  it('a drop is centred on the press and sized to cover the button', () => {
    const b = button();
    const d = rippleAt(b, 30, 20);
    // 2.2 × the longer side (40) = 88; centred on (20, 10) inside the button.
    expect(d.style.width).toBe('88px');
    expect(d.style.left).toBe(`${20 - 44}px`);
    expect(d.style.top).toBe(`${10 - 44}px`);
    expect(d.getAttribute('aria-hidden')).toBe('true');
  });

  it('pressing an opted-in button, or anything inside it, adds one drop', () => {
    const b = button();
    const icon = document.createElement('span');
    b.appendChild(icon);
    press(icon);
    expect(drops(b)).toBe(1);
  });

  it('send buttons count without the class', () => {
    const b = button('pnx-send');
    press(b);
    expect(drops(b)).toBe(1);
  });

  it('other buttons, disabled ones and right clicks get nothing', () => {
    const plain = button('');
    press(plain);
    const off = button();
    off.disabled = true;
    press(off);
    const aria = button();
    aria.setAttribute('aria-disabled', 'true');
    press(aria);
    const right = button();
    press(right, { button: 2 });
    expect([plain, off, aria, right].map(drops)).toEqual([0, 0, 0, 0]);
  });

  it('nothing moves for someone who asked for less motion', () => {
    reduce = true;
    const b = button();
    press(b);
    expect(drops(b)).toBe(0);
  });

  it('the drop removes itself when its animation ends, or after a second regardless', () => {
    vi.useFakeTimers();
    const b = button();
    press(b);
    b.querySelector('.pnx-ripple-drop')!.dispatchEvent(new Event('animationend'));
    expect(drops(b)).toBe(0);
    press(b);
    press(b);
    expect(drops(b)).toBe(2);
    vi.advanceTimersByTime(1300);
    expect(drops(b)).toBe(0);
  });

  it('a press on text outside any button is ignored', () => {
    const t = document.createTextNode('hi');
    document.body.appendChild(t);
    expect(() => press(t as unknown as Element)).not.toThrow();
  });
});
