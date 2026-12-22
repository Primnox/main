/* Tiles the model designs for chats on the desk (desk/tiles.ts, backend chat/tiles.py). */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { Desk, DeskContext, type DeskActions } from '../src/app/desk/Desk';
import { COLOURS, colourOf } from '../src/app/desk/colours';
import { MOTIF_NAMES } from '../src/app/desk/Motif';
import { SCENE_NAMES } from '../src/app/desk/Scene';
import { arrange } from '../src/app/desk/things';
import { designMissing, forgetAsked, readTile, TILE_COLOURS, TILE_MOTIFS, TILE_PATTERNS, TILE_SCENES } from '../src/app/desk/tiles';

const now = new Date(2026, 11, 18, 12);
const nothing = { chats: [], files: [], code: [], notes: [], events: [] };
const chat = (id: string, at: number, extra = {}) => ({ id, title: `Chat ${id}`, updated_at: at, turn_count: 1, ...extra });
const TILE = { headline: 'Paris on a budget', colour: 'amber', drawing: 'hills', big: '₹80,000', line: 'Four days in May' };

beforeEach(() => {
  localStorage.clear();
  forgetAsked();
  vi.restoreAllMocks();
});

describe('the lists the model chooses from', () => {
  const python = readFileSync(resolve(__dirname, '../../backend/primnox2/chat/tiles.py'), 'utf8');
  const tuple = (name: string) => [...(python.match(new RegExp(`^${name} = \\(([^)]*)\\)`, 'm'))?.[1] ?? '').matchAll(/"([^"]+)"/g)].map((m) => m[1]);
  it('are the backend’s, in the same order', () => {
    expect(tuple('COLOURS')).toEqual([...TILE_COLOURS]);
    expect(tuple('MOTIFS')).toEqual([...TILE_MOTIFS]);
    expect(tuple('SCENES')).toEqual([...TILE_SCENES]);
    expect(tuple('PATTERNS')).toEqual([...TILE_PATTERNS]);
  });
  it('name drawings the desk has, and its five colours', () => {
    for (const s of TILE_SCENES) expect(SCENE_NAMES).toContain(s);
    expect([...MOTIF_NAMES]).toEqual([...TILE_MOTIFS]);
    expect(TILE_COLOURS).toHaveLength(COLOURS.length);
  });
});

describe('reading a tile', () => {
  it('takes names off the lists and short strings, and nothing else', () => {
    expect(readTile(TILE)).toEqual({ headline: 'Paris on a budget', colour: 3, drawing: { pattern: 0 }, big: '₹80,000', line: 'Four days in May' });
    expect(readTile({ headline: 'Notes', drawing: 'notes' })).toEqual({ headline: 'Notes', drawing: { scene: 'notes' } });
    expect(readTile({ headline: 'Paris', drawing: 'travel' })).toEqual({ headline: 'Paris', drawing: { motif: 'travel' } });
    expect(readTile({ headline: 'Quiet', drawing: 'none' })?.drawing).toBe('none');
    expect(readTile({ headline: 'Odd', colour: '#f0f', drawing: '<svg/onload=x>' })).toEqual({ headline: 'Odd' });
    expect(readTile({ headline: '' })).toBeUndefined();
    expect(readTile(null)).toBeUndefined();
    expect(readTile(['Paris'])).toBeUndefined();
  });
});

describe('a designed chat on the desk', () => {
  it('shows the headline in place of the first message, and its line before the time', () => {
    const [t] = arrange({ ...nothing, chats: [chat('a', 5, { title: 'sup can you help me with something', tile: TILE })] }, (ms) => `at ${ms}`, { now });
    expect(t).toMatchObject({ kind: 'chat', title: 'Paris on a budget', line: 'Four days in May · at 5' });
  });
  it('without a tile, looks as it did', () => {
    const [t] = arrange({ ...nothing, chats: [chat('a', 5)] }, (ms) => `at ${ms}`, { now });
    expect(t).toMatchObject({ title: 'Chat a', line: 'at 5' });
    expect(t.tile).toBeUndefined();
  });
});

function show(chats: ReturnType<typeof chat>[]) {
  vi.spyOn(api, 'artifacts').mockResolvedValue({ artifacts: [] });
  vi.spyOn(api, 'codeSessions').mockResolvedValue({ sessions: [] });
  vi.spyOn(api, 'workspaces').mockResolvedValue({ workspaces: [] });
  vi.spyOn(api, 'calendarEvents').mockResolvedValue({ events: [], google: { connected: false } });
  const design = vi.spyOn(api, 'designTile').mockResolvedValue({ id: 'x', tile: null });
  const desk: DeskActions = { chats, openChat: vi.fn(() => Promise.resolve()), openFile: vi.fn(), openCode: vi.fn(), openNote: vi.fn(), go: vi.fn(), review: vi.fn() };
  render(<PrimnoxFluentProvider><DeskContext.Provider value={desk}><Desk onStart={vi.fn()} /></DeskContext.Provider></PrimnoxFluentProvider>);
  return design;
}

it('draws the tile as designed: its colour, its figure, its drawing', async () => {
  show([chat('a', 5, { tile: { ...TILE, drawing: 'calendar' } })]);
  const tile = await screen.findByRole('button', { name: /Paris on a budget/ });
  expect(tile).toHaveAttribute('data-designed');
  expect(tile).toHaveTextContent('₹80,000');
  expect(tile.style.backgroundColor).toBe('rgb(224, 168, 92)'); // amber, COLOURS[3]
  expect(tile.querySelector('.pnx-tile-scene')).not.toBeNull();
  // The chat it opens into wears the same colour.
  expect(colourOf('a')).toBe(COLOURS[3]);
});

it('asks the model for the tiles of older chats, once each, one at a time', async () => {
  const design = show([chat('a', 9), chat('b', 8, { tile: TILE }), chat('c', 7)]);
  await waitFor(() => expect(design).toHaveBeenCalledTimes(2));
  expect(design.mock.calls.map(([id]) => id)).toEqual(['a', 'c']);
  await designMissing(['a', 'c']);
  expect(design).toHaveBeenCalledTimes(2);
});

it('a failed design leaves the desk as it was', async () => {
  const design = vi.fn().mockRejectedValueOnce(new Error('model down')).mockResolvedValue({ tile: null });
  await expect(designMissing(['x', 'y'], design)).resolves.toBeUndefined();
  expect(design).toHaveBeenCalledTimes(2);
});

it('draws the picture of its topic the model picked, and guesses none from the title', async () => {
  show([chat('a', 9, { tile: { headline: 'Sleeping past 3am', drawing: 'sleep' } }), chat('b', 8, { title: 'plan my trip to paris' })]);
  const picked = await screen.findByRole('button', { name: /Sleeping past 3am/ });
  expect(picked.querySelector('svg.pnx-tile-scene')).not.toBeNull();
  // Not designed yet: the colour's own pattern, not a plane guessed from "trip".
  const plain = screen.getByRole('button', { name: /plan my trip to paris/ });
  expect(plain.querySelector('svg.pnx-tile-scene')).toBeNull();
  expect(plain.querySelector('svg.pnx-tile-art')).not.toBeNull();
});
