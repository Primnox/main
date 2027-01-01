import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { beforeEach, describe, expect, it, vi } from 'vitest';

/* The chats in the sidebar (app/RecentsPanel.tsx). */
beforeEach(() => {
  localStorage.clear();
  vi.resetModules();
});
const colours = () => import('../src/app/desk/colours');

describe('a chat’s square', () => {
  it('always has a colour, the same one each time, and uses up no turn', async () => {
    const { COLOURS, colourOf, knownColour, listColour } = await colours();
    const old = Array.from({ length: 60 }, (_, i) => `old-${i}`);
    const shown = old.map(listColour);
    expect(shown.every((c) => (COLOURS as readonly string[]).includes(c))).toBe(true);
    expect(new Set(shown).size).toBe(COLOURS.length);
    expect(old.map(listColour)).toEqual(shown);
    expect(old.some(knownColour)).toBe(false);
    // The newest five, which the list hasn't shown yet, are still five different ones.
    expect(new Set(['n1', 'n2', 'n3', 'n4', 'n5'].map(colourOf)).size).toBe(5);
  });
  it('keeps the one it was seen in when it is opened, or comes onto the desk', async () => {
    const { colourOf, dress, listColour } = await colours();
    const [a, b] = ['chat-a', 'chat-b'].map(listColour);
    expect(colourOf('chat-a')).toBe(a);
    expect(dress(['chat-b'])).toEqual([b]);
    expect(listColour('chat-b')).toBe(b);
  });
});

/* jsdom lays nothing out: these are how it is written, each for something that was seen. */
describe('a row', () => {
  const src = readFileSync(resolve(__dirname, '../src/app/RecentsPanel.tsx'), 'utf8');
  it('a long project name leaves room for its menu', () => {
    const toggle = src.slice(src.indexOf('  folderToggle: {'), src.indexOf('  folderName: {'));
    expect(toggle).toMatch(/flex: 1,\s+minWidth: 0/);
    expect(toggle).not.toMatch(/width: '100%'/);
  });
  it('doesn’t move under the pointer', () => {
    expect(src).not.toMatch(/nudge/);
    expect(readFileSync(resolve(__dirname, '../src/styles/motion.css'), 'utf8')).not.toMatch(/nudge/);
  });
});
