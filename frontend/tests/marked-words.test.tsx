/* What is marked goes along with the next message (app/markers.ts, web/marked.ts, backend chat/marked.py). */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { useRef } from 'react';
import { beforeEach, describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { addMark, forgetMarks, placeOfRange, removeMark, wordsAt } from '../src/lib/marks';
import { markedNow, useMarkers } from '../src/app/markers';
import * as web from '../src/web/marked';

beforeEach(() => {
  localStorage.clear();
  forgetMarks();
});

const place = (el: Element, from: string, to = from) => {
  const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const r = document.createRange();
  for (let n = w.nextNode() as Text | null; n; n = w.nextNode() as Text | null) {
    if (n.data.includes(from)) r.setStart(n, n.data.indexOf(from));
    if (n.data.includes(to)) r.setEnd(n, n.data.indexOf(to) + to.length);
  }
  return placeOfRange(el, r)!;
};

function Chat({ id, shown = true }: { id: string; shown?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  useMarkers(box, id, shown, undefined);
  return (
    <div ref={box}>
      <div data-turn="t1"><div data-reply=""><p>Take the <b>overnight</b> train.</p><p>It costs ₹3,200.</p></div></div>
      <div data-turn="t2"><div data-reply=""><table><tbody><tr><td>Food</td><td>Yes</td></tr></tbody></table></div></div>
    </div>
  );
}

describe('the words marked in a chat', () => {
  it('are read in order, and two paragraphs or cells stay two words', () => {
    const { container } = render(<Chat id="c1" />);
    const [one, two] = container.querySelectorAll('[data-reply]');
    addMark('t2', place(two, 'Food', 'Yes'));
    addMark('t1', place(one, 'overnight', 'It costs'));
    expect(markedNow('c1')).toEqual(['overnight train. It costs', 'Food Yes']);
  });
  it('are only those of the chat on the page, and none once it is gone or the mark is off', () => {
    const { container, unmount } = render(<Chat id="c1" />);
    const mark = place(container.querySelector('[data-reply]')!, 'overnight');
    addMark('t1', mark);
    expect(markedNow('c2')).toEqual([]);
    expect(markedNow('c1')).toEqual(['overnight']);
    removeMark('t1', mark);
    expect(markedNow('c1')).toEqual([]);
    addMark('t1', mark);
    unmount();
    expect(markedNow('c1')).toEqual([]);
  });
  it('are nothing when the reply isn’t the text the mark was made in', () => {
    const { container } = render(<Chat id="c1" />);
    const reply = container.querySelector('[data-reply]')!;
    expect(wordsAt(reply, { at: 0, size: 4, of: 999 })).toBeNull();
  });
});

describe('on Primnox Web', () => {
  const py = readFileSync(resolve(__dirname, '../../backend/primnox2/chat/marked.py'), 'utf8').replace(/\r\n/g, '\n');
  it('the model is told as the desktop tells it', () => {
    const line = /^LINE = \(([\s\S]*?)"\)$/m.exec(py)![1].split('\n').map((l) => l.trim().replace(/^"|"$/g, '')).join('').replace(/\\n/g, '\n');
    expect(web.LINE).toBe(line);
    for (const name of ['MOST', 'LONGEST', 'IN_ALL'] as const) expect(web[name], name).toBe(Number(new RegExp(`^${name} = ([\\d_]+)`, 'm').exec(py)![1].replace('_', '')));
  });
  it('takes only words, each once, shortened in the middle, and not more than fit', () => {
    expect(web.markedAside(undefined)).toBe('');
    expect(web.markedAside(['', 3, null])).toBe('');
    expect(web.markedAside(['a\n b', 'a b', '$& x'])).toContain('\n- “a b”\n- “$& x”]');
    const long = web.markedAside([`start ${'x'.repeat(900)} end`]);
    expect(long).toMatch(/“start x+ \[…\] x+ end”/);
    expect(web.markedAside(Array.from({ length: 60 }, (_, i) => `passage ${i}`)).match(/\n- /g)).toHaveLength(web.MOST);
  });
});
