/* Notes in the margin (app/MarginNotes.tsx): written, changed, taken off, and never lost from sight. */
import { useRef, useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api, type MarginNote } from '../src/lib/crs';
import { MarginNotes, useMargin, type NoteDraft } from '../src/app/MarginNotes';

const WORDS = 'Take the overnight train.';
const note = (id: string, text: string, extra: Partial<MarginNote> = {}): MarginNote => ({ id, turn_id: 't', at: 9, size: 9, of: WORDS.length, text, created_at: 1, updated_at: 1, ...extra });
let width = 1400;

function Chat({ incognito = false, start = null }: { incognito?: boolean; start?: NoteDraft | null }) {
  const box = useRef<HTMLDivElement>(null);
  const margin = useMargin('c', incognito);
  const [draft, setDraft] = useState<NoteDraft | null>(start);
  const [open, setOpen] = useState<string | null>(null);
  return (
    <PrimnoxFluentProvider>
      <div ref={box}>
        <MarginNotes scroller={box} margin={margin} draft={draft} onDraft={setDraft} open={open} onOpen={setOpen} />
        <div data-turn="t"><p data-reply="">{WORDS}</p></div>
      </div>
      <output>{draft ? 'writing' : 'not writing'}</output>
    </PrimnoxFluentProvider>
  );
}
const draft: NoteDraft = { turn: 't', place: { at: 9, size: 9, of: WORDS.length } };
const box = () => screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'Your note' });

beforeEach(() => {
  vi.restoreAllMocks();
  width = 1400;
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width);
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(() => ({ width, height: 20, top: 0, left: 0, right: width, bottom: 20, x: 0, y: 0 }) as DOMRect);
  vi.spyOn(api, 'marginNotes').mockResolvedValue({ notes: [] });
});

describe('a note in the margin', () => {
  it('is written with Enter, kept with its place, and stands there after', async () => {
    const add = vi.spyOn(api, 'addMarginNote').mockImplementation(async (turn, n) => note('n1', n.text, { turn_id: turn }));
    render(<Chat start={draft} />);
    fireEvent.change(await screen.findByRole('textbox', { name: 'Your note' }), { target: { value: '  ask Bob ' } });
    fireEvent.keyDown(box(), { key: 'Enter' });
    expect(await screen.findByRole('button', { name: 'ask Bob' })).toBeInTheDocument();
    expect(add).toHaveBeenCalledWith('t', { ...draft.place, text: 'ask Bob' });
    expect(screen.getByText('not writing')).toBeInTheDocument();
  });
  it('left empty, or left with Escape, was never there', async () => {
    const add = vi.spyOn(api, 'addMarginNote');
    render(<Chat start={draft} />);
    fireEvent.change(await screen.findByRole('textbox', { name: 'Your note' }), { target: { value: 'half a thou' } });
    fireEvent.keyDown(box(), { key: 'Escape' });
    expect(screen.getByText('not writing')).toBeInTheDocument();
    expect(add).not.toHaveBeenCalled();
  });
  it('that can’t be saved keeps what was written, and says why', async () => {
    vi.spyOn(api, 'addMarginNote').mockRejectedValue(new Error('This reply already has 100 notes. Delete one to add another.'));
    render(<Chat start={draft} />);
    fireEvent.change(await screen.findByRole('textbox', { name: 'Your note' }), { target: { value: 'ask Bob' } });
    fireEvent.keyDown(box(), { key: 'Enter' });
    expect((await screen.findByRole('alert')).textContent).toMatch(/already has 100 notes/);
    expect(box().value).toBe('ask Bob');
  });
  it('is changed where it stands, and one taken off can be put back', async () => {
    vi.mocked(api.marginNotes).mockResolvedValue({ notes: [note('n1', 'ask Bob')] });
    const change = vi.spyOn(api, 'changeMarginNote').mockImplementation(async (id, text) => note(id, text));
    const remove = vi.spyOn(api, 'deleteMarginNote').mockResolvedValue({ deleted: true });
    const offered = vi.fn();
    window.addEventListener('primnox:undo', offered, { once: true });
    render(<Chat />);
    fireEvent.click(await screen.findByRole('button', { name: 'ask Bob' }));
    fireEvent.change(box(), { target: { value: 'ask Ada' } });
    fireEvent.keyDown(box(), { key: 'Enter' });
    expect(await screen.findByRole('button', { name: 'ask Ada' })).toBeInTheDocument();
    expect(change).toHaveBeenCalledWith('n1', 'ask Ada');
    fireEvent.click(screen.getByRole('button', { name: 'Delete this note' }));
    await waitFor(() => expect(screen.queryByRole('note')).toBeNull());
    expect(remove).toHaveBeenCalledWith('n1');
    expect(offered).toHaveBeenCalledOnce();
  });
  it('whose words aren’t as they were is still shown, and says so', async () => {
    vi.mocked(api.marginNotes).mockResolvedValue({ notes: [note('n1', 'ask Bob', { of: 999 })] });
    render(<Chat />);
    expect(await screen.findByRole('button', { name: 'ask Bob' })).toBeInTheDocument();
    expect(screen.getByText(/text this note is about has changed/)).toBeInTheDocument();
  });
  it('is a pencil to open where there is no room beside the words', async () => {
    width = 800;
    vi.mocked(api.marginNotes).mockResolvedValue({ notes: [note('n1', 'ask Bob')] });
    render(<Chat />);
    const pencil = await screen.findByRole('button', { name: 'Open your note' });
    expect(screen.queryByRole('note')).toBeNull();
    fireEvent.click(pencil);
    expect(screen.getByRole('note')).toBeInTheDocument();
    act(() => { fireEvent.keyDown(screen.getByRole('button', { name: 'ask Bob' }), { key: 'Escape' }); });
    expect(await screen.findByRole('button', { name: 'Open your note' })).toBeInTheDocument();
  });
  it('is not even asked for in an incognito chat', () => {
    render(<Chat incognito />);
    expect(api.marginNotes).not.toHaveBeenCalled();
  });
});
