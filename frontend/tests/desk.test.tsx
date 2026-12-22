/* Home's desk: what lies on it, in which colour, and what pressing a tile opens. */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { Desk, DeskContext, type DeskActions } from '../src/app/desk/Desk';
import { COLOURS, colourOf, dress } from '../src/app/desk/colours';
import { wordCount } from '../src/app/desk/Cover';
import { arrange, eventBig, eventLine, SLOTS } from '../src/app/desk/things';

const now = new Date(2026, 11, 17, 12);
const chat = (id: string, at: number, extra = {}) => ({ id, title: `Chat ${id}`, updated_at: at, turn_count: 1, ...extra });
const nothing = { chats: [], files: [], code: [], notes: [], events: [] };
const ago = (ms: number) => `at ${ms}`;
const file = { id: 'f', conversation_id: 'a', title: 'Budget', kind: 'sheet', language: null, current_version: 2, bytes: 1, created_at: 1, updated_at: 9 } as const;
const event = { id: 'e', source: 'local', calendar: null, title: 'Dentist', start: '2026-12-18T10:00:00', end: '2026-12-18T10:45:00', all_day: false, location: null, notes: null } as const;
/* The rendered desk reads the real clock, so its event is tomorrow from now: a
   fixed date stopped being "coming" once it passed, and the test failed from then on. */
const local = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 19);
const tomorrow = new Date(Date.now() + 86_400_000);
tomorrow.setHours(10, 0, 0, 0);
const soonEvent = { ...event, start: local(tomorrow), end: local(new Date(tomorrow.getTime() + 45 * 60_000)) };

beforeEach(() => localStorage.clear());

describe('what is on the desk', () => {
  it('is always full: starters fill what your own things do not', () => {
    const first = arrange(nothing, ago, { now });
    expect(first).toHaveLength(SLOTS);
    expect(first.every((t) => t.kind === 'start')).toBe(true);
    const some = arrange({ ...nothing, chats: [chat('a', 5)] }, ago, { now });
    expect(some[0].id).toBe('a');
    expect(some).toHaveLength(SLOTS);
  });
  it('questions due from your lessons have the last place, whatever is newer, and are gone once answered', () => {
    const chats = ['a', 'b', 'c', 'd', 'e', 'f'].map((id, i) => chat(id, i + 1));
    const due = { due: 5, about: ['Merge sort', 'Stacks', 'Photosynthesis'] };
    const t = arrange({ ...nothing, chats, events: [event], due }, ago, { now });
    expect(t).toHaveLength(SLOTS);
    expect(t.map((x) => x.kind)).toEqual(['chat', 'chat', 'chat', 'event', 'review']);
    expect(t[4]).toMatchObject({ title: '5 questions to review', line: 'Merge sort, Stacks, Photosynthesis' });
    expect(arrange({ ...nothing, chats, due: { due: 0, about: [] } }, ago, { now }).some((x) => x.kind === 'review')).toBe(false);
    // On an empty desk it takes the place of the offer to learn something.
    expect(arrange({ ...nothing, due: { due: 1, about: ['Stacks'] } }, ago, { now }).map((x) => x.id)).toEqual(['plan', 'make', 'code', 'day', 'review']);
  });
  it('leaves out empty chats and incognito ones', () => {
    const t = arrange({ ...nothing, chats: [chat('empty', 9, { turn_count: 0 }), chat('secret', 8, { incognito: true })] }, ago, { now });
    expect(t.some((x) => x.kind === 'chat')).toBe(false);
  });
  it('shows a chat that made a file as that file, once', () => {
    const t = arrange({ ...nothing, chats: [chat('a', 5)], files: [file] }, ago, { now });
    // A file made before anything was said in its chat is on the desk too.
    expect(arrange({ ...nothing, chats: [chat('a', 5, { turn_count: 0 })], files: [file] }, ago, { now })[0]).toMatchObject({ kind: 'file', id: t[0].id });
    expect(t.filter((x) => x.key === 'a')).toEqual([expect.objectContaining({ kind: 'file', id: 'f', title: 'Budget' })]);
  });
  it('keeps room for what is next, and not only chats', () => {
    const chats = [1, 2, 3, 4, 5, 6].map((n) => chat(`c${n}`, n * 10));
    const t = arrange({ ...nothing, chats, notes: [{ id: 'n', kind: 'document', title: 'Note', current_version: 1, created_at: 1, updated_at: 1 }], events: [event] }, ago, { now });
    expect(t).toHaveLength(SLOTS);
    expect(t.map((x) => x.kind)).toEqual(expect.arrayContaining(['event', 'note']));
  });
  it('says when an event is the way you would', () => {
    expect(eventLine(event, now)).toMatch(/^Tomorrow at 10/);
    expect(eventLine({ ...event, all_day: true, location: 'Mysuru' }, now)).toBe('Tomorrow, Mysuru');
  });
  it('counts down to an event within the hour, then says Now until it ends', () => {
    const at = (h: number, m: number) => new Date(2026, 11, 18, h, m);
    expect(eventBig(event, at(8, 59))).toBeUndefined();
    expect(eventBig(event, at(9, 12))).toBe('48 min');
    expect(eventBig(event, at(10, 5))).toBe('Now');
    expect(eventLine(event, at(10, 5))).toMatch(/^Until 10:45/);
    expect(eventBig({ ...event, all_day: true }, at(9, 12))).toBeUndefined();
  });
});

describe('colours', () => {
  it('a thing keeps its colour, and the newest five are all different', () => {
    const five = ['a', 'b', 'c', 'd', 'e'].map(colourOf);
    expect(new Set(five).size).toBe(COLOURS.length);
    expect(colourOf('a')).toBe(five[0]);
    expect(dress(['e', 'c', 'a', 'b', 'd'])).toEqual([five[4], five[2], five[0], five[1], five[3]]);
  });
});

it('sets a long message as text, not as a heading', () => {
  expect(wordCount('Plan a weekend in Coorg')).toBe('few');
  expect(wordCount('x'.repeat(120))).toBe('some');
  expect(wordCount('one\ntwo\nthree\nfour')).toBe('many');
});

it('opens what you press, and a starter writes in the box', async () => {
  vi.spyOn(api, 'artifacts').mockResolvedValue({ artifacts: [] });
  vi.spyOn(api, 'codeSessions').mockRejectedValue(new Error('off'));
  vi.spyOn(api, 'workspaces').mockResolvedValue({ workspaces: [] });
  vi.spyOn(api, 'calendarEvents').mockResolvedValue({ events: [soonEvent], google: { connected: false } });
  const desk: DeskActions = { chats: [chat('a', 5)], openChat: vi.fn(() => Promise.resolve()), openFile: vi.fn(), openCode: vi.fn(), openNote: vi.fn(), go: vi.fn(), review: vi.fn() };
  const onStart = vi.fn();
  render(<PrimnoxFluentProvider><DeskContext.Provider value={desk}><Desk onStart={onStart} /></DeskContext.Provider></PrimnoxFluentProvider>);
  fireEvent.click(await screen.findByRole('button', { name: /Chat a/ }));
  expect(desk.openChat).toHaveBeenCalledWith('a');
  fireEvent.click(screen.getByRole('button', { name: /Dentist/ }));
  expect(desk.go).toHaveBeenCalledWith('calendar');
  fireEvent.click(screen.getByRole('button', { name: /Plan something/ }));
  expect(onStart).toHaveBeenCalledWith('Plan ');
});
