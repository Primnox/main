/* Notes in a phone-width column: one thing at a time. The list comes first
 * (the note picked for you on load is not forced open), a row opens its note
 * with "All notes" to go back. Side by side the note was 150px wide. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { NotesView } from '../src/app/views/NotesView';
import { api } from '../src/lib/crs';

const row = { id: 'n1', title: 'Groceries', kind: 'markdown', current_version: 1, updated_at: Date.now() };

function Host({ start = null }: { start?: string | null }) {
  const [id, setId] = useState<string | null>(start);
  return <NotesView selectedId={id} onSelect={setId} />;
}

const at = (width: number, start: string | null = null) => {
  vi.spyOn(api, 'workspaces').mockResolvedValue({ workspaces: [row] } as never);
  vi.spyOn(api, 'workspace').mockResolvedValue({ id: 'n1', title: 'Groceries', files: { 'note.md': '- eggs' }, current_version: 1 } as never);
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width } as DOMRect);
  render(<PrimnoxFluentProvider><Host start={start} /></PrimnoxFluentProvider>);
};

afterEach(() => vi.restoreAllMocks());

describe('Notes at phone width', () => {
  it('shows the list first, opens a note, and goes back', async () => {
    at(420);
    const first = await screen.findByRole('button', { name: /Groceries/ });
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByRole('button', { name: 'All notes' })).toBeNull();
    fireEvent.click(first);
    const back = await screen.findByRole('button', { name: 'All notes' });
    expect(screen.queryByRole('searchbox')).toBeNull();
    fireEvent.click(back);
    const row = await screen.findByRole('button', { name: /Groceries/ });
    // Focus comes back to the note's row, not the page.
    expect(document.activeElement).toBe(row);
    expect(screen.queryByRole('button', { name: 'All notes' })).toBeNull();
  });

  it('opens straight to a note handed in from elsewhere', async () => {
    at(420, 'n1');
    expect(await screen.findByRole('button', { name: 'All notes' })).toBeTruthy();
  });

  it('keeps list and note side by side when there is room', async () => {
    at(1000);
    await screen.findByRole('button', { name: /Groceries/ });
    expect(screen.queryByRole('button', { name: 'All notes' })).toBeNull();
  });
});
