/* "Ask about this" in a Code session (app/AskAboutSelection.tsx). jsdom lays nothing out, so a place is given to every range. */
import { useRef } from 'react';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { AskAboutSelection } from '../src/app/AskAboutSelection';

beforeAll(() => {
  Range.prototype.getBoundingClientRect = () => ({ left: 100, top: 300, bottom: 320, width: 80, height: 20 }) as DOMRect;
});

function Session({ onQuote }: { onQuote: (q: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  return (
    <PrimnoxFluentProvider>
      <AskAboutSelection scroller={box} onQuote={onQuote} />
      <div ref={box} data-testid="box">
        <article data-turn="t1"><div data-jump="prompt" id="you">Fix the login</div><p id="a">The token had run out.</p><pre id="out">2 passed</pre></article>
        <article data-turn="t2"><p id="b">Done.</p></article>
      </div>
      <p id="else">Files</p>
    </PrimnoxFluentProvider>
  );
}
const select = async (from: string, to = from) => {
  const r = document.createRange();
  r.setStart(document.getElementById(from)!.firstChild!, 0);
  const end = document.getElementById(to)!.firstChild as Text;
  r.setEnd(end, end.length);
  window.getSelection()!.removeAllRanges();
  window.getSelection()!.addRange(r);
  fireEvent.mouseUp(document.body);
  await act(async () => void (await new Promise((f) => setTimeout(f, 5))));
};
const pill = () => screen.queryByRole('button', { name: 'Ask about this' });

describe('selected words in a Code session', () => {
  it('go into the box as a quote, from an answer and from what a command said', async () => {
    const onQuote = vi.fn();
    render(<Session onQuote={onQuote} />);
    await select('a');
    fireEvent.click(pill()!);
    expect(onQuote).toHaveBeenCalledWith('> The token had run out.\n\n');
    await waitFor(() => expect(pill()).toBeNull());
    await select('out');
    fireEvent.click(pill()!);
    expect(onQuote).toHaveBeenLastCalledWith('> 2 passed\n\n');
  });
  it('offer nothing in your own request, over two answers, or outside the session', async () => {
    render(<Session onQuote={vi.fn()} />);
    for (const [from, to] of [['you', 'you'], ['a', 'b'], ['else', 'else']]) {
      await select(from, to);
      expect(pill(), `${from}-${to}`).toBeNull();
    }
  });
  it('let go of the button when the session is scrolled', async () => {
    render(<Session onQuote={vi.fn()} />);
    await select('a');
    expect(pill()).toBeTruthy();
    fireEvent.scroll(screen.getByTestId('box'));
    expect(pill()).toBeNull();
  });
});
