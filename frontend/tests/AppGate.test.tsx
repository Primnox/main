import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { AccountGate } from '../src/app/account/AccountGate';
import { githubPending, makeAccount, signedOut } from './account-helpers';

const renderGate = () =>
  render(
    <PrimnoxFluentProvider>
      <AccountGate>
        <div>the app</div>
      </AccountGate>
    </PrimnoxFluentProvider>,
  );

const signIn = async () => {
  await userEvent.type(await screen.findByLabelText(/Email/), 'ada@example.com');
  await userEvent.type(screen.getByLabelText(/Password/), 'hunter2');
  await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
};

describe('AccountGate', () => {
  it('signed out: the sign-in screen, and nothing of the app behind it', async () => {
    vi.spyOn(api, 'account').mockResolvedValue(signedOut());
    renderGate();
    expect(await screen.findByRole('button', { name: 'Continue with GitHub' })).toBeInTheDocument();
    expect(screen.queryByText('the app')).not.toBeInTheDocument();
  });

  it('signed in: straight into the app', async () => {
    vi.spyOn(api, 'account').mockResolvedValue(makeAccount());
    renderGate();
    expect(await screen.findByText('the app')).toBeInTheDocument();
    expect(screen.queryByText(/backup/i)).not.toBeInTheDocument();
  });

  it('a backend still starting is a spinner, never the sign-in screen', async () => {
    const account = vi
      .spyOn(api, 'account')
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValue(makeAccount());
    renderGate();
    expect(screen.getByText('Starting Primnox…')).toBeInTheDocument();
    expect(screen.queryByLabelText(/Password/)).not.toBeInTheDocument();
    expect(await screen.findByText('the app', {}, { timeout: 3000 })).toBeInTheDocument();
    expect(account).toHaveBeenCalledTimes(3);
  });

  it('right after signing in, the app opens: nothing is asked in between', async () => {
    vi.spyOn(api, 'account').mockResolvedValue(signedOut());
    vi.spyOn(api, 'signinPassword').mockResolvedValue(makeAccount());
    renderGate();
    await signIn();
    expect(await screen.findByText('the app')).toBeInTheDocument();
  });

  it('who had a backup on GitHub is told once that it ended, and where the copy is', async () => {
    const had = makeAccount({
      former_backup: { repo_full_name: 'octo/primnox-data', repo_url: 'https://github.com/octo/primnox-data/tree/backup/d', last_pushed_at: '2026-12-29T12:00:00Z' },
    });
    vi.spyOn(api, 'account').mockResolvedValue(had);
    const open = vi.spyOn(api, 'openFormerBackup').mockResolvedValue(had);
    const dismiss = vi.spyOn(api, 'dismissFormerBackup').mockRejectedValueOnce(new TypeError('Failed to fetch')).mockResolvedValue(makeAccount());
    renderGate();
    expect(await screen.findByRole('heading', { name: 'Backup to GitHub has ended' })).toBeInTheDocument();
    expect(screen.queryByText('the app')).not.toBeInTheDocument();
    expect(screen.getByText(/December 29, 2026.*octo\/primnox-data/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'See the copy' }));
    await userEvent.click(screen.getByRole('button', { name: 'Take away Primnox’s access' }));
    expect(open.mock.calls).toEqual([['repo'], ['revoke']]);
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(await screen.findByText(/isn.t responding/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(await screen.findByText('the app')).toBeInTheDocument();
    expect(dismiss).toHaveBeenCalledTimes(2);
  });

  it('a GitHub browser sign-in polls and lets the app in when it lands', async () => {
    const account = vi
      .spyOn(api, 'account')
      .mockResolvedValueOnce(signedOut(githubPending()))
      .mockResolvedValue(makeAccount());
    renderGate();
    expect(await screen.findByText('Finish signing in with GitHub in your browser…')).toBeInTheDocument();
    expect(await screen.findByText('the app', {}, { timeout: 5000 })).toBeInTheDocument();
    expect(account.mock.calls.length).toBeGreaterThanOrEqual(2);
  });
});
