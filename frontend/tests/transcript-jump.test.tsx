/* Alt+↑/↓, Alt+Shift+↑/↓ and Alt+E move through a transcript (tracker 1.19). */
import { describe, expect, it, vi } from 'vitest';
import { act, render, fireEvent } from '@testing-library/react';
import { useRef } from 'react';
import { GAP, chooseJump, jumpFor, pickJump, useTranscriptJumps } from '../src/app/transcriptJump';

const key = (k: string, mods: Partial<KeyboardEvent> = {}, target: EventTarget | null = document.body) =>
  ({ key: k, code: k.length === 1 ? `Key${k.toUpperCase()}` : k, altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, target, ...mods });

describe('which keys jump', () => {
  it('Alt+arrows are messages, with Shift tool steps, Alt+E errors', () => {
    expect(jumpFor(key('ArrowUp', { altKey: true }))).toEqual({ kind: 'prompt', dir: -1 });
    expect(jumpFor(key('ArrowDown', { altKey: true }))).toEqual({ kind: 'prompt', dir: 1 });
    expect(jumpFor(key('ArrowUp', { altKey: true, shiftKey: true }))).toEqual({ kind: 'tool', dir: -1 });
    expect(jumpFor(key('e', { altKey: true }))).toEqual({ kind: 'error', dir: -1 });
  });

  it('macOS Alt+E (which types ´) is still Alt+E', () => {
    expect(jumpFor({ ...key('´', { altKey: true }), code: 'KeyE' })).toEqual({ kind: 'error', dir: -1 });
  });

  it('plain arrows, Ctrl/Cmd, and other letters are not jumps', () => {
    expect(jumpFor(key('ArrowUp'))).toBeNull();
    expect(jumpFor(key('ArrowUp', { altKey: true, ctrlKey: true }))).toBeNull();
    expect(jumpFor(key('ArrowUp', { altKey: true, metaKey: true }))).toBeNull();
    expect(jumpFor(key('x', { altKey: true }))).toBeNull();
    expect(jumpFor(key('e', { altKey: true, shiftKey: true }))).toBeNull();
  });

  it('a box with text keeps Alt+arrows for the text; an empty one does not', () => {
    const box = document.createElement('textarea');
    box.value = 'half a sentence';
    expect(jumpFor(key('ArrowUp', { altKey: true }, box))).toBeNull();
    box.value = '';
    expect(jumpFor(key('ArrowUp', { altKey: true }, box))).not.toBeNull();
  });
});

describe('where a jump goes', () => {
  it('back: the nearest one above the top; forward: the nearest one below', () => {
    expect(pickJump([-900, -300, 40, 600], -1)).toBe(1);
    expect(pickJump([-900, -300, 40, 600], 1)).toBe(2);
  });
  it('the one a jump just landed on (GAP below the top) is not picked again, either way', () => {
    expect(pickJump([-400, GAP, 500], -1)).toBe(0);
    expect(pickJump([-400, GAP, 500], 1)).toBe(2);
    expect(pickJump([-400, GAP + 3, 500], 1)).toBe(2);
  });
  it('presses during a scroll step on from the last landing', () => {
    expect(chooseJump({ tops: [-900, -300, 200, 600], dir: 1, viewHeight: 800, atEnd: false, lastIndex: 1 })).toBe(2);
    expect(chooseJump({ tops: [-900, -300, 200, 600], dir: -1, viewHeight: 800, atEnd: false, lastIndex: 0 })).toBe(-1);
    // a stale index (the list changed) falls back to the screen
    expect(chooseJump({ tops: [-900, 200], dir: -1, viewHeight: 800, atEnd: false, lastIndex: 7 })).toBe(0);
  });
  it('at the end, Alt+↑ goes to the latest message even when it is on screen', () => {
    expect(chooseJump({ tops: [100, 400], dir: -1, viewHeight: 800, atEnd: true, lastIndex: null })).toBe(1);
    // one below the fold doesn't count as on screen
    expect(chooseJump({ tops: [100, 790], dir: -1, viewHeight: 800, atEnd: true, lastIndex: null })).toBe(0);
    // already at the top: go to the one before
    expect(chooseJump({ tops: [-500, GAP], dir: -1, viewHeight: 800, atEnd: true, lastIndex: null })).toBe(0);
    // not at the end: only what's above counts
    expect(chooseJump({ tops: [100, 400], dir: -1, viewHeight: 800, atEnd: false, lastIndex: null })).toBe(-1);
  });
  it('nothing further that way says -1', () => {
    expect(pickJump([10, 50], -1)).toBe(-1);
    expect(pickJump([-50, -10], 1)).toBe(-1);
    expect(pickJump([], 1)).toBe(-1);
  });
});

function Transcript({ marks }: { marks: { kind: string; top: number }[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const said = useTranscriptJumps(ref);
  return (
    <>
      <div ref={ref} data-testid="box">
        {marks.map((m, i) => <div key={i} data-jump={m.kind} data-top={m.top} />)}
      </div>
      <output>{said?.text ?? ''}</output>
    </>
  );
}

function mount(marks: { kind: string; top: number }[]) {
  const r = render(<Transcript marks={marks} />);
  const box = r.getByTestId('box');
  const rect = (top: number) => ({ top, bottom: top + 20, left: 0, right: 100, width: 100, height: 20, x: 0, y: top, toJSON() {} });
  box.getBoundingClientRect = () => rect(0) as DOMRect;
  box.getClientRects = () => [rect(0)] as unknown as DOMRectList;
  box.scrollTo = vi.fn() as never;
  box.querySelectorAll<HTMLElement>('[data-jump]').forEach((el) => {
    el.getBoundingClientRect = () => rect(Number(el.dataset.top)) as DOMRect;
    el.getClientRects = () => [rect(0)] as unknown as DOMRectList;
  });
  return { ...r, box };
}
const said = (r: ReturnType<typeof render>) => r.container.ownerDocument.querySelector('output')!.textContent;

describe('jumping in a transcript', () => {
  it('scrolls to the message, rings it, and says which one', () => {
    const r = mount([{ kind: 'prompt', top: -800 }, { kind: 'tool', top: -500 }, { kind: 'prompt', top: -200 }, { kind: 'prompt', top: 400 }]);
    act(() => { fireEvent.keyDown(window, { key: 'ArrowUp', altKey: true }); });
    expect(r.box.scrollTo).toHaveBeenCalledWith(expect.objectContaining({ top: -200 - GAP }));
    const marks = r.box.querySelectorAll('[data-jump="prompt"]');
    expect(marks[1].classList.contains('pnx-landed')).toBe(true);
    expect(said(r)).toBe('Your message 2 of 3.');
  });

  it('says so when there is nothing that way, or nothing at all', () => {
    const r = mount([{ kind: 'prompt', top: GAP }]);
    act(() => { fireEvent.keyDown(window, { key: 'ArrowUp', altKey: true }); });
    expect(said(r)).toBe('No earlier message from you.');
    act(() => { fireEvent.keyDown(window, { key: 'ArrowDown', altKey: true }); });
    expect(said(r)).toBe('No later message from you.');
    act(() => { fireEvent.keyDown(window, { key: 'e', code: 'KeyE', altKey: true }); });
    expect(said(r)).toBe('No errors in this conversation.');
  });

  it('a dialog on top keeps the keys', () => {
    const r = mount([{ kind: 'prompt', top: -100 }]);
    const d = document.createElement('div');
    d.setAttribute('role', 'dialog');
    d.setAttribute('aria-modal', 'true');
    document.body.appendChild(d);
    act(() => { fireEvent.keyDown(window, { key: 'ArrowUp', altKey: true }); });
    expect(r.box.scrollTo).not.toHaveBeenCalled();
    d.remove();
  });

  it('a hidden transcript (another view) does nothing', () => {
    const r = mount([{ kind: 'prompt', top: -100 }]);
    r.box.getClientRects = () => [] as unknown as DOMRectList;
    act(() => { fireEvent.keyDown(window, { key: 'ArrowUp', altKey: true }); });
    expect(r.box.scrollTo).not.toHaveBeenCalled();
  });
});
