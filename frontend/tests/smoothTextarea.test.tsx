/* The long-chat message box keeps its own copy of the text: what's typed, and
 * what's set from outside, must always be what's in it. */
import { useState } from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { SmoothTextarea } from '../src/app/SmoothTextarea';

let outside: (t: string) => void = () => undefined;
let seen = '';
function Host({ smooth }: { smooth: boolean }) {
  const [t, setT] = useState('');
  outside = setT;
  seen = t;
  return (
    <PrimnoxFluentProvider>
      <SmoothTextarea aria-label="box" value={t} onText={setT} smooth={smooth} />
    </PrimnoxFluentProvider>
  );
}
const box = () => screen.getByLabelText('box') as HTMLTextAreaElement;

describe.each([true, false])('smooth=%s', (smooth) => {
  it('shows what is typed, passes it on, and takes text set from outside', () => {
    render(<Host smooth={smooth} />);
    for (const v of ['a', 'ab', 'a', 'a b']) fireEvent.change(box(), { target: { value: v } });
    expect(box().value).toBe('a b');
    expect(seen).toBe('a b');
    act(() => outside(''));
    expect(box().value).toBe('');
    fireEvent.change(box(), { target: { value: 'next' } });
    act(() => outside('a template'));
    expect(box().value).toBe('a template');
  });
});

it('keeps what was typed when the box is redrawn before React hears of it (Safari)', () => {
  const heard: string[] = [];
  const Box = () => {
    const [v, setV] = useState('');
    return <SmoothTextarea aria-label="race" value={v} smooth={false} onText={(t) => { heard.push(t); setV(t); }} />;
  };
  render(<PrimnoxFluentProvider><Box /></PrimnoxFluentProvider>);
  const el = screen.getByLabelText('race') as HTMLTextAreaElement;
  const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')!.set!;
  // A redraw with the old text, between the letter landing and the app's own listener.
  const redraw = () => set.call(el, '');
  document.addEventListener('input', redraw, true);
  act(() => {
    set.call(el, 'hello');
    el.dispatchEvent(new Event('input', { bubbles: true }));
  });
  document.removeEventListener('input', redraw, true);
  expect(heard).toEqual(['hello']);
  expect(el.value).toBe('hello');
});
