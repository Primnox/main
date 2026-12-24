/* The graphics driver goes while tiles are on the screen (app/liquid/engine.ts): they come back by themselves, or are
 * flat, and never blank. jsdom has no WebGL, so what stands in for it only counts what it is asked to draw. */
import { act, cleanup, render } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

let made: HTMLCanvasElement[] = [];
let drawn = 0;
let gives = true;
const real = HTMLCanvasElement.prototype.getContext;
beforeEach(() => {
  vi.resetModules();
  vi.useFakeTimers();
  [made, drawn, gives] = [[], 0, true];
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
  vi.stubGlobal('IntersectionObserver', class { observe() {} unobserve() {} disconnect() {} });
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{"stored":{"look.style":"liquid"}}')));
  for (const k of ['offsetWidth', 'offsetHeight'] as const) vi.spyOn(HTMLElement.prototype, k, 'get').mockReturnValue(200);
  HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, kind: string) {
    if (kind === '2d') return { clearRect() {}, drawImage() { drawn++; } };
    if (!gives) return null;
    made.push(this);
    return new Proxy({}, { get: (_, k) => (k === 'isContextLost' ? () => false : /^get(Shader|Program)Parameter$/.test(String(k)) ? () => true : /^[A-Z_\d]+$/.test(String(k)) ? 1 : () => ({})) });
  } as never;
  localStorage.setItem('primnox.style', 'liquid');
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); HTMLCanvasElement.prototype.getContext = real; localStorage.clear(); delete document.documentElement.dataset.pnxStyle; });

const tile = () => document.querySelector<HTMLElement>('.pnx-tile')!;
const lose = () => act(() => { made.at(-1)!.dispatchEvent(new Event('webglcontextlost')); });
const later = (ms: number) => act(() => { vi.advanceTimersByTime(ms); });
async function put() {
  const { PrimnoxFluentProvider } = await import('@primnox/ui');
  const { TileSkin } = await import('../src/app/liquid/Skin');
  render(<PrimnoxFluentProvider><button className="pnx-tile"><TileSkin colour="#3FB8AE" />Dinner</button></PrimnoxFluentProvider>);
  expect([tile().dataset.way, made.length, drawn]).toEqual(['liquid', 1, 1]);
}

it('is drawn again by itself, with a new one', async () => {
  await put();
  lose();
  later(200);
  expect([tile().dataset.way, made.length, drawn]).toEqual(['liquid', 2, 2]);
});
it('asks again when nothing is given at first', async () => {
  await put();
  gives = false;
  lose();
  later(200);
  expect(drawn).toBe(1);
  gives = true;
  later(1000);
  expect([tile().dataset.way, made.length, drawn]).toEqual(['liquid', 2, 2]);
});
it('is flat, with its words, when nothing is given at all', async () => {
  await put();
  gives = false;
  lose();
  later(6000);
  expect([tile().dataset.way, tile().querySelector('canvas')!.width, tile().textContent]).toEqual([undefined, 0, 'Dinner']);
  expect(vi.getTimerCount()).toBe(0);
});
it('stops trying when it goes again and again', async () => {
  await put();
  for (let i = 0; i < 3; i++) { lose(); later(200); }
  expect([tile().dataset.way, made.length]).toEqual(['liquid', 4]);
  lose();
  later(10_000);
  expect([tile().dataset.way, made.length]).toEqual([undefined, 4]);
});
