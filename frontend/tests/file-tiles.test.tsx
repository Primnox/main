/* The files that go with a message, in the box and under your words (app/files/FileTiles.tsx). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { CodeComposer } from '../src/app/code/CodeComposer';
import { emptyCode, mergeHistory, foldCode } from '../src/app/code/codeFold';
import { sessionMarkdown } from '../src/app/code/sessionMarkdown';
import { FileTiles } from '../src/app/files/FileTiles';

const words: Record<string, string> = { a: 'Rent went up in March', b: 'Call the plumber' };
beforeEach(() => {
  vi.spyOn(api, 'preview').mockImplementation(async (id: string) => ({ kind: 'text', text: words[id] ?? 'other', language: 'text' }) as never);
  vi.spyOn(api, 'assetVersions').mockResolvedValue({ versions: [] } as never);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('files in the box', () => {
  type F = { localId: string; id: string | null; name: string; kind?: string; bytes?: number; status: 'uploading' | 'ready' | 'failed'; error?: string };
  const three: F[] = [
    { localId: '1', id: 'a', name: 'notes.txt', kind: 'text', bytes: 2048, status: 'ready' },
    { localId: '2', id: null, name: 'big.pdf', bytes: 9_000_000, status: 'uploading' },
    { localId: '3', id: null, name: 'none.txt', status: 'failed', error: 'This file is empty.' },
  ];
  function Box({ onOpen = () => {}, onEmpty = () => {} }: { onOpen?: (id: string, name: string) => void; onEmpty?: () => void }) {
    const [files, set] = useState(three);
    return <PrimnoxFluentProvider><FileTiles files={files} onOpen={onOpen} onRemove={(f) => set((l) => l.filter((x) => x.localId !== f.localId))} onEmpty={onEmpty} /></PrimnoxFluentProvider>;
  }

  it('show what is in them, their name, what they are and how large', async () => {
    const onOpen = vi.fn();
    render(<Box onOpen={onOpen} />);
    expect(await screen.findByText('Rent went up in March')).toBeInTheDocument();
    expect(screen.getByText('notes.txt')).toBeInTheDocument();
    expect(screen.getByText(/· 2 KB$/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Open notes.txt' }));
    expect(onOpen).toHaveBeenCalledWith('a', 'notes.txt');
  });

  it('one still going up, and one that failed, say so and do not open', () => {
    const onOpen = vi.fn();
    render(<Box onOpen={onOpen} />);
    fireEvent.click(screen.getByRole('button', { name: 'big.pdf is uploading' }));
    fireEvent.click(screen.getByRole('button', { name: 'none.txt didn’t upload. This file is empty.' }));
    expect(onOpen).not.toHaveBeenCalled();
    expect(screen.getByText('Uploading…')).toBeInTheDocument();
    expect(screen.getByText('Didn’t upload')).toBeInTheDocument();
  });

  it('taking one off leaves the keyboard on the next, and at the end somewhere', () => {
    const onEmpty = vi.fn();
    render(<Box onEmpty={onEmpty} />);
    fireEvent.click(screen.getByRole('button', { name: 'Remove notes.txt' }));
    expect(screen.getByRole('button', { name: 'Remove big.pdf' })).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: 'Delete' });
    fireEvent.keyDown(document.activeElement!, { key: 'Delete' });
    expect(onEmpty).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('button')).toBeNull();
  });
});

describe('in Code', () => {
  const show = () => render(
    <PrimnoxFluentProvider>
      <CodeComposer sessionId={null} value="look" onChange={() => {}} onSend={() => true} mode={'ask' as never} onMode={() => {}} placeholder="Ask" running={false} onStop={() => {}} onRewind={() => {}} />
    </PrimnoxFluentProvider>,
  );
  const pick = (f: File) => fireEvent.change(document.querySelector('input[type=file]')!, { target: { files: [f] } });

  it('an attached file is seen, and opens', async () => {
    vi.spyOn(api, 'upload').mockResolvedValue({ id: 'b', kind: 'text' } as never);
    show();
    pick(new File(['Call the plumber'], 'todo.txt'));
    expect(await screen.findByText('Call the plumber')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Open todo.txt' }));
    expect(await screen.findByRole('dialog')).toBeInTheDocument();
  });

  it('one that is refused says why', async () => {
    vi.spyOn(api, 'upload').mockRejectedValue(new Error('This file is empty, so there is nothing to attach.'));
    show();
    pick(new File([''], 'none.txt'));
    await waitFor(() => expect(screen.getByText(/none\.txt: This file is empty/)).toBeInTheDocument());
  });

  const sent = { id: 'a', name: 'shot.png', kind: 'image', bytes: 10, sent: true };
  const made = { id: 'm', name: 'report.pdf', kind: 'pdf', sent: false };
  it('a request keeps the files it was sent with, apart from those the reply made', () => {
    const live = foldCode(emptyCode(), { kind: 'turn.created', scope: 'conversation', sequence: 1, cursor: 1, ts: 1, turn_id: 't', conversation_id: 's', payload: { user_message: { text: 'look' }, assets: [sent] } } as never);
    expect(live.turns[0].sent).toEqual([sent]);
    const opened = mergeHistory(emptyCode(), [{ turn_id: 't', status: 'completed', user_message: { text: 'look' }, assets: [sent, made] }]);
    expect(opened.turns[0].sent).toEqual([sent]);
    expect(opened.turns[0].items).toEqual([{ k: 'files', files: [made] }]);
    expect(sessionMarkdown({ title: 'x' } as never, opened.turns as never)).toContain('Attached: `shot.png`');
  });
});
