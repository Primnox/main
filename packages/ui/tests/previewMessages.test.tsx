/* The rule for what a preview frame is allowed to say back, and the viewer not
 * crashing when its host has no backend (the bug that took the Artifacts screen
 * down the first time a document was opened). */
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { Canvas } from '../src/components/Canvas';
import { HostContext, noopHost } from '../src/host';
import { NOTE_ERROR_MAX, NOTE_LINK_MAX, noteFrom } from '../src/lib/usePreviewMessages';

const msg = (over: Record<string, unknown>) => ({ __primnoxPreview: true, ...over });

describe('noteFrom', () => {
  it('turns an error into a note with its line, and a link into a note', () => {
    expect(noteFrom(msg({ type: 'error', message: 'x is not defined', line: 7 })))
      .toEqual({ kind: 'error', text: 'x is not defined (line 7)' });
    expect(noteFrom(msg({ type: 'error', message: 'boom', line: 0 }))).toEqual({ kind: 'error', text: 'boom' });
    expect(noteFrom(msg({ type: 'link', href: 'https://x.example' })))
      .toEqual({ kind: 'link', text: "Links don't open from a preview: https://x.example" });
  });

  it.each([
    ['nothing', null], ['undefined', undefined], ['a string', 'hello'], ['a number', 42], ['an array', [1, 2]],
    ['no marker', { type: 'error', message: 'x' }],
    ['a false marker', { __primnoxPreview: false, type: 'error', message: 'x' }],
    ['a truthy but not true marker', { __primnoxPreview: 'yes', type: 'error', message: 'x' }],
    ['an unknown type', msg({ type: 'navigate', href: 'https://x.example' })],
    ['an error with no message', msg({ type: 'error' })],
    ['an error whose message is not text', msg({ type: 'error', message: { toString: () => 'x' } })],
    ['a link whose href is not text', msg({ type: 'link', href: 5 })],
  ])('says nothing for %s', (_label, data) => {
    expect(noteFrom(data)).toBeNull();
  });

  it('ignores a line that is not a positive number', () => {
    for (const line of ['7', -3, NaN, null, {}]) {
      expect(noteFrom(msg({ type: 'error', message: 'm', line }))).toEqual({ kind: 'error', text: 'm' });
    }
  });

  it('cuts a very long message and link', () => {
    expect(noteFrom(msg({ type: 'error', message: 'a'.repeat(5000), line: 1 }))!.text.length).toBe(NOTE_ERROR_MAX + ' (line 1)'.length);
    expect(noteFrom(msg({ type: 'link', href: 'h'.repeat(5000) }))!.text.endsWith('h'.repeat(NOTE_LINK_MAX))).toBe(true);
  });
});

describe('the shared viewer with a host that has no backend', () => {
  it('says the document could not be opened instead of crashing', async () => {
    render(<HostContext.Provider value={noopHost}><Canvas id="ws_1" variant="panel" /></HostContext.Provider>);
    expect(await screen.findByRole('alert')).toHaveTextContent('That document could not be opened.');
  });

  it('does the same for an answer that has no files', async () => {
    const host = { ...noopHost, workspace: async () => ({ id: 'ws_1', title: 'x' }) };
    render(<HostContext.Provider value={host as never}><Canvas id="ws_1" variant="panel" /></HostContext.Provider>);
    expect(await screen.findByRole('alert')).toHaveTextContent('That document could not be opened.');
  });
});
