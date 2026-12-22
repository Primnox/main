/* What was left in the design notes: the living mark, pencil that fades, memory's line, the drop. */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api, reduce, type ConversationState } from '../src/lib/crs';
import { noteReplyEvent, resetReplyMarks } from '../src/app/data/replyMarks';
import { inkOf } from '../src/app/desk/age';
import { Desk, DeskContext, type DeskActions } from '../src/app/desk/Desk';
import { forgetPins } from '../src/app/desk/pins';
import { markState, useLiveMark } from '../src/app/liveMark';
import { Remembered } from '../src/app/Remembered';

const DAY = 86_400_000;
beforeEach(() => { localStorage.clear(); forgetPins(); });
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); resetReplyMarks(); });

describe('the mark', () => {
  it('shows facts, the most pressing first', () => {
    expect(markState({ connected: false, writing: true, hour: 2 })).toBe('offline');
    expect(markState({ connected: true, writing: true, hour: 2 })).toBe('working');
    expect([23, 0, 4].map((hour) => markState({ connected: true, writing: false, hour }))).toEqual(['night', 'night', 'night']);
    expect([5, 12, 22].map((hour) => markState({ connected: true, writing: false, hour }))).toEqual([null, null, null]);
  });
  it('moves while a chat is writing, and a blink of the connection is not news', () => {
    vi.useFakeTimers({ now: new Date(2026, 11, 22, 12) });
    const App = ({ on }: { on: boolean }) => (useLiveMark(on), null);
    const mark = () => document.documentElement.dataset.pnxMark;
    const { rerender } = render(<App on />);
    expect(mark()).toBeUndefined();
    act(() => noteReplyEvent({ kind: 'token', conversation_id: 'a' }, null));
    expect(mark()).toBe('working');
    act(() => noteReplyEvent({ kind: 'turn.completed', conversation_id: 'a' }, null));
    rerender(<App on={false} />);
    act(() => { vi.advanceTimersByTime(1500); });
    expect(mark()).toBeUndefined();
    act(() => { vi.advanceTimersByTime(1000); });
    expect(mark()).toBe('offline');
    rerender(<App on />);
    expect(mark()).toBeUndefined();
  });
});

describe('pencil', () => {
  it('is full for two days, then only ever fades, and never to nothing', () => {
    const now = 400 * DAY;
    expect([0, 1, 2].map((d) => inkOf(now - d * DAY, now))).toEqual([1, 1, 1]);
    let last = 1;
    for (let d = 2; d < 400; d += 1) {
      const ink = inkOf(now - d * DAY, now);
      expect(ink).toBeLessThanOrEqual(last);
      expect(ink).toBeGreaterThan(0.3);
      last = ink;
    }
    expect(inkOf(0, now)).toBe(1);
  });
  it('does not fade once the tile is pinned, and the drop takes the colour pointed at', async () => {
    vi.spyOn(api, 'artifacts').mockResolvedValue({ artifacts: [] });
    vi.spyOn(api, 'codeSessions').mockRejectedValue(new Error('off'));
    vi.spyOn(api, 'workspaces').mockResolvedValue({ workspaces: [] });
    vi.spyOn(api, 'calendarEvents').mockResolvedValue({ events: [], google: { connected: false } });
    const desk: DeskActions = { chats: [{ id: 'old', title: 'Old plan', updated_at: Date.now() - 30 * DAY, turn_count: 1 }], openChat: vi.fn(() => Promise.resolve()), openFile: vi.fn(), openCode: vi.fn(), openNote: vi.fn(), go: vi.fn(), review: vi.fn() };
    const { container } = render(<PrimnoxFluentProvider><div className="pnx-desk"><DeskContext.Provider value={desk}><Desk onStart={vi.fn()} /></DeskContext.Provider></div></PrimnoxFluentProvider>);
    const tile = await screen.findByRole('button', { name: /Old plan/ });
    expect(tile.style.getPropertyValue('--pnx-ink-left')).toBe('0.5');
    fireEvent.click(screen.getAllByRole('button', { name: 'Pin here' })[0]);
    expect(tile.style.getPropertyValue('--pnx-ink-left')).toBe('1');
    const home = container.querySelector<HTMLElement>('.pnx-desk')!;
    fireEvent.pointerOver(tile);
    expect(home.hasAttribute('data-catching')).toBe(true);
    expect(home.style.getPropertyValue('--pnx-catch')).toBe(tile.style.getPropertyValue('--pnx-thing'));
    fireEvent.pointerLeave(container.querySelector('.pnx-board')!);
    expect(home.hasAttribute('data-catching')).toBe(false);
  });
});

describe('what was remembered', () => {
  const kept = { id: 'm1', text: 'Lives in Pune' };
  it('is told as it is written, once each', () => {
    const s = { id: 'c', turns: [{ id: 't' }] } as unknown as ConversationState;
    const e = { kind: 'memory.written', scope: 'conversation', conversation_id: 'c', turn_id: 't', payload: { memory_id: 'm1', text: 'Lives in Pune' } } as never;
    expect(reduce(reduce(s, e), e).turns[0].remembered).toEqual([kept]);
  });
  it('is said in its words, opens Memory, and can be forgotten where it stands', async () => {
    const open = vi.fn();
    const forget = vi.spyOn(api, 'forgetMemory').mockResolvedValue({});
    render(<PrimnoxFluentProvider><Remembered before={[kept]} now={[kept]} onOpenMemory={open} /></PrimnoxFluentProvider>);
    expect(screen.getAllByText(/Lives in Pune/)).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: 'Remembered' }));
    expect(open).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole('button', { name: 'Forget: Lives in Pune' }));
    expect(await screen.findByText('Forgotten.')).toBeInTheDocument();
    expect(forget).toHaveBeenCalledWith('m1');
  });
  it('stays, and says so, when it could not be forgotten', async () => {
    vi.spyOn(api, 'forgetMemory').mockRejectedValue(new Error('Memory is busy. Try again in a moment.'));
    render(<PrimnoxFluentProvider><Remembered now={[kept]} onOpenMemory={vi.fn()} /></PrimnoxFluentProvider>);
    fireEvent.click(screen.getByRole('button', { name: 'Forget: Lives in Pune' }));
    expect((await screen.findByRole('alert')).textContent).toMatch(/Memory is busy/);
    expect(screen.getByText(/Lives in Pune/)).toBeInTheDocument();
  });
});

/* A skill's trigger words and the words of a reply had one class between them, so each word of a reply
   came in as a chip with a background, and struck through under the pointer. */
it('the words of a reply being written are only faded in, never dressed as something else', () => {
  const css = ['desk', 'motion', 'fluid-surfaces', 'density'].map((f) => readFileSync(resolve(__dirname, `../src/styles/${f}.css`), 'utf8')).join('\n');
  const rules = [...css.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/([^{}]*\.pnx-word(?![\w-])[^{}]*)\{([^{}]*)\}/g)].map((m) => m[2].trim());
  expect(rules.length).toBeGreaterThan(0);
  for (const r of rules) expect(r).toMatch(/^animation:[^;]*;?$/);
});
