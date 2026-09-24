import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { AccountGate } from '../src/app/account/AccountGate';
import { connected, githubPending, makeAccount, signedOut } from './account-helpers';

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

  it('signed in: straight into the app, no backup offer on an ordinary launch', async () => {
    vi.spyOn(api, 'account').mockResolvedValue(makeAccount());
    renderGate();
    expect(await screen.findByText('the app')).toBeInTheDocument();
    expect(screen.queryByText('Keep an encrypted backup on GitHub?')).not.toBeInTheDocument();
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

  it('right after signing in, backup is offered once; "Not now" opens the app', async () => {
    vi.spyOn(api, 'account').mockResolvedValue(signedOut());
    vi.spyOn(api, 'signinPassword').mockResolvedValue(makeAccount());
    renderGate();
    await signIn();
    expect(await screen.findByText('Keep an encrypted backup on GitHub?')).toBeInTheDocument();
    expect(screen.queryByText('the app')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Not now' }));
    expect(await screen.findByText('the app')).toBeInTheDocument();
  });

  it('a GitHub browser sign-in polls and lets the app in when it lands', async () => {
    const account = vi
      .spyOn(api, 'account')
      .mockResolvedValueOnce(signedOut(githubPending()))
      .mockResolvedValue(makeAccount({}, { state: 'ready' }, connected));
    renderGate();
    expect(await screen.findByText('Finish signing in with GitHub in your browser…')).toBeInTheDocument();
    // Backup already on (the same account on a reinstall): no offer, straight in.
    expect(await screen.findByText('the app', {}, { timeout: 5000 })).toBeInTheDocument();
    expect(account.mock.calls.length).toBeGreaterThanOrEqual(2);
  });
});
