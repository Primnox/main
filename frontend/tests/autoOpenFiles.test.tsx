/* A file a running reply makes opens beside the chat by itself, as Claude's
   artifacts do; files from history, or ones already shown, stay closed. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { FilePreviewDialog } from '../src/app/FilePreviewDialog';
import { newFilesToOpen } from '../src/lib/autoOpenFiles';

afterEach(() => vi.restoreAllMocks());

const turn = (status: string, extra: object = {}) => ({ status, assets: [], executions: [], ...extra });
const run = (...files: { asset_id: string | null; name: string }[]) => ({ artifacts: files });

describe('which new files open by themselves', () => {
  it('a file from a sandbox run in the running turn opens', () => {
    const turns = [turn('running', { executions: [run({ asset_id: 'd1', name: 'deck.pptx' })] })];
    expect(newFilesToOpen(turns, new Set())).toEqual([{ id: 'd1', name: 'deck.pptx' }]);
  });

  it('a file the running turn saved (asset.ready) opens too', () => {
    const turns = [turn('streaming', { assets: [{ id: 'r1', name: 'report.pdf', kind: 'pdf' }] })];
    expect(newFilesToOpen(turns, new Set())).toEqual([{ id: 'r1', name: 'report.pdf' }]);
  });

  it('raw tool output (search results, run logs) never opens by itself', () => {
    const turns = [turn('running', {
      assets: [
        { id: 's1', name: 'web_search-output.txt', kind: 'text' },
        { id: 'f1', name: 'fetch_url-output.txt', kind: 'text' },
        { id: 'd1', name: 'deck.pptx', kind: 'pptx' },
      ],
      executions: [run({ asset_id: 'n1', name: 'node-output.txt' })],
    })];
    expect(newFilesToOpen(turns, new Set())).toEqual([{ id: 'd1', name: 'deck.pptx' }]);
  });

  it('files from finished turns never open by themselves', () => {
    const turns = [turn('completed', { executions: [run({ asset_id: 'old', name: 'old.pptx' })] })];
    expect(newFilesToOpen(turns, new Set())).toEqual([]);
  });

  it('a file already shown once is not opened again, and run files without a stored copy are skipped', () => {
    const turns = [turn('running', { executions: [run({ asset_id: 'd1', name: 'deck.pptx' }, { asset_id: null, name: 'tmp.txt' })] })];
    expect(newFilesToOpen(turns, new Set(['d1']))).toEqual([]);
  });

  it('the same file seen as an asset and as a run file counts once', () => {
    const turns = [turn('running', {
      assets: [{ id: 'd1', name: 'deck.pptx', kind: 'slides' }],
      executions: [run({ asset_id: 'd1', name: 'deck.pptx' })],
    })];
    expect(newFilesToOpen(turns, new Set())).toEqual([{ id: 'd1', name: 'deck.pptx' }]);
  });
});

describe('the docked preview', () => {
  it('shows the file beside the chat, not as a dialog over it, and closes', async () => {
    vi.spyOn(api, 'preview').mockResolvedValue({ kind: 'slides', slides: [{ index: 1, shapes: [{ type: 'text', title: true, text: 'Coffee Market' }] }] } as never);
    vi.spyOn(api, 'assetVersions').mockResolvedValue({ versions: [] } as never);
    const onClose = vi.fn();
    render(
      <PrimnoxFluentProvider>
        <FilePreviewDialog target={{ id: 'd1', name: 'deck.pptx' }} onClose={onClose} docked />
      </PrimnoxFluentProvider>,
    );
    expect(await screen.findByText('Coffee Market')).toBeTruthy();
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByRole('complementary', { name: /deck\.pptx/ })).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(onClose).toHaveBeenCalled();
  });
});
