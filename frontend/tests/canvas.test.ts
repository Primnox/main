/* What a whiteboard, slides and a design are made of (lib/canvas.ts). */
import { describe, expect, it } from 'vitest';
import { TEMPLATES, blankCanvas, boxOf, copies, inkOn, lineEnds, linePath, penItem, penPath, readCanvas, sizeOf, snap, svgOf, without, wrap, writeCanvas, type Item } from '../src/lib/canvas';

const item = (k: Item['k'], more: Partial<Item> = {}): Item => ({ id: 'a', k, x: 0, y: 0, w: 100, h: 60, ...more });

describe('a page of things', () => {
  it('reads what a model writes, and fills in what it left out', () => {
    const f = readCanvas('{"items":[{"kind":"sticky","t":"Hi"},{"type":"arrow","from":"x","to":"y"},{"k":"blob"},{"k":"text","t":"Words"},{"k":"image","src":"https://spy.example/a.png"}]}');
    expect(f.pages[0]!.name).toBe('Page 1');
    expect(f.pages[0]!.items.map((i) => [i.k, i.w, i.h])).toEqual([['note', 160, 160], ['line', 160, 0], ['text', expect.any(Number), 26], ['image', 320, 220]]);
    expect(new Set(f.pages[0]!.items.map((i) => i.id)).size).toBe(4);
    // A picture from the internet would say the board had been opened.
    expect(f.pages[0]!.items[3]!.src).toBeUndefined();
  });
  it('is written a thing to a line and reads back the same', () => {
    const f = readCanvas(blankCanvas());
    f.pages[0]!.items = TEMPLATES[2]!.make();
    const t = writeCanvas(f);
    expect(t.split('\n').filter((l) => l.startsWith('{"id"') && l.includes('"k"'))).toHaveLength(9);
    expect(readCanvas(t)).toEqual(f);
  });
  it('joins things by their edges, wherever they are', () => {
    const all = [item('rect', { id: 'p' }), item('rect', { id: 'q', x: 300 })];
    const find = (id: string) => all.find((i) => i.id === id);
    const line = item('line', { id: 'l', from: 'p', to: 'q' });
    expect(lineEnds(line, find)).toEqual([[104, 30], [296, 30]]);
    all[1] = { ...all[1]!, x: 0, y: 300 };
    expect(lineEnds(line, find)).toEqual([[50, 64], [50, 296]]);
    expect(linePath([[0, 0], [100, 60]], true)).toBe('M0 0H38Q50 0 50 12V48Q50 60 62 60H100');
  });
  it('lets a line go where it was when what it joined is deleted, and copies joined things joined', () => {
    const items = [item('rect', { id: 'p' }), item('rect', { id: 'q', x: 300 }), item('line', { id: 'l', from: 'p', to: 'q' })];
    const left = without({ id: '1', name: '', items }, new Set(['q'])).items;
    expect(left[1]).toMatchObject({ from: 'p', x: 104, w: 192 });
    expect(left[1]!.to).toBeUndefined();
    const c = copies(items, 10, 0);
    expect(c[2]!.from).toBe(c[0]!.id);
    expect(c[2]!.from).not.toBe('p');
  });
  it('keeps a drawn line’s shape with fewer points', () => {
    const p = penItem(Array.from({ length: 50 }, (_, i) => [i, 0] as [number, number]).concat([[49, 30]]), '#000', 3);
    expect(p.pts).toEqual([0, 0, 1000, 0, 1000, 1000]);
    expect(penPath(p.pts!, p.w, p.h)).toMatch(/^M0 0Q49 0 49 15L49 30$/);
  });
  it('snaps to another’s edge, and knows the room a turned thing takes', () => {
    expect(snap({ x: 103, y: 500, w: 40, h: 40 }, [{ x: 0, y: 0, w: 100, h: 60 }], 6)).toMatchObject({ dx: -3, dy: 0 });
    expect(snap({ x: 130, y: 500, w: 40, h: 40 }, [{ x: 0, y: 0, w: 100, h: 60 }], 6).lines).toEqual([]);
    const b = boxOf(item('rect', { r: 90 }));
    expect([b.x, b.y, b.w, b.h].map(Math.round)).toEqual([20, -20, 60, 100]);
  });
  it('makes a note’s words fit, and breaks lines between words', () => {
    expect(sizeOf(item('note', { w: 160, h: 160, t: 'Hi' }))).toBe(24);
    expect(sizeOf(item('note', { w: 160, h: 160, t: 'word '.repeat(60) }))).toBeLessThan(14);
    expect(wrap('one two three', 60, 16)).toEqual(['one two', 'three']);
  });
  it('is a picture with nothing in it that runs or is fetched', () => {
    const f = readCanvas(JSON.stringify({ items: [{ k: 'note', t: '<script>x</script>', c: 'url(https://spy.example)' }, { k: 'rect', t: 'A & B', c: 'blue' }] }));
    const svg = svgOf(f, 0);
    expect(svg).not.toMatch(/<script|url\(|https:\/\/spy/);
    expect(svg).toContain('A &amp; B');
    expect(new DOMParser().parseFromString(svg, 'image/svg+xml').querySelector('parsererror')).toBeNull();
    expect(inkOn('#ffe066', 'x')).toBe('#1b1b20');
  });
});
