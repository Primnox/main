import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ApiError, api } from '../src/lib/crs';
import { SignInScreen } from '../src/app/account/SignInScreen';
import { pendingDevice, renderWithAccount, signedOut } from './account-helpers';

describe('SignInScreen', () => {
  it('starts the device flow and shows the code with a way to open GitHub', async () => {
    const start = vi.spyOn(api, 'signinStart').mockResolvedValue(signedOut(pendingDevice()));
    const open = vi.spyOn(api, 'signinOpen').mockResolvedValue(signedOut(pendingDevice()));
    renderWithAccount(<SignInScreen />, signedOut());

    await userEvent.click(screen.getByRole('button', { name: 'Sign in with GitHub' }));
    expect(start).toHaveBeenCalledOnce();
    expect(await screen.findByText('WDJB-MJHT')).toBeInTheDocument();
    expect(screen.getByText('Waiting for you to approve on GitHub…')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Open GitHub' }));
    expect(open).toHaveBeenCalledOnce();
  });

  it('copies the code', async () => {
    renderWithAccount(<SignInScreen />, signedOut(pendingDevice()));
    await userEvent.click(screen.getByRole('button', { name: 'Copy code' }));
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith('WDJB-MJHT');
  });

  it.each([
    ['expired', 'That code expired before it was approved.', 'Get a new code'],
    ['denied', 'You cancelled on GitHub.', 'Try again'],
    ['disabled', /setup problem on Primnox's side/, 'Try again'],
  ] as const)('explains a %s code and offers the way forward', async (status, text, action) => {
    renderWithAccount(<SignInScreen />, signedOut(pendingDevice(status)));
    expect(screen.getByText(text)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: action })).toBeInTheDocument();
    expect(screen.queryByText('WDJB-MJHT')).not.toBeInTheDocument();
  });

  it('says plainly when GitHub cannot be reached', async () => {
    vi.spyOn(api, 'signinStart').mockRejectedValue(new ApiError('Cannot reach GitHub.', 502, 'github_unreachable'));
    renderWithAccount(<SignInScreen />, signedOut());
    await userEvent.click(screen.getByRole('button', { name: 'Sign in with GitHub' }));
    expect(await screen.findByText(/Primnox needs the internet once/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });

  it('cancel goes back to the start', async () => {
    vi.spyOn(api, 'signinCancel').mockResolvedValue(signedOut());
    renderWithAccount(<SignInScreen />, signedOut(pendingDevice()));
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Sign in with GitHub' })).toBeInTheDocument());
  });
});
