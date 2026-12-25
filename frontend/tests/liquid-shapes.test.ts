import { expect, it } from 'vitest';
import { ball, neck, towards } from '../src/app/liquid/shapes';

/* jsdom draws nothing: what is asked of the pen is looked at instead. */
function pen() {
  const said: number[][] = [];
  const p = new Proxy({} as Record<string, unknown>, { get: (t, k) => t[k as string] ?? ((...a: unknown[]) => { said.push(a.filter((x): x is number => typeof x === 'number')); return { addColorStop: (at: number) => said.push([at]) }; }), set: (t, k, v) => { t[k as string] = v; return true; } });
  return { p: p as unknown as CanvasRenderingContext2D, said };
}
it('joins two balls wherever they are, and never with a number that is none', () => {
  for (const [a, b] of [[{ x: 0, y: 0, r: 40 }, { x: 200, y: 50, r: 20 }], [{ x: 0, y: 0, r: 40 }, { x: 10, y: 0, r: 60 }], [{ x: 5, y: 5, r: 0 }, { x: 90, y: 5, r: 1 }], [{ x: 5, y: 5, r: 9 }, { x: 5, y: 5, r: 9 }], [{ x: 0, y: 0, r: 500 }, { x: 0, y: 1, r: 500 }]]) {
    const { p, said } = pen();
    neck(p, a, b, ['#000000', '#FFFFFF']);
    ball(p, a, '#000000');
    expect(said.flat().every(Number.isFinite), JSON.stringify([a, b])).toBe(true);
  }
});
it('mixes colours', () => expect([towards('#000000', '#FFFFFF', 0), towards('#000000', '#ffffff', 0.5), towards('#3FB8AE', '#0c0c14', 1)]).toEqual(['#000000', '#808080', '#0c0c14']));
