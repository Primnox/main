/* What you asked stays on one line at the top while its answer is read (app/AskedLine.tsx). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useRef } from 'react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { AskedLine, askedAbove } from '../src/app/AskedLine';

describe('which request it is', () => {
  // The list begins at 100. The first answer is 900 tall, the second follows it.
  const turns = (by: number) => [
    { id: 'a', top: 100 - by, bottom: 1000 - by, askedBottom: 160 - by },
    { id: 'b', top: 1020 - by, bottom: 2000 - by, askedBottom: 1080 - by },
  ];
  it('none while the request itself can be seen', () => expect(askedAbove(turns(20), 100)).toBeNull());
  it('the one whose answer fills the screen', () => {
    expect(askedAbove(turns(400), 100)).toBe('a');
    expect(askedAbove(turns(1300), 100)).toBe('b');
  });
  it('none over the next request as it comes up', () => expect(askedAbove(turns(860), 100)).toBeNull());
  it('none above the first', () => expect(askedAbove([], 100)).toBeNull());
});

describe('the line', () => {
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });
  it('says it on one line with its files, and goes back to it', async () => {
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function (this: Element) {
      const [top, bottom] = this.hasAttribute('data-turn') ? [-500, 900] : this.hasAttribute('data-jump') ? [-500, -400] : [0, 600];
      return { top, bottom, left: 0, right: 0, width: 0, height: bottom - top, x: 0, y: top, toJSON: () => ({}) } as DOMRect;
    });
    const scrollTo = vi.fn();
    function Page() {
      const box = useRef<HTMLDivElement>(null);
      return (
        <PrimnoxFluentProvider>
          <AskedLine scroller={box} asked={[{ id: 't', text: 'Fix the\n  login page', files: 2 }]} />
          <div ref={(el) => { box.current = el; if (el) el.scrollTo = scrollTo as never; }}><div data-turn="t"><p data-jump="prompt">Fix the login page</p></div></div>
        </PrimnoxFluentProvider>
      );
    }
    render(<Page />);
    const line = await waitFor(() => screen.getByRole('button', { name: 'Go back to your message: Fix the login page' }));
    expect(line).toHaveTextContent('2 files');
    fireEvent.click(line);
    expect(scrollTo).toHaveBeenCalled();
  });
});
