import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, render, renderHook } from '@testing-library/react';
import { homeMood, paceOf, toolMood, turnMood } from '../src/app/face/faceMood';
import { placeInTime, spanOf } from '../src/app/face/timeline';
import { pokedTooMuch } from '../src/app/face/HomeFace';
import { rgbOf, strandsFor } from '../src/app/face/engine';
import { readFace, setFace, useFace } from '../src/app/face/facePref';
import { addMoods, MOOD_INFO } from '../src/app/face/moods';
import { Face } from '../src/app/face/Face';

afterEach(() => act(() => setFace('strip')));

describe('its mood is what is really happening', () => {
  it('for each state a reply can be in', () => {
    const of = (status: string, toolCalls: { name: string; status: string }[] = []) => turnMood({ status, toolCalls }, true);
    expect(of('queued')).toBe('waiting');
    expect(of('building_context')).toBe('gathering');
    expect(turnMood({ status: 'building_context' }, false)).toBe('thinking'); // the web has no memory to look in
    expect(of('thinking')).toBe('thinking');
    expect(of('streaming')).toBe('writing');
    expect(of('awaiting_input')).toBe('needs');
    expect(of('completed')).toBe('done');
    expect(of('failed')).toBe('error');
    expect(of('cancelled')).toBe('stopped');
    expect(of('tool_running', [{ name: 'web_search', status: 'completed' }, { name: 'run_python', status: 'running' }])).toBe('sandbox');
    expect(of('tool_running')).toBe('tools');
    expect(turnMood(undefined, true)).toBe('idle');
  });
  it('for each kind of tool', () => {
    expect(toolMood('web_fetch')).toBe('web');
    expect(toolMood('memory_search')).toBe('gathering');
    expect(toolMood('memory_delete')).toBe('forget');
    expect(toolMood('create_event')).toBe('tools');
  });
  it('by the clock on Home', () => {
    expect([2, 4, 5, 12, 22, 23].map((h) => homeMood(h))).toEqual(['night', 'night', 'home', 'home', 'home', 'night']);
  });
  it('at the pace words arrive, never out of range', () => {
    expect(paceOf(1, 1000)).toBe(0.08);
    expect(paceOf(9999, 1)).toBe(1);
    expect(paceOf(30, 100)).toBeCloseTo(0.5);
  });
});

it('every mood has a name, a sentence and a way to move', () => {
  const nothing = vi.fn();
  const set = { S: {}, P: {}, C: {}, LANES: [], NOW: 0, TAU: 6.28 };
  const moves = addMoods(new Proxy(set, { get: (t, k) => (k in t ? t[k as never] : nothing) }));
  expect(Object.keys(moves).sort()).toEqual(Object.keys(MOOD_INFO).sort());
  for (const m of Object.values(MOOD_INFO)) {
    expect(m.name).toBeTruthy();
    expect(m.about).toMatch(/\.$/);
  }
});

it('places chats on the loop: now first, older further round, never over the edge', () => {
  const now = 1_800_000_000_000;
  const day = 86_400_000;
  const span = spanOf([now - 300 * day, now], now);
  const at = [0, 1, 30, 300, 900].map((d) => placeInTime(now - d * day, span));
  expect([...at].sort((a, b) => a - b)).toEqual(at);
  expect(at[0]).toBeCloseTo(0.04);
  expect(at[4]).toBeCloseTo(0.94);
  expect(placeInTime(now + day, span)).toBeCloseTo(0.04); // a clock that is ahead
  expect(placeInTime(now - day, spanOf([now - day], now))).toBeLessThan(0.5); // one day is not the whole loop
});

it('minds four quick pokes, not four slow ones', () => {
  const quick: number[] = [];
  expect([0, 200, 400, 600].map((t) => pokedTooMuch(quick, t))).toEqual([false, false, false, true]);
  const slow: number[] = [];
  expect([0, 900, 1800, 2700].some((t) => pokedTooMuch(slow, t))).toBe(false);
});

it('reads the accent however it is written', () => {
  expect(rgbOf(' #ff0000', [0, 0, 0])).toEqual([1, 0, 0]);
  expect(rgbOf('#0f0', [0, 0, 0])).toEqual([0, 1, 0]);
  expect(rgbOf('rgb(0, 0, 255)', [0, 0, 0])).toEqual([0, 0, 1]);
  expect(rgbOf('', [0.1, 0.2, 0.3])).toEqual([0.1, 0.2, 0.3]);
});

it('is remembered, and everything showing it changes at once', () => {
  const { result } = renderHook(() => useFace());
  expect(result.current).toBe('strip');
  act(() => setFace('drop'));
  expect(result.current).toBe('drop');
  expect(localStorage.getItem('primnox.face')).toBe('drop');
  act(() => setFace('strip'));
  expect(readFace()).toBe('strip');
  expect(localStorage.getItem('primnox.face')).toBeNull();
});

it('leaves the drop where the strip can’t be drawn', async () => {
  // jsdom has no WebGL: exactly the machine this is for.
  vi.spyOn(console, 'info').mockImplementation(() => undefined);
  vi.spyOn(console, 'error').mockImplementation(() => undefined);
  const { findByText } = render(<Face mood="home" width={100} height={60} fallback={<p>the drop</p>} />);
  expect(await findByText('the drop', undefined, { timeout: 8000 })).toBeTruthy();
});

it('gains strands with your chats, from one on the first day to all of them', () => {
  const at = [0, 1, 5, 20, 99, 5000].map(strandsFor);
  expect(at[0]).toBeCloseTo(0.2);
  expect([...at].sort((a, b) => a - b)).toEqual(at);
  expect(at[4]).toBeCloseTo(1);
  expect(at[5]).toBe(1);
});
