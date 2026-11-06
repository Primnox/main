import { beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api } from '../src/lib/crs';
import { AccountTab } from '../src/app/settings/AccountTab';
import { SETTINGS_TABS } from '../src/app/views/SettingsView';
import { connected, makeAccount, pendingDevice, renderWithAccount, signedOut } from './account-helpers';

describe('AccountTab', () => {
  /* The tab reads the account again when it opens (hunt2 h25 tests that). Left
     unmocked, that read goes to the real 127.0.0.1:4109, and a backend running
     there replaces the fixture with whatever account it holds, mid-test. A read
     that never lands keeps every test on the account it set up. */
  beforeEach(() => {
    vi.spyOn(api, 'account').mockReturnValue(new Promise(() => {}));
  });

  it('is the first settings tab', () => {
    expect(SETTINGS_TABS[0]).toBe('Account');
  });

  it('shows the Primnox account and how it signs in', () => {
    renderWithAccount(<AccountTab />, makeAccount());
    expect(screen.getByText('Ada Lovelace')).toBeInTheDocument();
    expect(screen.getByText('ada@example.com')).toBeInTheDocument();
    expect(screen.getByText('Email')).toBeInTheDocument();
  });

  it('an account without a name shows its email once, not twice', () => {
    renderWithAccount(<AccountTab />, makeAccount({ user: { name: null, email: 'ada@example.com', avatar_url: null, provider: 'github' } }));
    expect(screen.getAllByText('ada@example.com')).toHaveLength(1);
    expect(screen.getByText('GitHub')).toBeInTheDocument();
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

  it('GitHub is a separate connection: connect it here without touching the account', async () => {
    const connect = vi.spyOn(api, 'githubConnect').mockResolvedValue(makeAccount({}, {}, { device: pendingDevice() }));
    renderWithAccount(<AccountTab />, makeAccount());
    expect(screen.getByText('Not connected.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Connect GitHub' }));
    expect(connect).toHaveBeenCalledOnce();
    expect(await screen.findByText('WDJB-MJHT')).toBeInTheDocument();
    expect(screen.getByText('Ada Lovelace')).toBeInTheDocument();
  });

  it('disconnecting GitHub asks first and keeps you signed in', async () => {
    const disconnect = vi.spyOn(api, 'githubDisconnect').mockResolvedValue(makeAccount());
    renderWithAccount(<AccountTab />, makeAccount({}, {}, connected));
    expect(screen.getByText('@octo')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Disconnect' }));
    const dialog = screen.getByRole('dialog');
    expect(within(dialog).getByText(/you stay signed in to Primnox/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Disconnect' }));
    await waitFor(() => expect(disconnect).toHaveBeenCalledOnce());
    expect(await screen.findByText('Not connected.')).toBeInTheDocument();
  });

  it('a lapsed GitHub connection is a banner, not a lockout', async () => {
    const connect = vi.spyOn(api, 'githubConnect').mockResolvedValue(
      makeAccount({}, {}, { ...connected, reauth_needed: true, device: pendingDevice() }),
    );
    renderWithAccount(
      <AccountTab />,
      makeAccount({}, { state: 'error', last_error: 'GitHub has disconnected Primnox.' }, { ...connected, reauth_needed: true }),
    );
    expect(screen.getByText('GitHub disconnected Primnox')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Back up now' })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Connect again' }));
    expect(connect).toHaveBeenCalledOnce();
    expect(await screen.findByText('WDJB-MJHT')).toBeInTheDocument();
  });

  it('warns when this computer cannot keep the GitHub connection', () => {
    renderWithAccount(<AccountTab />, makeAccount({}, {}, { ...connected, credentials_saved: false }));
    expect(screen.getByText("This computer couldn't save the GitHub connection")).toBeInTheDocument();
  });

  it('a different owner must be confirmed before backup continues', async () => {
    const confirm = vi.spyOn(api, 'backupConfirmOwner').mockResolvedValue(makeAccount({}, { state: 'off' }, connected));
    renderWithAccount(<AccountTab />, makeAccount({}, { state: 'blocked_account_mismatch' }, connected));
    await userEvent.click(screen.getByRole('button', { name: 'Back up for Ada Lovelace' }));
    expect(confirm).toHaveBeenCalledOnce();
  });

  it('when backup is on: back up now, turn off, and where it lives', async () => {
    const run = vi.spyOn(api, 'backupRun').mockResolvedValue(
      makeAccount({}, { state: 'ready', repo_full_name: 'octo/primnox-data', last_pushed_at: '2026-09-21T13:00:00Z' }, connected),
    );
    const off = vi.spyOn(api, 'backupDisable').mockResolvedValue(makeAccount({}, { state: 'off' }, connected));
    renderWithAccount(
      <AccountTab />,
      makeAccount({}, { state: 'ready', repo_full_name: 'octo/primnox-data', last_pushed_at: '2026-09-21T12:00:00Z' }, connected),
    );
    expect(screen.getByText('octo/primnox-data')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Back up now' }));
    expect(run).toHaveBeenCalledOnce();
    await userEvent.click(screen.getByRole('button', { name: 'Turn off backup' }));
    expect(off).toHaveBeenCalledOnce();
    expect(await screen.findByRole('button', { name: 'Turn on backup' })).toBeInTheDocument();
  });

  it('a failed backup says why', () => {
    renderWithAccount(<AccountTab />, makeAccount({}, { state: 'error', last_error: "Can't reach GitHub right now." }, connected));
    expect(screen.getByText('Last backup failed')).toBeInTheDocument();
    expect(screen.getByText("Can't reach GitHub right now.")).toBeInTheDocument();
  });

  it('off because encryption was turned off says so', () => {
    renderWithAccount(
      <AccountTab />,
      makeAccount({}, { state: 'off', last_error: 'Encryption was turned off, so backup stopped.' }, connected),
    );
    expect(screen.getByText('Encryption was turned off, so backup stopped.')).toBeInTheDocument();
  });

  /* ── the beta switches ──────────────────────────────────────────────── */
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
    // Mocked, not a bare spy: if this ever regresses, it must not reach a real backend with escrow on.
    const setBeta = vi.spyOn(api, 'setBeta').mockResolvedValue(makeAccount());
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

  it('with escrow off it says plainly that nobody can open the backup', () => {
    renderWithAccount(<AccountTab />, makeAccount());
    expect(screen.getByText(/nobody at Primnox can open your backup/)).toBeInTheDocument();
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
