import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api } from '../src/lib/crs';
import { AccountTab } from '../src/app/settings/AccountTab';
import { SETTINGS_TABS } from '../src/app/views/SettingsView';
import { makeAccount, pendingDevice, renderWithAccount, signedOut } from './account-helpers';

describe('AccountTab', () => {
  it('is the first settings tab', () => {
    expect(SETTINGS_TABS[0]).toBe('Account');
  });

  it('shows who is signed in', () => {
    renderWithAccount(<AccountTab />, makeAccount());
    expect(screen.getByText('Octo Cat')).toBeInTheDocument();
    expect(screen.getByText('@octo')).toBeInTheDocument();
  });

  it('signs out only after confirming, and hands the signed-out account back', async () => {
    const signout = vi.spyOn(api, 'signout').mockResolvedValue(signedOut());
    const { seen } = renderWithAccount(<AccountTab />, makeAccount());
    await userEvent.click(screen.getByRole('button', { name: 'Sign out' }));
    expect(signout).not.toHaveBeenCalled();
    expect(screen.getByText(/revoke it on GitHub/)).toBeInTheDocument();
    const dialog = screen.getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sign out' }));
    await waitFor(() => expect(signout).toHaveBeenCalledOnce());
    expect(seen.at(-1)?.state).toBe('signed_out');
  });

  it('a lapsed GitHub session is a banner, not a lockout, and signing in again happens in place', async () => {
    const start = vi.spyOn(api, 'signinStart').mockResolvedValue(makeAccount({ reauth_needed: true, device: pendingDevice() }));
    renderWithAccount(<AccountTab />, makeAccount({ reauth_needed: true }, { state: 'error', last_error: 'GitHub sign-in has expired.' }));
    expect(screen.getByText('GitHub signed Primnox out')).toBeInTheDocument();
    expect(screen.getByText('@octo')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Sign in again' }));
    expect(start).toHaveBeenCalledOnce();
    expect(await screen.findByText('WDJB-MJHT')).toBeInTheDocument();
  });

  it('warns when this computer cannot keep the sign-in', () => {
    renderWithAccount(<AccountTab />, makeAccount({ credentials_saved: false }));
    expect(screen.getByText("This computer couldn't save your GitHub sign-in")).toBeInTheDocument();
  });

  it('a different owner must be confirmed before backup continues', async () => {
    const confirm = vi.spyOn(api, 'backupConfirmOwner').mockResolvedValue(makeAccount({}, { state: 'off' }));
    renderWithAccount(<AccountTab />, makeAccount({}, { state: 'blocked_account_mismatch' }));
    await userEvent.click(screen.getByRole('button', { name: 'Back up to @octo' }));
    expect(confirm).toHaveBeenCalledOnce();
  });

  it('when backup is on: back up now, turn off, and where it lives', async () => {
    const run = vi.spyOn(api, 'backupRun').mockResolvedValue(
      makeAccount({}, { state: 'ready', repo_full_name: 'octo/primnox-data', last_pushed_at: '2026-09-21T13:00:00Z' }),
    );
    const off = vi.spyOn(api, 'backupDisable').mockResolvedValue(makeAccount({}, { state: 'off' }));
    renderWithAccount(
      <AccountTab />,
      makeAccount({}, { state: 'ready', repo_full_name: 'octo/primnox-data', last_pushed_at: '2026-09-21T12:00:00Z' }),
    );
    expect(screen.getByText('octo/primnox-data')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Back up now' }));
    expect(run).toHaveBeenCalledOnce();
    await userEvent.click(screen.getByRole('button', { name: 'Turn off backup' }));
    expect(off).toHaveBeenCalledOnce();
    expect(await screen.findByRole('button', { name: 'Turn on backup' })).toBeInTheDocument();
  });

  it('a failed backup says why', () => {
    renderWithAccount(<AccountTab />, makeAccount({}, { state: 'error', last_error: "Can't reach GitHub right now." }));
    expect(screen.getByText('Last backup failed')).toBeInTheDocument();
    expect(screen.getByText("Can't reach GitHub right now.")).toBeInTheDocument();
  });

  it('off because encryption was turned off says so', () => {
    renderWithAccount(
      <AccountTab />,
      makeAccount({}, { state: 'off', last_error: 'Encryption was turned off, so backup stopped.' }),
    );
    expect(screen.getByText('Encryption was turned off, so backup stopped.')).toBeInTheDocument();
  });
});

