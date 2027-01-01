import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { MadePictures } from '../src/app/MadePictures';
import { SentFiles } from '../src/app/SentFiles';

/* A screenshot in a chat can be seen: in a reply it was a link with its name, under your message a strip out of its middle (2027-01-01). */
const show = (what: React.ReactNode) => render(<PrimnoxFluentProvider>{what}</PrimnoxFluentProvider>);

describe('pictures in a chat', () => {
  it('one a reply made stands there as itself, and opens', async () => {
    const open = vi.fn();
    const { container } = show(<MadePictures files={[{ id: 'a1', name: 'Notepad.png' }]} onOpen={open} />);
    expect(container.querySelector('img')!.getAttribute('src')).toContain('a1');
    await userEvent.click(screen.getByRole('button', { name: 'Open Notepad.png' }));
    expect(open).toHaveBeenCalledWith('a1', 'Notepad.png');
  });
  it('one that can’t be drawn is its name, which still opens it', () => {
    const { container } = show(<MadePictures files={[{ id: 'a1', name: 'gone.png' }, { id: 'a2', name: 'here.png' }]} onOpen={vi.fn()} />);
    fireEvent.error(container.querySelector('img')!);
    expect(screen.getByText('gone.png')).toBeInTheDocument();
    expect(container.querySelectorAll('img')).toHaveLength(1);
  });
  it('nothing made, nothing shown', () => {
    show(<MadePictures files={[]} onOpen={vi.fn()} />);
    expect(screen.queryByRole('group')).toBeNull();
  });
  it('one you sent is a picture too, and a PDF beside it a tile', () => {
    show(<SentFiles files={[{ id: 'p', name: 'image.png', kind: 'image' }, { id: 'd', name: 'plan.pdf', kind: 'pdf' }]} onOpen={vi.fn()} />);
    expect(screen.getByRole('button', { name: 'Open image.png' }).querySelector('img')).not.toBeNull();
    expect(screen.getByRole('button', { name: 'Open plan.pdf' })).toBeInTheDocument();
  });
  /* jsdom lays nothing out: this is how it is written. */
  it('neither is cut', () => {
    for (const f of ['MadePictures.tsx', 'SentFiles.tsx']) {
      const src = readFileSync(resolve(__dirname, '../src/app', f), 'utf8');
      expect(src).not.toMatch(/objectFit: 'cover'/);
      expect(src).toMatch(/width: 'auto', height: 'auto'/);
    }
  });
});
