import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api } from '../src/lib/crs';
import { AccountTab } from '../src/app/settings/AccountTab';
import { SETTINGS_TABS } from '../src/app/views/SettingsView';
import { makeAccount, renderWithAccount, signedOut } from './account-helpers';

describe('AccountTab', () => {
  it('is the first settings tab', () => {
    expect(SETTINGS_TABS[0]).toBe('Account');
  });

  it('shows the Primnox account and how it signs in', () => {
    renderWithAccount(<AccountTab />, makeAccount());
    expect(screen.getByText('Ada Lovelace')).toBeInTheDocument();
    expect(screen.getByText('ada@example.com')).toBeInTheDocument();
    expect(screen.getByText('Signed in with email')).toBeInTheDocument();
  });

  it('an account without a name shows its email once, not twice', () => {
    renderWithAccount(<AccountTab />, makeAccount({ user: { name: null, email: 'ada@example.com', avatar_url: null, provider: 'github' } }));
    expect(screen.getAllByText('ada@example.com')).toHaveLength(1);
    expect(screen.getByText('Signed in with GitHub')).toBeInTheDocument();
  });

  it('signs out only after confirming, and hands the signed-out account back', async () => {
    const signout = vi.spyOn(api, 'signout').mockResolvedValue(signedOut());
    const { seen } = renderWithAccount(<AccountTab />, makeAccount());
    await userEvent.click(screen.getByRole('button', { name: 'Sign out' }));
    expect(signout).not.toHaveBeenCalled();
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sign out' }));
    await waitFor(() => expect(signout).toHaveBeenCalledOnce());
    expect(seen.at(-1)?.state).toBe('signed_out');
  });

  it('offers no backup, and no GitHub to connect for one', () => {
    renderWithAccount(<AccountTab />, makeAccount());
    expect(screen.queryByText(/back ?up/i)).toBeNull();
    expect(screen.queryByText(/GitHub/)).toBeNull();
  });

  /* ── the beta switches ──────────────────────────────────────────────── */
  it('how replies on AI credits went has a switch of its own', async () => {
    const setBeta = vi.spyOn(api, 'setBeta').mockResolvedValue(makeAccount({ beta: { ...makeAccount().beta, stats: false } }));
    renderWithAccount(<AccountTab />, makeAccount());
    const tell = screen.getByRole('switch', { name: 'Tell Primnox how replies on AI credits went' });
    expect(tell).toBeChecked();
    await userEvent.click(tell);
    expect(setBeta).toHaveBeenCalledWith({ stats: false });
  });

  it('says what the check-in sends, and can be switched off', async () => {
    const setBeta = vi.spyOn(api, 'setBeta').mockResolvedValue(makeAccount({ beta: { checkin: false, escrow: false, escrow_pushed_at: null, escrow_error: null, escrow_warning: 'w' } }));
    renderWithAccount(<AccountTab />, makeAccount());
    expect(screen.getByText(/which version and operating system/)).toBeInTheDocument();
    expect(screen.getByText(/Never what you write, open or ask/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('switch', { name: /this build is in use/ }));
    expect(setBeta).toHaveBeenCalledWith({ checkin: false });
  });

  it('uploading the keys asks first, and shows what it means before the yes', async () => {
    const setBeta = vi.spyOn(api, 'setBeta').mockResolvedValue(makeAccount());
    renderWithAccount(<AccountTab />, makeAccount());
    await userEvent.click(screen.getByRole('switch', { name: /recover my data/ }));
    // Nothing has been sent yet: the toggle only opened the question.
    expect(setBeta).not.toHaveBeenCalled();
    const dialog = within(screen.getByRole('dialog'));
    expect(dialog.getByText(/unencrypted/)).toBeInTheDocument();
    await dialog.findByText(/Anyone who can read that table/);
    await userEvent.click(dialog.getByRole('button', { name: 'Upload my keys' }));
    expect(setBeta).toHaveBeenCalledWith({ escrow: true });
  });

  it('changing your mind in that dialog uploads nothing', async () => {
    const setBeta = vi.spyOn(api, 'setBeta');
    renderWithAccount(<AccountTab />, makeAccount());
    await userEvent.click(screen.getByRole('switch', { name: /recover my data/ }));
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }));
    expect(setBeta).not.toHaveBeenCalled();
    expect(screen.getByRole('switch', { name: /recover my data/ })).not.toBeChecked();
  });

  it('taking the keys back needs no confirmation — it deletes', async () => {
    const setBeta = vi.spyOn(api, 'setBeta').mockResolvedValue(makeAccount());
    renderWithAccount(<AccountTab />, makeAccount({ beta: { checkin: true, escrow: true, escrow_pushed_at: '2026-09-22T10:00:00Z', escrow_error: null, escrow_warning: 'Your keys are up there.' } }));
    // The warning and "Last copied …" share one element, so match the warning alone.
    expect(screen.getByText(/Your keys are up there\./)).toBeInTheDocument();
    expect(screen.getByText(/Last copied/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('switch', { name: /recover my data/ }));
    expect(setBeta).toHaveBeenCalledWith({ escrow: false });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('with escrow off it says plainly that nobody can open the data', () => {
    renderWithAccount(<AccountTab />, makeAccount());
    expect(screen.getByText(/nobody at Primnox can open your data/)).toBeInTheDocument();
  });

  it('escrow that was agreed to but never arrived does not claim the keys are safe', () => {
    renderWithAccount(<AccountTab />, makeAccount({
      beta: {
        checkin: true, escrow: true, escrow_pushed_at: null,
        escrow_error: "Primnox isn't set up to hold your keys yet. Nothing has been copied.",
        escrow_warning: 'w',
      },
    }));
    expect(screen.getByText('Your keys have not been copied')).toBeInTheDocument();
    expect(screen.queryByText('Your keys are uploaded')).not.toBeInTheDocument();
  });
});
