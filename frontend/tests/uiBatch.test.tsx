/* The hundred fixes (2026-12-16): the ones with behaviour to hold on to. */
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { WEB_SHORTCUTS } from '../src/app/shortcuts';
import { SentFiles } from '../src/app/SentFiles';
import { ArtifactCard } from '../src/app/ArtifactCard';
import { emptyState, reduce, type CrsEvent } from '../src/lib/crs';

describe('the files a message was sent with', () => {
  it('show by name, and arrive with the message itself', () => {
    render(<PrimnoxFluentProvider><SentFiles files={[{ id: 'a', name: 'notes.txt', kind: 'text' }, { id: 'b', name: 'cat.PNG', kind: 'image' }]} onOpen={() => {}} /></PrimnoxFluentProvider>);
    expect(screen.getByRole('button', { name: 'Open notes.txt' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Open cat.PNG' })).toBeInTheDocument();
    const before = { ...emptyState(), id: 'c' };
    const event = { kind: 'turn.created', scope: 'conversation', event_id: 'e1', sequence: 1, turn_id: 't', conversation_id: 'c', cursor: 1, ts: 1, payload: { user_message: { text: 'look' }, assets: [{ id: 'a', name: 'notes.txt', kind: 'text' }] } } as unknown as CrsEvent;
    expect(reduce(before, event).turns[0].assets).toEqual([{ id: 'a', name: 'notes.txt', kind: 'text' }]);
  });
});

describe('an artifact card', () => {
  const card = (version: number) => render(<PrimnoxFluentProvider><ArtifactCard id="x" title="Tracker" kind="html" version={version} onOpen={() => {}} /></PrimnoxFluentProvider>).container;
  it('numbers versions only when there is more than one', () => {
    expect(card(1).textContent).not.toContain('Version');
    expect(card(2).textContent).toContain('Version 2');
  });
});

describe('shortcuts on the web', () => {
  it('leave out Code, notes and tools', () => {
    const all = WEB_SHORTCUTS.flatMap((g) => [g.title, ...g.items.map((i) => i.what)]).join('\n');
    expect(all).toContain('Search everything');
    expect(all).not.toMatch(/\bCode\b|terminal|note|tool step/i);
  });
});
