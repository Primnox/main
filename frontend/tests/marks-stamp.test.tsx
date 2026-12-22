/* Marked passages (lib/marks.ts), and the stamp (app/stamp.tsx). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { addMark, forgetMarks, lengthOf, markAt, marksOf, placeOfPoint, placeOfRange, rangeOfPlace, removeMark } from '../src/lib/marks';
import { STAMP_MS, stamp, StampLayer } from '../src/app/stamp';
import { saveArtifact } from '../src/app/artifactMeta';

beforeEach(() => {
  localStorage.clear();
  forgetMarks();
  document.body.innerHTML = '';
});

const reply = (html: string) => {
  const el = document.createElement('div');
  el.innerHTML = html;
  document.body.append(el);
  return el;
};
/** From the start of one passage to the end of another, as someone would drag. */
const drag = (el: Element, from: string, to = from) => {
  const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const r = document.createRange();
  for (let n = w.nextNode() as Text | null; n; n = w.nextNode() as Text | null) {
    if (n.data.includes(from)) r.setStart(n, n.data.indexOf(from));
    if (n.data.includes(to)) r.setEnd(n, n.data.indexOf(to) + to.length);
  }
  return r;
};
const HTML = '<p>Take the <strong>overnight</strong> train.</p><pre>npm test</pre><button>Copy</button><p>It costs ₹3,200.</p>';

describe('a mark', () => {
  it('comes back as the same words, across bold text and paragraphs', () => {
    const el = reply(HTML);
    for (const [from, to] of [['the ', 'overnight'], ['overnight', 'train'], ['train', 'It costs'], ['3,200', '3,200']]) {
      const r = drag(el, from, to);
      const place = placeOfRange(el, r)!;
      expect(rangeOfPlace(el, place)!.toString().replace('Copy', ''), from).toBe(r.toString().replace('Copy', '').trim());
    }
  });
  it('keeps where it is and nothing of what it says', () => {
    const el = reply(HTML);
    addMark('t1', placeOfRange(el, drag(el, '3,200'))!);
    const kept = localStorage.getItem('primnox.marks')!;
    expect(kept).not.toMatch(/3,200|costs/);
    expect(Object.keys(JSON.parse(kept).t1[0]).sort()).toEqual(['at', 'of', 'size']);
  });
  it('is not drawn over other words: a reply of another length is not the one it was made in', () => {
    const place = placeOfRange(reply(HTML), drag(document.body, 'overnight'))!;
    expect(rangeOfPlace(reply(HTML.replace('Take', 'You could take')), place)).toBeNull();
  });
  it('is not lost when a button in the reply says something else', () => {
    const el = reply(HTML);
    const place = placeOfRange(el, drag(el, '3,200'))!;
    el.querySelector('button')!.textContent = 'Copied to the clipboard';
    expect(rangeOfPlace(el, place)!.toString()).toBe('3,200');
  });
  it('leaves the spaces at its ends out, and is nothing when it is only spaces', () => {
    const el = reply('<p>one  two </p>');
    const t = el.querySelector('p')!.firstChild!;
    const r = document.createRange();
    r.setStart(t, 3);
    r.setEnd(t, 9);
    expect(rangeOfPlace(el, placeOfRange(el, r)!)!.toString()).toBe('two');
    r.setEnd(t, 5);
    expect(placeOfRange(el, r)).toBeNull();
  });
  it('joins one it touches, and is found and taken off by pressing it', () => {
    const el = reply(HTML);
    const of = lengthOf(el);
    addMark('t1', { at: 0, size: 8, of });
    addMark('t1', { at: 20, size: 4, of });
    addMark('t1', { at: 6, size: 6, of });
    expect(marksOf('t1')).toEqual([{ at: 0, size: 12, of }, { at: 20, size: 4, of }]);
    const caret = document.createRange();
    caret.setStart(el.querySelector('strong')!.firstChild!, 1);
    const here = placeOfPoint(el, caret)!;
    const m = markAt('t1', here.at, here.of)!;
    expect(m).toEqual({ at: 0, size: 12, of });
    removeMark('t1', m);
    expect(marksOf('t1')).toEqual([{ at: 20, size: 4, of }]);
    removeMark('t1', marksOf('t1')[0]);
    expect(localStorage.getItem('primnox.marks')).toBe('{}');
  });
  it('is read with care', () => {
    localStorage.setItem('primnox.marks', JSON.stringify({ a: [{ at: 0, size: 5, of: 3 }, { at: -1, size: 2, of: 9 }, { at: 1, size: 2, of: 9 }], b: 'x', c: [null] }));
    forgetMarks();
    expect(marksOf('a')).toEqual([{ at: 1, size: 2, of: 9 }]);
    expect(marksOf('b')).toEqual([]);
    expect(marksOf('c')).toEqual([]);
  });
});

describe('the stamp', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());
  const down = () => document.querySelector<HTMLElement>('.pnx-stamp');
  it('comes down where you pressed, kept on the window, and goes by itself', () => {
    render(<PrimnoxFluentProvider><StampLayer /></PrimnoxFluentProvider>);
    fireEvent(window, Object.assign(new MouseEvent('pointerdown', { clientX: 4, clientY: 300 }), {}));
    act(() => stamp('Pushed'));
    expect(down()!.textContent).toBe('Pushed');
    expect(down()!.style.left).toBe('96px');
    expect(down()!.style.top).toBe('300px');
    expect(down()!.getAttribute('aria-hidden')).toBe('true');
    act(() => { vi.advanceTimersByTime(STAMP_MS); });
    expect(down()).toBeNull();
  });
  it('says a file was exported once it has been', () => {
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:x', revokeObjectURL: () => undefined }));
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
    render(<PrimnoxFluentProvider><StampLayer /></PrimnoxFluentProvider>);
    act(() => saveArtifact('Notes', 'markdown', null, '# Hi'));
    expect(down()!.textContent).toBe('Exported');
  });
});
