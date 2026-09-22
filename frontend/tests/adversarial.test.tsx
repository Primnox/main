/* Adversarial probes for the sign-in UI — each states the behaviour that must
 * hold and was written to break the screen, not to confirm it. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { ApiError, api, type Account } from '../src/lib/crs';
import { AccountGate } from '../src/app/account/AccountGate';
import { BackupSetup } from '../src/app/account/BackupSetup';
import { SignInScreen } from '../src/app/account/SignInScreen';
import { DeviceCodePanel } from '../src/app/account/DeviceCodePanel';
import { connected, githubPending, makeAccount, pendingDevice, renderWithAccount, signedOut } from './account-helpers';

const gate = () =>
  render(
    <PrimnoxFluentProvider>
      <AccountGate>
        <div>the app</div>
      </AccountGate>
    </PrimnoxFluentProvider>,
  );

afterEach(() => {
  vi.useRealTimers();
});

describe('the gate under failure', () => {
  it('a backend that answers with an error explains itself instead of spinning forever', async () => {
    vi.spyOn(api, 'account').mockRejectedValue(
      new ApiError('account.json was written by a newer Primnox — update the app.', 500, 'account_file_newer'),
    );
    gate();
    expect(await screen.findByText(/newer Primnox/, {}, { timeout: 4000 })).toBeInTheDocument();
  });

  it('a backend that never comes up says so after a while, instead of "Starting Primnox…" forever', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.spyOn(api, 'account').mockRejectedValue(new TypeError('Failed to fetch'));
    gate();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });
    expect(screen.getAllByText(/isn.t responding|couldn.t start|not responding/i).length).toBeGreaterThan(0);
  });

  it('a poll that lands after Cancel does not bring the cancelled sign-in back', async () => {
    let resolvePoll!: (a: Account) => void;
    const account = vi
      .spyOn(api, 'account')
      .mockResolvedValueOnce(signedOut(githubPending()))
      .mockImplementationOnce(() => new Promise((r) => (resolvePoll = r)))
      .mockResolvedValue(signedOut());
    vi.spyOn(api, 'signinCancel').mockResolvedValue(signedOut());
    gate();
    await screen.findByText('Finish signing in with GitHub in your browser…');
    await waitFor(() => expect(account).toHaveBeenCalledTimes(2), { timeout: 4000 });  // a poll is in flight
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await screen.findByRole('button', { name: 'Continue with GitHub' });
    await act(async () => resolvePoll(signedOut(githubPending())));       // the stale poll lands
    expect(screen.queryByText('Finish signing in with GitHub in your browser…')).not.toBeInTheDocument();
  });

  it('the first-run backup screen always has a way into the app, even while it is working', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: true, locked: false });
    vi.spyOn(api, 'backupEnable').mockReturnValue(new Promise(() => {}));   // GitHub never answers
    renderWithAccount(<BackupSetup variant="first-run" onClose={() => {}} />, makeAccount({}, {}, connected));
    await userEvent.click(screen.getByRole('button', { name: 'Turn on backup' }));
    expect(await screen.findByText('Setting up your backup…')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Not now|Skip|Continue to Primnox|Cancel/ })).toBeInTheDocument();
  });
});

describe('error words a person can use', () => {
  it('a dead backend during sign-in is not shown as "Failed to fetch"', async () => {
    vi.spyOn(api, 'signinPassword').mockRejectedValue(new TypeError('Failed to fetch'));
    renderWithAccount(<SignInScreen />, signedOut());
    await userEvent.type(screen.getByLabelText(/Email/), 'ada@example.com');
    await userEvent.type(screen.getByLabelText(/Password/), 'hunter2');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    await waitFor(() => expect(screen.queryByText('Signing in…')).not.toBeInTheDocument());
    expect(screen.queryByText('Failed to fetch')).not.toBeInTheDocument();
  });

  it('a dead backend while connecting GitHub is not shown as "Failed to fetch"', async () => {
    vi.spyOn(api, 'githubOpen').mockRejectedValue(new TypeError('Failed to fetch'));
    renderWithAccount(<DeviceCodePanel account={makeAccount({}, {}, { device: pendingDevice() })} onChange={() => {}} />,
      makeAccount());
    await userEvent.click(screen.getByRole('button', { name: 'Open GitHub' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Open GitHub' })).toBeInTheDocument());
    expect(screen.queryByText('Failed to fetch')).not.toBeInTheDocument();
  });

  it('a request FastAPI rejected is not shown as "422 Unprocessable Entity"', async () => {
    vi.spyOn(api, 'signinPassword').mockRejectedValue(new ApiError('422 Unprocessable Entity', 422, null));
    renderWithAccount(<SignInScreen />, signedOut());
    await userEvent.type(screen.getByLabelText(/Email/), 'ada@example.com');
    await userEvent.type(screen.getByLabelText(/Password/), 'hunter2');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    await waitFor(() => expect(screen.queryByText('Signing in…')).not.toBeInTheDocument());
    expect(screen.queryByText(/Unprocessable Entity/)).not.toBeInTheDocument();
  });
});

describe('the form', () => {
  it('errors are announced to screen readers', async () => {
    /* Fluent's MessageBar has role="group" and announces through
       useAnnounce(), which writes into a live region AriaLiveAnnouncer owns —
       a div on document.body, not an ancestor of the message. So the thing to
       assert is that the region exists at all: without the announcer in the
       provider, useAnnounce() is a no-op and every error in the app is silent.
       (Its text can't be asserted here: the announcer writes with innerText,
       which jsdom does not implement.) */
    vi.spyOn(api, 'signinPassword').mockRejectedValue(new ApiError("That email and password don't match an account.", 401, 'invalid_credentials'));
    renderWithAccount(<SignInScreen />, signedOut());
    await userEvent.type(screen.getByLabelText(/Email/), 'ada@example.com');
    await userEvent.type(screen.getByLabelText(/Password/), 'hunter2');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    await screen.findByText("That email and password don't match an account.");
    expect(document.querySelector('[aria-live="assertive"], [aria-live="polite"]')).not.toBeNull();
  });

  it('the email field is focused when the screen opens', () => {
    renderWithAccount(<SignInScreen />, signedOut());
    expect(screen.getByLabelText(/Email/)).toHaveFocus();
  });

  it('password managers can find the fields', () => {
    renderWithAccount(<SignInScreen />, signedOut());
    expect(screen.getByLabelText(/Email/)).toHaveAttribute('name', 'email');
    expect(screen.getByLabelText(/Password/)).toHaveAttribute('name', 'password');
  });

  it('switching between sign in and create account is locked while a request is in flight', async () => {
    vi.spyOn(api, 'signinPassword').mockReturnValue(new Promise(() => {}));
    renderWithAccount(<SignInScreen />, signedOut());
    await userEvent.type(screen.getByLabelText(/Email/), 'ada@example.com');
    await userEvent.type(screen.getByLabelText(/Password/), 'hunter2');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(screen.getByRole('button', { name: 'Create an account' })).toBeDisabled();
  });

  it('a stale failed browser sign-in is not shown again once the person switches to password', async () => {
    renderWithAccount(<SignInScreen />, signedOut({ method: 'github', status: 'failed', error: 'You cancelled on GitHub.' }));
    await userEvent.type(screen.getByLabelText(/Email/), 'a');
    expect(screen.queryByText('You cancelled on GitHub.')).not.toBeInTheDocument();
  });
});

describe('backup setup', () => {
  it('encryption is not switched on before the person has confirmed they wrote the words down', async () => {
    const phrase = 'able baby cable dance eagle fabric gadget habit ice jacket kangaroo label';
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: false, locked: false });
    vi.spyOn(api, 'newVaultPhrase').mockResolvedValue({ mnemonic: phrase });
    const setup = vi.spyOn(api, 'setupVault').mockResolvedValue({ mnemonic: phrase });
    const { unmount } = renderWithAccount(<BackupSetup variant="settings" onClose={() => {}} />, makeAccount({}, {}, connected));
    await screen.findByText('First, your 12 words');
    unmount();                                         // they click away to another settings tab
    // Encryption is now on with words nobody confirmed and nothing can show again.
    expect(setup).not.toHaveBeenCalled();
  });
});

describe('when the outside world does not cooperate', () => {
  it('the GitHub code screen says where to type the code, in case the browser did not open', () => {
    renderWithAccount(<DeviceCodePanel account={makeAccount({}, {}, { device: pendingDevice() })} onChange={() => {}} />,
      makeAccount());
    expect(screen.getByText(/github\.com\/login\/device/)).toBeInTheDocument();
  });

  it('a clipboard that refuses says so instead of failing silently', async () => {
    const writeText = vi.fn(async () => {
      throw new DOMException('Write permission denied.', 'NotAllowedError');
    });
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
    renderWithAccount(<DeviceCodePanel account={makeAccount({}, {}, { device: pendingDevice() })} onChange={() => {}} />,
      makeAccount());
    await userEvent.click(screen.getByRole('button', { name: 'Copy code' }));
    expect(await screen.findByText(/couldn.t copy|copy it by hand|blocked/i)).toBeInTheDocument();
  });
});
