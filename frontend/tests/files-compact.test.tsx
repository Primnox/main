/* In a phone-width column the Files table drops Kind and Added, so the name,
 * size and the download and delete buttons stay on screen. Before, the table
 * ran off the right edge and took those buttons with it. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { LibraryView } from '../src/app/views/LibraryView';
import { api } from '../src/lib/crs';

const asset = { id: 'f1', original_name: 'big.png', kind: 'image', bytes: 18000, created_at: Date.now(), source: 'upload' };

const at = (width: number) => {
  vi.spyOn(api, 'assets').mockResolvedValue({ assets: [asset] } as never);
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width } as DOMRect);
  render(<PrimnoxFluentProvider><LibraryView /></PrimnoxFluentProvider>);
};
const shown = (name: string) => {
  const cell = screen.getByText(name).closest('[role="columnheader"]')!;
  return getComputedStyle(cell).display !== 'none';
};

afterEach(() => vi.restoreAllMocks());

describe('Files table width', () => {
  it('shows every column when there is room', async () => {
    at(1000);
    await screen.findByText('big.png');
    expect([shown('Kind'), shown('Size'), shown('Added')]).toEqual([true, true, true]);
  });

  it('drops Kind and Added in a narrow column, keeping the buttons', async () => {
    at(420);
    await screen.findByText('big.png');
    expect([shown('Kind'), shown('Size'), shown('Added')]).toEqual([false, true, false]);
    expect(screen.getByRole('button', { name: 'Delete' })).toBeTruthy();
  });
});
