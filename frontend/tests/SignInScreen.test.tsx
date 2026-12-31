import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ApiError, api } from '../src/lib/crs';
import { SignInScreen } from '../src/app/account/SignInScreen';
import { githubPending, makeAccount, renderWithAccount, signedOut } from './account-helpers';

const fill = async (email: string, password: string) => {
  await userEvent.type(screen.getByLabelText(/Email/), email);
  await userEvent.type(screen.getByLabelText(/Password/), password);
};

describe('SignInScreen', () => {
  it('signs in with email and password', async () => {
    const signin = vi.spyOn(api, 'signinPassword').mockResolvedValue(makeAccount());
    const { seen } = renderWithAccount(<SignInScreen />, signedOut());
    await fill('ada@example.com', 'hunter2');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(signin).toHaveBeenCalledWith('ada@example.com', 'hunter2');
    await waitFor(() => expect(seen.at(-1)?.state).toBe('signed_in'));
  });

  it('Enter in the password field submits', async () => {
    const signin = vi.spyOn(api, 'signinPassword').mockResolvedValue(makeAccount());
    renderWithAccount(<SignInScreen />, signedOut());
    await fill('ada@example.com', 'hunter2{Enter}');
    expect(signin).toHaveBeenCalledOnce();
  });

  it('cannot submit until both fields are filled', async () => {
    const signin = vi.spyOn(api, 'signinPassword');
    renderWithAccount(<SignInScreen />, signedOut());
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Email/), 'ada@example.com{Enter}');
    expect(signin).not.toHaveBeenCalled();
  });

  it('trims the email before sending it', async () => {
    const signin = vi.spyOn(api, 'signinPassword').mockResolvedValue(makeAccount());
    renderWithAccount(<SignInScreen />, signedOut());
    await fill('  ada@example.com  ', 'hunter2');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(signin).toHaveBeenCalledWith('ada@example.com', 'hunter2');
  });

  it('a wrong password shows the reason and clears the password field', async () => {
    vi.spyOn(api, 'signinPassword').mockRejectedValue(
      new ApiError("That email and password don't match an account.", 401, 'invalid_credentials'),
    );
    renderWithAccount(<SignInScreen />, signedOut());
    await fill('ada@example.com', 'hunter2');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText("That email and password don't match an account.")).toBeInTheDocument();
    expect(screen.getByLabelText(/Password/)).toHaveValue('');
    expect(screen.getByLabelText(/Email/)).toHaveValue('ada@example.com');
  });

  it('switches to creating an account, and back', async () => {
    const signup = vi.spyOn(api, 'signupPassword').mockResolvedValue(makeAccount());
    renderWithAccount(<SignInScreen />, signedOut());
    await userEvent.click(screen.getByRole('button', { name: 'Create an account' }));
    expect(screen.getByRole('heading', { name: 'Create your Primnox account' })).toBeInTheDocument();
    expect(screen.getByLabelText(/Password/)).toHaveAttribute('autocomplete', 'new-password');
    await fill('new@example.com', 'hunter22');
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(signup).toHaveBeenCalledWith('new@example.com', 'hunter22');
  });

  /* "At least 6 characters", and under it "Password should be at least 8 characters.", with the box emptied (2026-12-31). */
  it('asks for as many characters as the service does, and keeps what was typed when it is too short', async () => {
    const signup = vi.spyOn(api, 'signupPassword').mockResolvedValue(makeAccount());
    renderWithAccount(<SignInScreen />, signedOut());
    await userEvent.click(screen.getByRole('button', { name: 'Create an account' }));
    expect(screen.getByText(/^At least 8 characters\./)).toBeInTheDocument();
    await fill('new@example.com', '1234567');
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(screen.getByText('That’s a little short. Use at least 8 characters.')).toBeInTheDocument();
    expect(signup).not.toHaveBeenCalled();
    expect(screen.getByLabelText(/Password/)).toHaveValue('1234567');
    await userEvent.type(screen.getByLabelText(/Password/), '8');
    expect(screen.queryByText(/a little short/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(signup).toHaveBeenCalledWith('new@example.com', '12345678');
  });

  it('lets an older account with a shorter password sign in', async () => {
    const signin = vi.spyOn(api, 'signinPassword').mockResolvedValue(makeAccount());
    renderWithAccount(<SignInScreen />, signedOut());
    await fill('old@example.com', 'sixsix');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(signin).toHaveBeenCalledWith('old@example.com', 'sixsix');
  });

  it('sends a link for a forgotten password, and needs the email first', async () => {
    const forgot = vi.spyOn(api, 'forgotPassword').mockResolvedValue({ ...signedOut(), notice: 'If there’s a Primnox account for ada@example.com, a link is on its way.' });
    renderWithAccount(<SignInScreen />, signedOut());
    await userEvent.click(screen.getByRole('button', { name: 'Forgot your password?' }));
    expect(screen.getByText(/Type your email above first/)).toBeInTheDocument();
    expect(forgot).not.toHaveBeenCalled();
    await userEvent.type(screen.getByLabelText('Email'), 'ada@example.com');
    await userEvent.click(screen.getByRole('button', { name: 'Forgot your password?' }));
    expect(forgot).toHaveBeenCalledWith('ada@example.com');
    expect(await screen.findByText(/a link is on its way/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Send the link again' })).toBeInTheDocument();
    // There is no password to forget in a new account.
    await userEvent.click(screen.getByRole('button', { name: 'Create an account' }));
    expect(screen.queryByRole('button', { name: /Forgot|Send the link/ })).not.toBeInTheDocument();
  });

  it('when email must be confirmed first, says so and goes back to sign in', async () => {
    vi.spyOn(api, 'signupPassword').mockResolvedValue({
      ...signedOut(),
      notice: 'Account created. Check your email to confirm it, then sign in here.',
    });
    renderWithAccount(<SignInScreen />, signedOut());
    await userEvent.click(screen.getByRole('button', { name: 'Create an account' }));
    await fill('new@example.com', 'hunter22');
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(await screen.findByText(/Check your email/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Sign in to Primnox' })).toBeInTheDocument();
  });

  it('Continue with GitHub waits for the browser, can reopen it, and can cancel', async () => {
    const start = vi.spyOn(api, 'signinGithub').mockResolvedValue(signedOut(githubPending()));
    const cancel = vi.spyOn(api, 'signinCancel').mockResolvedValue(signedOut());
    renderWithAccount(<SignInScreen />, signedOut());
    await userEvent.click(screen.getByRole('button', { name: 'Continue with GitHub' }));
    expect(start).toHaveBeenCalledOnce();
    expect(await screen.findByText('Finish signing in with GitHub in your browser…')).toBeInTheDocument();
    expect(screen.queryByLabelText(/Password/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Open the browser again' }));
    expect(start).toHaveBeenCalledTimes(2);
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(cancel).toHaveBeenCalledOnce();
    expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument();
  });

  it('a failed browser sign-in says why and offers the form again', () => {
    renderWithAccount(<SignInScreen />, signedOut({ method: 'github', status: 'failed', error: 'You cancelled on GitHub.' }));
    expect(screen.getByText('You cancelled on GitHub.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Continue with GitHub' })).toBeEnabled();
  });

  it('offline is explained, and nothing is lost from the form', async () => {
    vi.spyOn(api, 'signinPassword').mockRejectedValue(
      new ApiError("Can't reach Primnox's sign-in service. It needs the internet once, to sign you in.", 502, 'auth_unreachable'),
    );
    renderWithAccount(<SignInScreen />, signedOut());
    await fill('ada@example.com', 'hunter2');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText(/needs the internet once/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Email/)).toHaveValue('ada@example.com');
  });

  it('the form is locked while a request is in flight (no double submit)', async () => {
    let resolve!: (a: ReturnType<typeof makeAccount>) => void;
    const signin = vi.spyOn(api, 'signinPassword').mockReturnValue(new Promise((r) => (resolve = r)));
    renderWithAccount(<SignInScreen />, signedOut());
    await fill('ada@example.com', 'hunter2');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(screen.getByRole('button', { name: 'Signing in…' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Continue with GitHub' })).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Password/), '{Enter}');
    expect(signin).toHaveBeenCalledOnce();
    resolve(makeAccount());
  });
});
