/* Pinning and moving tiles: the order (things.ts), what is kept (pins.ts), and the desk itself. */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { Desk, DeskContext, type DeskActions } from '../src/app/desk/Desk';
import { arrange, newsOf, pinKey, SLOTS } from '../src/app/desk/things';
import { deskPins, forgetPins, placeOf, putOnDesk, takeOffDesk, togglePin, trade } from '../src/app/desk/pins';

const now = new Date(2026, 11, 22, 9);
const ago = (ms: number) => `at ${ms}`;
const chat = (id: string, at: number) => ({ id, title: `Chat ${id}`, updated_at: at, turn_count: 1 });
const note = (id: string, at: number) => ({ id, kind: 'document', title: `Note ${id}`, current_version: 1, created_at: 1, updated_at: at }) as const;
const event = { id: 'e1', source: 'local', calendar: null, title: 'Dentist', start: '2026-12-23T10:00:00', end: '2026-12-23T10:45:00', all_day: false, location: null, notes: null } as const;
type Lying = Parameters<typeof arrange>[0];
const desk = (more: Partial<Lying> = {}): Lying => ({ chats: [6, 5, 4, 3, 2, 1].map((n) => chat(`c${n}`, n * 10)), files: [], code: [], notes: [note('n1', 45), note('n2', 1)] as unknown as Lying['notes'], events: [event] as unknown as Lying['events'], ...more });
const lay = (d: Lying) => arrange(d, ago, { now, pinned: deskPins() }).map(pinKey);

beforeEach(() => {
  localStorage.clear();
  forgetPins();
});

describe('moving a tile', () => {
  it('trades two places, pins the one you moved, and leaves every other tile where it is', () => {
    const d = desk();
    const before = lay(d);
    expect(before).toHaveLength(SLOTS);
    for (let from = 0; from < SLOTS; from += 1) {
      for (let to = 0; to < SLOTS; to += 1) {
        localStorage.clear();
        forgetPins();
        trade(before, newsOf(d, now), from, to);
        const want = [...before];
        [want[from], want[to]] = [before[to], before[from]];
        expect(lay(d), `${from} to ${to}`).toEqual(want);
        if (from !== to) expect(deskPins().pins).toEqual({ [to]: before[from] });
      }
    }
  });
  it('moves a pinned tile you drop on, and it stays pinned', () => {
    const d = desk();
    const at = lay(d);
    togglePin(at, newsOf(d, now), 4);
    trade(lay(d), newsOf(d, now), 0, 4);
    expect(deskPins().pins).toEqual({ 0: at[4], 4: at[0] });
  });
  it('holds while newer things come: they fill the other places, newest on the large tile', () => {
    const d = desk();
    const before = lay(d);
    trade(before, newsOf(d, now), 0, 2);
    const later = desk({ chats: [chat('new', 99), ...d.chats] });
    const after = lay(later);
    expect(after[2]).toBe(before[0]);
    expect(after[0]).toBe('new');
    expect(new Set(after).size).toBe(SLOTS);
  });
});

describe('pinning', () => {
  it('moves nothing, on or off', () => {
    const d = desk();
    const before = lay(d);
    before.forEach((_, i) => {
      togglePin(lay(d), newsOf(d, now), i);
      expect(lay(d)).toEqual(before);
    });
    expect(Object.keys(deskPins().pins)).toHaveLength(SLOTS);
    before.forEach((_, i) => {
      togglePin(lay(d), newsOf(d, now), i);
      expect(lay(d)).toEqual(before);
    });
    expect(deskPins().pins).toEqual({});
  });
  it('two pinned chats do not keep the newest chats off', () => {
    putOnDesk('c1');
    putOnDesk('c2');
    const after = lay(desk());
    expect(after[4]).toBe('c1');
    expect(after[3]).toBe('c2');
    expect(after.slice(0, 3)).toContain('c6');
  });
  it('the next event keeps the place you gave it, whichever event it is by then', () => {
    const d = desk();
    trade(lay(d), newsOf(d, now), 3, 0);
    const then = desk({ events: [{ ...event, id: 'e2', title: 'Train' }] as unknown as Lying['events'], chats: [chat('new', 99)] });
    expect(arrange(then, ago, { now, pinned: deskPins() })[0]).toMatchObject({ kind: 'event', id: 'e2' });
  });
  it('a pin whose thing is gone leaves no gap, and holds again when it is back', () => {
    putOnDesk('c2');
    const gone = lay(desk({ chats: [chat('c6', 60), chat('c5', 50)] }));
    expect(gone).toHaveLength(SLOTS);
    expect(gone).not.toContain('c2');
    expect(lay(desk())[4]).toBe('c2');
  });
  it('from the sidebar: the last free place first, and it says when the desk is full', () => {
    expect(['a', 'b', 'c', 'd', 'e'].map(putOnDesk)).toEqual([true, true, true, true, true]);
    expect(placeOf(deskPins().pins, 'a')).toBe(4);
    expect(putOnDesk('a')).toBe(true);
    expect(putOnDesk('f')).toBe(false);
    takeOffDesk('c');
    expect(putOnDesk('f')).toBe(true);
    expect(placeOf(deskPins().pins, 'f')).toBe(2);
  });
});

describe('what is kept', () => {
  it('is there after a restart, without what only held for the moment', () => {
    const d = desk();
    trade(lay(d), newsOf(d, now), 1, 3);
    const pins = deskPins().pins;
    forgetPins();
    expect(deskPins()).toEqual({ pins, settled: null });
  });
  it('is read with care: what makes no sense is left out', () => {
    localStorage.setItem('primnox.deskPins', JSON.stringify({ 0: 'a', 1: 'a', 2: 7, 9: 'z', x: 'y', 4: 'b' }));
    expect(deskPins().pins).toEqual({ 0: 'a', 4: 'b' });
    forgetPins();
    localStorage.setItem('primnox.deskPins', 'not json');
    expect(deskPins().pins).toEqual({});
    vi.restoreAllMocks();
  });
});

describe('on the desk itself', () => {
  const chats = [5, 4, 3, 2, 1].map((n) => chat(`t${n}`, Date.now() - (6 - n) * 60_000));
  let act: DeskActions;
  const lay2 = async () => {
    vi.spyOn(api, 'artifacts').mockResolvedValue({ artifacts: [] });
    vi.spyOn(api, 'codeSessions').mockRejectedValue(new Error('off'));
    vi.spyOn(api, 'workspaces').mockResolvedValue({ workspaces: [] });
    vi.spyOn(api, 'calendarEvents').mockResolvedValue({ events: [], google: { connected: false } });
    act = { chats, openChat: vi.fn(() => Promise.resolve()), openFile: vi.fn(), openCode: vi.fn(), openNote: vi.fn(), go: vi.fn(), review: vi.fn() };
    render(<PrimnoxFluentProvider><DeskContext.Provider value={act}><Desk onStart={vi.fn()} /></DeskContext.Provider></PrimnoxFluentProvider>);
    await screen.findByRole('button', { name: /Chat t5/ });
    // Five places side by side, 100 wide.
    document.querySelectorAll<HTMLElement>('.pnx-slot').forEach((el) => {
      el.getBoundingClientRect = () => {
        const i = [...document.querySelectorAll('.pnx-slot')].indexOf(el);
        return { left: i * 100, right: i * 100 + 99, top: 0, bottom: 100, width: 99, height: 100, x: i * 100, y: 0 } as DOMRect;
      };
    });
  };
  const names = () => [...document.querySelectorAll('.pnx-tile-title')].map((t) => t.textContent!.replace('Chat ', ''));
  const tile = (i: number) => document.querySelectorAll<HTMLElement>('.pnx-tile')[i];
  // jsdom has no PointerEvent: a mouse event with the kind of pointer on it.
  const pointer = (type: string, el: Element | Window, x: number, kind = 'mouse') =>
    fireEvent(el, Object.assign(new MouseEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: 50, button: 0 }), { pointerType: kind }));
  const held = () => document.querySelectorAll('[data-lifted], [data-aimed]').length;

  it('a tile carried onto another trades places with it, and is not opened', async () => {
    await lay2();
    const [a, b, c, d, e] = names();
    pointer('pointerdown', tile(0), 50);
    pointer('pointermove', window, 250);
    expect(document.querySelectorAll('.pnx-slot')[2].hasAttribute('data-aimed')).toBe(true);
    pointer('pointerup', window, 250);
    fireEvent.click(tile(2));
    expect(names()).toEqual([c, b, a, d, e]);
    expect(act.openChat).not.toHaveBeenCalled();
    expect(held()).toBe(0);
    expect(screen.getAllByRole('button', { name: 'Pin here' }).map((x) => x.getAttribute('aria-pressed'))).toEqual(['false', 'false', 'true', 'false', 'false']);
    // And the next press is a press.
    await new Promise((r) => setTimeout(r, 5));
    fireEvent.click(tile(0));
    expect(act.openChat).toHaveBeenCalledOnce();
  });
  it('Escape, or letting go over nothing, puts it back; a finger scrolls instead', async () => {
    await lay2();
    const before = names();
    pointer('pointerdown', tile(0), 50);
    pointer('pointermove', window, 250);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(held()).toBe(0);
    pointer('pointerup', window, 250);
    pointer('pointerdown', tile(0), 50);
    pointer('pointermove', window, 900);
    pointer('pointerup', window, 900);
    pointer('pointerdown', tile(0), 50, 'touch');
    pointer('pointermove', window, 250, 'touch');
    expect(held()).toBe(0);
    pointer('pointerup', window, 250, 'touch');
    expect(names()).toEqual(before);
    expect(deskPins().pins).toEqual({});
  });
  it('without dragging: the pin, and the menu', async () => {
    await lay2();
    const [a, b, c, d, e] = names();
    fireEvent.click(screen.getAllByRole('button', { name: 'Pin here' })[1]);
    expect(deskPins().pins).toEqual({ 1: chats.find((x) => x.title === `Chat ${b}`)!.id });
    expect(names()).toEqual([a, b, c, d, e]);
    fireEvent.contextMenu(tile(4));
    const menu = await screen.findByRole('menu');
    expect(within(menu).getByText('Trade places with')).toBeInTheDocument();
    fireEvent.click(within(menu).getByRole('menuitem', { name: `Chat ${a}` }));
    expect(names()).toEqual([e, b, c, d, a]);
  });
});
