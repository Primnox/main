/* A picture larger than the preview opens fitted and toggles to full size. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { FilePreviewDialog } from '../src/app/FilePreviewDialog';

afterEach(() => vi.restoreAllMocks());

function size(img: HTMLImageElement, natural: [number, number], shown: [number, number]) {
  Object.defineProperty(img, 'naturalWidth', { value: natural[0], configurable: true });
  Object.defineProperty(img, 'naturalHeight', { value: natural[1], configurable: true });
  Object.defineProperty(img, 'clientWidth', { value: shown[0], configurable: true });
  Object.defineProperty(img, 'clientHeight', { value: shown[1], configurable: true });
  fireEvent.load(img);
}

async function open() {
  vi.spyOn(api, 'preview').mockResolvedValue({ kind: 'image' } as never);
  vi.spyOn(api, 'assetVersions').mockResolvedValue({ versions: [] } as never);
  render(<PrimnoxFluentProvider><FilePreviewDialog target={{ id: 'a1', name: 'big.png' }} onClose={() => {}} /></PrimnoxFluentProvider>);
  return (await screen.findByAltText('big.png')) as HTMLImageElement;
}

describe('picture zoom', () => {
  it('offers full size for a picture larger than the window, and fits it again', async () => {
    size(await open(), [2400, 1600], [858, 572]);
    fireEvent.click(await screen.findByRole('button', { name: 'Show the picture at full size' }));
    const back = await screen.findByRole('button', { name: 'Fit the picture to the window' });
    expect(back).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(back);
    expect(await screen.findByRole('button', { name: 'Show the picture at full size' })).toBeInTheDocument();
  });

  it('offers nothing for a picture that already fits', async () => {
    size(await open(), [400, 300], [400, 300]);
    expect(screen.queryByRole('button', { name: /full size/ })).toBeNull();
  });
});
