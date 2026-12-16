/* ←/→ move through a conversation's files in the viewer (tracker 1.17). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { FilePreviewDialog, type PreviewTarget } from '../src/app/FilePreviewDialog';

afterEach(() => vi.restoreAllMocks());

const files = [
  { id: 'a', name: 'one.png' },
  { id: 'b', name: 'two.png' },
  { id: 'a', name: 'one.png' },          // the same file shown twice in a chat
  { id: 'c', name: 'three.csv' },
];

function Viewer({ start, list = files }: { start: PreviewTarget; list?: PreviewTarget[] }) {
  const [t, setT] = useState<PreviewTarget | null>(start);
  return <FilePreviewDialog target={t} onClose={() => setT(null)} siblings={list} onNavigate={setT} />;
}

function open(start: PreviewTarget, list?: PreviewTarget[], kind = 'image') {
  vi.spyOn(api, 'preview').mockResolvedValue({ kind } as never);
  vi.spyOn(api, 'assetVersions').mockResolvedValue({ versions: [] } as never);
  render(<PrimnoxFluentProvider><Viewer start={start} list={list} /></PrimnoxFluentProvider>);
}
const press = (key: string, extra: object = {}) => fireEvent.keyDown(screen.getByRole('dialog'), { key, ...extra });

describe('moving through files in the viewer', () => {
  it('→ and ← move, the count says where you are, and duplicates count once', async () => {
    open(files[0]);
    expect(await screen.findByText('1 of 3')).toBeTruthy();
    press('ArrowRight');
    expect(await screen.findByText('2 of 3')).toBeTruthy();
    expect(screen.getByText('two.png')).toBeTruthy();
    press('ArrowLeft');
    expect(await screen.findByText('1 of 3')).toBeTruthy();
  });

  it('stops at the ends instead of wrapping, and the buttons say so', async () => {
    open(files[0]);
    await screen.findByText('1 of 3');
    expect(screen.getByRole('button', { name: 'Previous file' })).toHaveAttribute('aria-disabled', 'true');
    press('ArrowLeft');
    expect(screen.getByText('1 of 3')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Next file' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Next file' }));
    expect(await screen.findByText('3 of 3')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Next file' })).toHaveAttribute('aria-disabled', 'true');
  });

  it('a modified arrow is not navigation', async () => {
    open(files[0]);
    await screen.findByText('1 of 3');
    for (const mod of ['altKey', 'ctrlKey', 'metaKey', 'shiftKey']) press('ArrowRight', { [mod]: true });
    expect(screen.getByText('1 of 3')).toBeTruthy();
  });

  it('a single file, a file not in the list, or no list: no controls', async () => {
    open(files[0], [files[0]]);
    await screen.findByText('one.png');
    expect(screen.queryByRole('button', { name: 'Next file' })).toBeNull();
  });

  it('a file opened from elsewhere gets no controls', async () => {
    open({ id: 'zzz', name: 'other.png' });
    await screen.findByText('other.png');
    expect(screen.queryByText(/of 3/)).toBeNull();
  });

  it('a picture at full size keeps the arrows for itself', async () => {
    open(files[0]);
    const img = (await screen.findByAltText('one.png')) as HTMLImageElement;
    for (const [k, v] of Object.entries({ naturalWidth: 3000, naturalHeight: 2000, clientWidth: 800, clientHeight: 500 }))
      Object.defineProperty(img, k, { value: v, configurable: true });
    fireEvent.load(img);
    fireEvent.click(await screen.findByRole('button', { name: 'Show the picture at full size' }));
    press('ArrowRight');
    expect(screen.getByText('1 of 3')).toBeTruthy();
  });
});
