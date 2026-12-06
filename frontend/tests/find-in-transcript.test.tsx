import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { useRef } from 'react';
import { FindBar, MAX_MATCHES, findRanges, foldCase, isFindKey } from '../src/app/findInTranscript';

/* Tracker 1.18: find in the conversation. */

const dom = (html: string) => {
  const d = document.createElement('div');
  d.innerHTML = html;
  document.body.appendChild(d);
  return d;
};
const texts = (rs: Range[]) => rs.map((r) => r.toString());

describe('finding', () => {
  afterEach(() => (document.body.innerHTML = ''));

  it('ignores case, finds every one, in reading order', () => {
    const d = dom('<p>Apple apple APPLE</p><p>pineapple</p>');
    expect(texts(findRanges(d, 'apple'))).toEqual(['Apple', 'apple', 'APPLE', 'apple']);
  });

  it('across bold, code and links inside one paragraph', () => {
    const d = dom('<p>hello <strong>wor</strong>ld and <code>npm</code> <a href="#">run</a></p>');
    expect(texts(findRanges(d, 'hello world'))).toEqual(['hello world']);
    expect(texts(findRanges(d, 'npm run'))).toEqual(['npm run']);
  });

  it('never across two paragraphs or list items', () => {
    const d = dom('<p>end of one</p><p>start of two</p><ul><li>a b</li><li>c</li></ul>');
    expect(findRanges(d, 'onestart')).toEqual([]);
    expect(findRanges(d, 'one start')).toEqual([]);
    expect(findRanges(d, 'bc')).toEqual([]);
  });

  it('a query like a regular expression is plain text', () => {
    const d = dom('<p>a.b a*b (x) [y] \\d</p>');
    expect(texts(findRanges(d, 'a.b'))).toEqual(['a.b']);
    expect(texts(findRanges(d, '(x)'))).toEqual(['(x)']);
    expect(texts(findRanges(d, '\\d'))).toEqual(['\\d']);
    expect(findRanges(d, '.*')).toEqual([]);
  });

  it('empty or spaces finds nothing', () => {
    const d = dom('<p>a b</p>');
    expect(findRanges(d, '')).toEqual([]);
    expect(findRanges(d, '   ')).toEqual([]);
  });

  it('overlapping repeats count once each, without running over', () => {
    const d = dom('<p>aaaa</p>');
    expect(findRanges(d, 'aa')).toHaveLength(2);
  });

  it('skips what is hidden, buttons and text boxes', () => {
    const d = dom('<p>key</p><div hidden>key</div><span aria-hidden="true">key</span><button>key</button><textarea>key</textarea><div style="display: none">key</div>');
    expect(findRanges(d, 'key')).toHaveLength(1);
  });

  it('letters that grow when lowercased do not shift later matches', () => {
    expect(foldCase('İstanbul')).toHaveLength('İstanbul'.length);
    const d = dom('<p>İİİ target</p>');
    expect(texts(findRanges(d, 'target'))).toEqual(['target']);
  });

  it('emoji and other wide characters', () => {
    const d = dom('<p>ship it 🚀 now 🚀</p>');
    expect(texts(findRanges(d, '🚀 now'))).toEqual(['🚀 now']);
  });

  it('stops at the cap', () => {
    const d = dom(`<p>${'x '.repeat(MAX_MATCHES + 50)}</p>`);
    expect(findRanges(d, 'x')).toHaveLength(MAX_MATCHES + 1);
  });
});

describe('the key', () => {
  const ev = (o: Partial<{ key: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean; shiftKey: boolean; target: EventTarget | null }>) => ({
    key: 'f', ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, target: document.body, ...o,
  });
  it('Ctrl+F on Windows/Linux, ⌘F on a Mac', () => {
    expect(isFindKey(ev({ ctrlKey: true }), false)).toBe(true);
    expect(isFindKey(ev({ metaKey: true }), true)).toBe(true);
    expect(isFindKey(ev({ metaKey: true }), false)).toBe(false);
    expect(isFindKey(ev({ ctrlKey: true }), true)).toBe(false);
  });
  it('not with Shift or Alt, not other letters, not in the terminal', () => {
    expect(isFindKey(ev({ ctrlKey: true, shiftKey: true }), false)).toBe(false);
    expect(isFindKey(ev({ ctrlKey: true, altKey: true }), false)).toBe(false);
    expect(isFindKey(ev({ ctrlKey: true, key: 'g' }), false)).toBe(false);
    const term = dom('<div class="xterm"><textarea></textarea></div>').querySelector('textarea')!;
    expect(isFindKey(ev({ ctrlKey: true, target: term }), false)).toBe(false);
  });
});

function View({ html }: { html: string }) {
  const ref = useRef<HTMLDivElement>(null);
  return (
    <FluentProvider theme={webLightTheme}>
      <input aria-label="composer" />
      <FindBar scroller={ref} />
      <div ref={ref} data-testid="t" dangerouslySetInnerHTML={{ __html: html }} />
    </FluentProvider>
  );
}

describe('the bar', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });
  const press = () => fireEvent.keyDown(window, { key: 'f', code: 'KeyF', ctrlKey: true });
  /* jsdom has no layout: say the transcript is on screen. */
  const onScreen = () => vi.spyOn(HTMLElement.prototype, 'getClientRects').mockReturnValue([{}] as unknown as DOMRectList);

  it('Ctrl+F opens it, counts, Enter and Shift+Enter step round, Esc closes', async () => {
    onScreen();
    render(<View html="<p>one cat</p><p>two cat</p><p>three cat</p>" />);
    act(() => void press());
    const box = await screen.findByRole('textbox', { name: 'Find in this conversation' });
    fireEvent.change(box, { target: { value: 'cat' } });
    expect(screen.getByRole('status')).toHaveTextContent('1 of 3');
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(screen.getByRole('status')).toHaveTextContent('2 of 3');
    fireEvent.keyDown(box, { key: 'Enter', shiftKey: true });
    fireEvent.keyDown(box, { key: 'Enter', shiftKey: true });
    expect(screen.getByRole('status')).toHaveTextContent('3 of 3');
    fireEvent.keyDown(box, { key: 'Escape' });
    expect(screen.queryByRole('search')).toBeNull();
  });

  it('says No matches, and the arrows are off', async () => {
    onScreen();
    render(<View html="<p>dog</p>" />);
    act(() => void press());
    fireEvent.change(await screen.findByRole('textbox', { name: /Find/ }), { target: { value: 'cat' } });
    expect(screen.getByRole('status')).toHaveTextContent('No matches');
    expect(screen.getByRole('button', { name: /Next/ })).toBeDisabled();
  });

  it('Ctrl+F is taken from the webview (its own find bar stays shut), Esc goes back to where you were', async () => {
    onScreen();
    render(<View html="<p>x</p>" />);
    const composer = screen.getByLabelText('composer');
    composer.focus();
    const e = new KeyboardEvent('keydown', { key: 'f', code: 'KeyF', ctrlKey: true, cancelable: true });
    act(() => void window.dispatchEvent(e));
    expect(e.defaultPrevented).toBe(true);
    fireEvent.keyDown(await screen.findByRole('textbox', { name: /Find/ }), { key: 'Escape' });
    expect(document.activeElement).toBe(composer);
  });

  it('a hidden transcript (another view in front) does not open it', () => {
    vi.spyOn(HTMLElement.prototype, 'getClientRects').mockReturnValue([] as unknown as DOMRectList);
    render(<View html="<p>x</p>" />);
    act(() => void press());
    expect(screen.queryByRole('search')).toBeNull();
  });

  it('not while a dialog is open', () => {
    onScreen();
    render(<View html="<p>x</p>" />);
    const d = dom('<div role="dialog" aria-modal="true"></div>');
    act(() => void press());
    expect(screen.queryByRole('search')).toBeNull();
    d.remove();
  });

  it('counts again as a reply streams in, keeping your place', async () => {
    onScreen();
    vi.useFakeTimers({ shouldAdvanceTime: true });
    render(<View html="<p>cat</p><p>cat</p>" />);
    act(() => void press());
    const box = await screen.findByRole('textbox', { name: /Find/ });
    fireEvent.change(box, { target: { value: 'cat' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(screen.getByRole('status')).toHaveTextContent('2 of 2');
    const p = document.createElement('p');
    p.textContent = 'a new cat';
    await act(async () => {
      screen.getByTestId('t').appendChild(p);
      await vi.advanceTimersByTimeAsync(300);
    });
    expect(screen.getByRole('status')).toHaveTextContent('2 of 3');
    vi.useRealTimers();
  });

  it('a match on screen only mid-scroll is still scrolled to (typing scrolls, then Enter)', async () => {
    onScreen();
    render(<View html='<p data-y="100">cat</p><p data-y="1700">cat</p>' />);
    const box = screen.getByTestId('t');
    /* Layout stood in: the box is 600 tall; a smooth scroll never arrives
       (scrollTop stays where it was), as when Enter comes mid-scroll. */
    let top = 1500;
    Object.defineProperty(box, 'scrollTop', { get: () => top, set: (v) => (top = v), configurable: true });
    Object.defineProperty(box, 'clientHeight', { value: 600, configurable: true });
    Object.defineProperty(box, 'scrollHeight', { value: 5000, configurable: true });
    box.getBoundingClientRect = () => ({ top: 0 }) as DOMRect;
    const to = vi.fn();
    box.scrollTo = to as unknown as typeof box.scrollTo;
    const had = Object.getOwnPropertyDescriptor(Range.prototype, 'getBoundingClientRect');
    Range.prototype.getBoundingClientRect = function (this: Range) {
      const y = Number((this.startContainer.parentElement as HTMLElement).dataset.y);
      return { top: y - top, width: 10, height: 10 } as DOMRect;
    };
    act(() => void press());
    const input = await screen.findByRole('textbox', { name: /Find/ });
    fireEvent.change(input, { target: { value: 'cat' } });
    expect(to).toHaveBeenLastCalledWith({ top: 0, behavior: 'smooth' });
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(to).toHaveBeenCalledTimes(2);
    expect(to.mock.calls[1][0].top).toBe(1500);
    if (had) Object.defineProperty(Range.prototype, 'getBoundingClientRect', had);
    else delete (Range.prototype as Partial<Range>).getBoundingClientRect;
  });
});
