/* Small answers on Home and in Settings: the greeting, a starter's words in the box, a tile whose chat
 * is at work, going back to a tile, and the colours pouring. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { pour, pressedAt, PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { greeting } from '../src/app/ChatHome';
import { noteReplyEvent, resetReplyMarks } from '../src/app/data/replyMarks';
import { Desk, DeskContext, type DeskActions } from '../src/app/desk/Desk';
import { COLOURS, colourOf, knownColour, onColours, prefer } from '../src/app/desk/colours';
import { Motif, MOTIF_NAMES } from '../src/app/desk/Motif';
import { Scene, SCENE_NAMES } from '../src/app/desk/Scene';
import { SmoothTextarea } from '../src/app/SmoothTextarea';
import { foldInto } from '../src/lib/morph';

beforeEach(() => localStorage.clear());
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); resetReplyMarks(); });

it('greets by the clock and the calendar', () => {
  const at = (h: number) => greeting(new Date(2026, 11, 22, h));
  expect([at(3), at(8), at(13), at(20)]).toEqual(['Still up', 'Good morning', 'Good afternoon', 'Good evening']);
  expect(greeting(new Date(2027, 0, 1, 9))).toBe('Happy New Year');
});

it('a starter pointed at is written in the box, and what you typed is never touched', async () => {
  const box = (ghost: string | null, value = '') => <PrimnoxFluentProvider><SmoothTextarea value={value} onText={() => undefined} smooth={false} placeholder="Ask anything…" ghost={ghost} /></PrimnoxFluentProvider>;
  const { rerender } = render(box(null));
  const el = () => screen.getByRole<HTMLTextAreaElement>('textbox');
  expect(el().placeholder).toBe('Ask anything…');
  rerender(box('Plan a weekend…', 'my own words'));
  // Written a letter at a time, which a busy machine does slowly.
  await vi.waitFor(() => expect(el().placeholder).toBe('Plan a weekend…'), { timeout: 8000 });
  expect(el().value).toBe('my own words');
  rerender(box(null));
  expect(el().placeholder).toBe('Ask anything…');
});

describe('the desk', () => {
  const chat = { id: 'a', title: 'Goa trip', updated_at: Date.now(), turn_count: 1 };
  const desk = (): DeskActions => ({ chats: [chat], openChat: vi.fn(() => Promise.resolve()), openFile: vi.fn(), openCode: vi.fn(), openNote: vi.fn(), go: vi.fn(), review: vi.fn() });
  const lay = (onHint = vi.fn()) => {
    vi.spyOn(api, 'artifacts').mockResolvedValue({ artifacts: [] });
    vi.spyOn(api, 'codeSessions').mockRejectedValue(new Error('off'));
    vi.spyOn(api, 'workspaces').mockResolvedValue({ workspaces: [] });
    vi.spyOn(api, 'calendarEvents').mockResolvedValue({ events: [], google: { connected: false } });
    render(<PrimnoxFluentProvider><DeskContext.Provider value={desk()}><Desk onStart={vi.fn()} onHint={onHint} /></DeskContext.Provider></PrimnoxFluentProvider>);
    return onHint;
  };
  it('says a chat is still writing, then that it has a new reply', async () => {
    lay();
    const tile = await screen.findByRole('button', { name: /Goa trip/ });
    act(() => noteReplyEvent({ kind: 'token', conversation_id: 'a' }, null));
    expect(tile.textContent).toContain('Writing now');
    expect(tile.hasAttribute('data-working')).toBe(true);
    act(() => noteReplyEvent({ kind: 'turn.completed', conversation_id: 'a' }, null));
    expect(tile.textContent).toContain('New reply');
    expect(tile.hasAttribute('data-working')).toBe(false);
  });
  it('tells the box what a starter would ask, and takes it back', async () => {
    const onHint = lay();
    const plan = await screen.findByRole('button', { name: /Plan something/ });
    fireEvent.focus(plan);
    expect(onHint).toHaveBeenLastCalledWith('Plan a weekend by the sea…');
    fireEvent.blur(plan);
    expect(onHint).toHaveBeenLastCalledWith(null);
  });
  it('every picture has one line for the ink to run along, over the line itself', () => {
    for (const name of MOTIF_NAMES) {
      const { container, unmount } = render(<Motif name={name} />);
      const lines = container.querySelectorAll('.pnx-draw');
      expect(lines.length, name).toBeGreaterThan(0);
      expect(container.querySelectorAll('.pnx-bead').length, name).toBe(lines.length);
      expect(container.querySelector('.pnx-give'), name).not.toBeNull();
      unmount();
    }
  });
});

it('so does every empty place, and one part of it that gives', () => {
  for (const name of SCENE_NAMES) {
    const { container, unmount } = render(<Scene name={name} />);
    expect(container.querySelectorAll('.pnx-bead').length, name).toBe(container.querySelectorAll('.pnx-draw').length);
    expect(container.querySelector('.pnx-give'), name).not.toBeNull();
    unmount();
  }
});

describe('a chat’s small tile in the sidebar', () => {
  it('asks for a colour without giving one, so old chats don’t use up the newest five', () => {
    const before = colourOf('tile-first');
    expect(knownColour('tile-never-seen')).toBeUndefined();
    expect(knownColour('tile-first')).toBe(before);
    const next = colourOf('tile-second');
    expect(next).not.toBe(before);
  });
  it('hears when a colour is given or changed, once, and not in the middle of a drawing', async () => {
    const heard = vi.fn();
    const stop = onColours(heard);
    colourOf('tile-heard-a');
    colourOf('tile-heard-b');
    expect(heard).not.toHaveBeenCalled();
    await Promise.resolve();
    expect(heard).toHaveBeenCalledOnce();
    // Whichever it was given, another one.
    const other = ((COLOURS as readonly string[]).indexOf(knownColour('tile-heard-a')!) + 1) % COLOURS.length;
    prefer('tile-heard-a', other);
    await Promise.resolve();
    expect(heard).toHaveBeenCalledTimes(2);
    expect(knownColour('tile-heard-a')).toBe(COLOURS[other]);
    stop();
  });
});

it('a chat scrolled away has nowhere to fold from, so it just leaves', async () => {
  const start = vi.fn();
  vi.stubGlobal('document', Object.assign(document, { startViewTransition: start }));
  const head = document.createElement('div');
  head.getBoundingClientRect = () => ({ top: -300, bottom: -100 }) as DOMRect;
  const leave = vi.fn(() => Promise.resolve());
  await foldInto(head, 'a', leave);
  expect(leave).toHaveBeenCalledOnce();
  expect(start).not.toHaveBeenCalled();
  delete (document as { startViewTransition?: unknown }).startViewTransition;
});

describe('colours pouring', () => {
  it('starts at the pointer, or in the middle of a button pressed from the keyboard', () => {
    const b = document.createElement('button');
    b.getBoundingClientRect = () => ({ left: 100, top: 40, width: 60, height: 20 }) as DOMRect;
    expect(pressedAt({ clientX: 7, clientY: 9, detail: 1, currentTarget: b })).toEqual({ x: 7, y: 9 });
    expect(pressedAt({ clientX: 0, clientY: 0, detail: 0, currentTarget: b })).toEqual({ x: 130, y: 50 });
  });
  it('is simply made where it cannot be drawn, or when less motion is chosen in Primnox', () => {
    const change = vi.fn();
    pour(change, { x: 1, y: 1 });
    const start = vi.fn();
    Object.assign(document, { startViewTransition: start });
    document.documentElement.dataset.pnxMotion = 'reduced';
    pour(change, { x: 1, y: 1 });
    expect(change).toHaveBeenCalledTimes(2);
    expect(start).not.toHaveBeenCalled();
    delete document.documentElement.dataset.pnxMotion;
    delete (document as { startViewTransition?: unknown }).startViewTransition;
  });
});
