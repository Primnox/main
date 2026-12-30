import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PartRow, partLine } from '../src/app/settings/PartRow';
import { api, type PartState } from '../src/lib/crs';

/* The optional downloads: what is said about each, and that one can change one's mind. */
const at = (status: PartState['status'], came = 0): PartState => ({ status, came, bytes: 377_000_000 });
const both = (mirror: PartState) => ({ mirror, memory: at('ready') });

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('an optional download', () => {
  it('without the model it says plainly that names go out', () => {
    expect(partLine('mirror', at('declined'))).toMatch(/Names and addresses go to cloud models as you write them/);
  });
  it('says how far a download is, and that messages wait', () => {
    expect(partLine('mirror', at('loading', 120_000_000))).toBe(
      'Downloaded 120 MB of 377 MB. Messages to cloud models wait until it is ready.');
  });
  it('can be fetched after all', async () => {
    vi.spyOn(api, 'parts').mockResolvedValueOnce(both(at('declined'))).mockResolvedValue(both(at('ready')));
    const choose = vi.spyOn(api, 'choosePart').mockResolvedValue(both(at('loading')));
    render(<PartRow part="mirror" />);
    fireEvent.click(await screen.findByRole('button', { name: 'Download' }));
    await waitFor(() => expect(choose).toHaveBeenCalledWith('mirror', true));
    await screen.findByText('Ready');
  });
  it('after a failure it offers both: again, or without', async () => {
    vi.spyOn(api, 'parts').mockResolvedValue(both(at('failed')));
    const choose = vi.spyOn(api, 'choosePart').mockResolvedValue(both(at('declined')));
    render(<PartRow part="mirror" />);
    await screen.findByRole('button', { name: 'Try again' });
    fireEvent.click(screen.getByRole('button', { name: 'Continue without it' }));
    await waitFor(() => expect(choose).toHaveBeenCalledWith('mirror', false));
  });
});
