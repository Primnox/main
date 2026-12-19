/* Pinned artifacts and the version timeline. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { ArtifactTimeline, since, whatHappened } from '../src/app/artifact/ArtifactTimeline';
import { PinnedArtifacts } from '../src/app/PinnedArtifacts';
import { forgetPins, refreshPins, setPinned } from '../src/app/data/pinnedArtifacts';
import { api, type ArtifactRow } from '../src/lib/crs';
import { hashToPlace, placeToHash } from '../src/web/place';

vi.mock('../src/app/ArtifactThumb', () => ({ ArtifactThumb: ({ version }: { version: number }) => <i data-testid={`thumb-${version}`} /> }));
const ui = (el: React.ReactElement) => render(<PrimnoxFluentProvider>{el}</PrimnoxFluentProvider>);
const row = (id: string, over: Partial<ArtifactRow> = {}): ArtifactRow => ({ id, conversation_id: 'c1', title: id, kind: 'html', language: null, current_version: 1, bytes: 1, created_at: 1, updated_at: 1, ...over });
beforeEach(() => forgetPins());
afterEach(() => vi.restoreAllMocks());

describe('pins', () => {
  it('show at once in the order they were pinned, and come back off', async () => {
    const pins = [row('art_a', { title: 'Budget', pinned_at: 1 })];
    vi.spyOn(api, 'artifacts').mockImplementation(async () => ({ artifacts: [...pins].reverse() }));
    vi.spyOn(api, 'pinArtifact').mockImplementation(async (id, on) => {
      if (on) pins.push(row(id, { title: 'Habits', pinned_at: 2 }));
      else pins.splice(pins.findIndex((p) => p.id === id), 1);
      return row(id);
    });
    const open = vi.fn();
    ui(<PinnedArtifacts activeId="art_a" onOpen={open} onOpenChat={() => {}} />);
    expect(screen.queryByText('Budget')).toBeNull();
    await act(() => refreshPins());
    expect(screen.getByRole('button', { name: 'Budget, Web page' })).toHaveAttribute('aria-current', 'page');
    await act(() => setPinned(row('art_b', { title: 'Habits' }), true));
    expect(screen.getAllByRole('listitem').map((l) => l.textContent)).toEqual(['Budget', 'Habits']);
    fireEvent.click(screen.getByRole('button', { name: 'Habits, Web page' }));
    expect(open).toHaveBeenCalledWith('art_b');
    fireEvent.click(screen.getByRole('button', { name: 'Options for Habits' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Unpin' }));
    await waitFor(() => expect(screen.queryByText('Habits')).toBeNull());
  });

  it('goes back when it could not be saved', async () => {
    vi.spyOn(api, 'pinArtifact').mockRejectedValue(new Error('no'));
    ui(<PinnedArtifacts activeId={null} onOpen={() => {}} onOpenChat={() => {}} />);
    await act(() => setPinned(row('art_a'), true).catch(() => undefined));
    expect(screen.queryByRole('listitem')).toBeNull();
  });

  it('have an address of their own on the web', () => {
    expect(placeToHash({ view: 'chats', chat: 'conv_1', settings: null, artifact: 'art_1f' })).toBe('#/artifact/art_1f');
    expect(hashToPlace('#/artifact/art_1f')).toMatchObject({ artifact: 'art_1f', chat: null });
    expect(hashToPlace('#/artifact/javascript:1')).toBeNull();
  });
});

describe('the timeline', () => {
  const v = (version: number, summary: string | null) => ({ version, summary, turn_id: null, created_at: 1, bytes: 1 });
  it('says what made each version', () => {
    expect(whatHappened(v(1, 'created'))).toBe('First version');
    expect(whatHappened(v(2, null))).toBe('Changed by Primnox');
    expect(whatHappened(v(3, 'edited by you'))).toBe('Changed by you');
    expect(whatHappened(v(4, 'restored version 2'))).toBe('Went back to version 2');
    expect(whatHappened(v(4, 'restored v2'))).toBe('Went back to version 2');
    expect(whatHappened(v(5, 'added a total'))).toBe('Added a total');
    expect(since(1_000, 31_000)).toBe('just now');
    expect(since(0, 5 * 60_000)).toBe('5 min ago');
  });
  it('steps with the arrows and shows what is pressed', () => {
    const pick = vi.fn();
    ui(<ArtifactTimeline id="a" kind="html" title="Budget" versions={[v(1, null), v(2, null), v(3, null)]} shown={3} onPick={pick} onClose={() => {}} />);
    expect(screen.getByRole('radio', { name: /^Version 3, the latest/ })).toBeChecked();
    fireEvent.keyDown(screen.getByRole('radiogroup'), { key: 'ArrowLeft' });
    expect(pick).toHaveBeenLastCalledWith(2);
    fireEvent.click(screen.getByRole('radio', { name: /^Version 1\./ }));
    expect(pick).toHaveBeenLastCalledWith(1);
  });
});

describe('when a version was made', () => {
  it('names the year when it is not this one', async () => {
    const { since } = await import('../src/app/artifact/ArtifactTimeline');
    const now = new Date(2026, 11, 19, 12).getTime();
    expect(since(new Date(2026, 11, 3).getTime(), now)).not.toMatch(/2026/);
    expect(since(new Date(2025, 11, 3).getTime(), now)).toMatch(/2025/);
  });
});
