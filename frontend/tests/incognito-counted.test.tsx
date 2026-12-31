import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { CountedSwitch, IncognitoCounted } from '../src/app/IncognitoCounted';
import { api } from '../src/lib/crs';

/* Incognito keeps nothing. What is counted of it is said where the chat begins, with the way to stop it beside it (2026-12-31). */
afterEach(() => vi.restoreAllMocks());
const show = (node: React.ReactNode, stored: Record<string, unknown> = {}) => {
  vi.spyOn(api, 'settings').mockResolvedValue({ stored } as never);
  const write = vi.spyOn(api, 'writeSettings').mockResolvedValue({ stored: {}, rejected: {} } as never);
  render(<PrimnoxFluentProvider>{node}</PrimnoxFluentProvider>);
  return write;
};

describe('the line in an incognito chat', () => {
  it('says what is counted, and one press stops it', async () => {
    const write = show(<IncognitoCounted />);
    expect(await screen.findByText(/only counts that a reply came.*No words, and not whose it was/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Don’t count mine' }));
    expect(write).toHaveBeenCalledWith({ 'privacy.count_incognito': 'off' });
    expect(screen.getByText(/Your incognito replies aren’t counted/)).toBeInTheDocument();
  });

  it('says that it is off to who switched it off', async () => {
    const write = show(<IncognitoCounted />, { 'privacy.count_incognito': 'off' });
    await userEvent.click(await screen.findByRole('button', { name: 'Count them again' }));
    expect(write).toHaveBeenCalledWith({ 'privacy.count_incognito': 'on' });
  });

  it('goes back to what it was when it couldn’t be saved', async () => {
    const write = show(<IncognitoCounted />);
    write.mockRejectedValue(new Error('The disk is full.'));
    await userEvent.click(await screen.findByRole('button', { name: 'Don’t count mine' }));
    expect(await screen.findByRole('button', { name: 'Don’t count mine' })).toBeInTheDocument();
  });
});

it('is a switch in Settings too', async () => {
  const write = show(<CountedSwitch />);
  const at = await screen.findByRole('switch', { name: 'Count incognito replies' });
  await vi.waitFor(() => expect(at).toBeEnabled());
  await userEvent.click(at);
  expect(write).toHaveBeenCalledWith({ 'privacy.count_incognito': 'off' });
});
