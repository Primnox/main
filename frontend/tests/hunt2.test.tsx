/* Second bug hunt, 2026-09-23 — the UI half. Each probe states what must hold
 * and was written to fail against the code as it stood. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ApiError, api } from '../src/lib/crs';
import { PrivacyTab } from '../src/app/settings/PrivacyTab';
import { AccountTab } from '../src/app/settings/AccountTab';
import { SignInScreen } from '../src/app/account/SignInScreen';
import { BackupSetup } from '../src/app/account/BackupSetup';
import { RecoveryWords } from '../src/app/account/RecoveryWords';
import { connected, makeAccount, renderWithAccount, signedOut } from './account-helpers';

const WORDS = 'able baby cable dance eagle fabric gadget habit ice jacket kangaroo label';

async function writeDownAndConfirm() {
  const list = within(screen.getByRole('list', { name: /Recovery phrase/ }))
    .getAllByRole('listitem')
    .map((li) => li.textContent!.replace(/^\d+/, ''));
  await userEvent.click(screen.getByRole('checkbox'));
  await userEvent.click(screen.getByRole('button', { name: 'Continue' }));
  for (const input of screen.getAllByRole('textbox')) {
    const label = input.closest('[class*="fui-Field"]')!.querySelector('label')!.textContent!;
    await userEvent.type(input, list[Number(label.replace('Word ', '')) - 1]);
  }
  await userEvent.click(screen.getByRole('button', { name: 'Confirm' }));
}

const privacy = (account = makeAccount()) => {
  vi.spyOn(api, 'describeSettings').mockResolvedValue({ stored: {}, status: {} } as never);
  return renderWithAccount(<PrivacyTab />, account);
};

afterEach(() => vi.restoreAllMocks());

describe('encryption from Settings › Privacy', () => {
  it('h20 — is not switched on before the words are confirmed', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: false, locked: false });
    vi.spyOn(api, 'newVaultPhrase').mockResolvedValue({ mnemonic: WORDS });
    const setup = vi.spyOn(api, 'setupVault').mockResolvedValue({ mnemonic: WORDS });
    privacy();
    await userEvent.click(await screen.findByRole('button', { name: 'Set up encryption' }));
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Encrypt' }));
    await screen.findByRole('list', { name: /Recovery phrase/ });
    // Clicking away to another settings tab now must leave the data as it was.
    expect(setup).not.toHaveBeenCalled();
    await writeDownAndConfirm();
    expect(setup).toHaveBeenCalledWith(WORDS);
  });

  it('h23 — a dead backend is not shown as "Failed to fetch"', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: false, locked: false });
    vi.spyOn(api, 'newVaultPhrase').mockRejectedValue(new TypeError('Failed to fetch'));
    vi.spyOn(api, 'setupVault').mockRejectedValue(new TypeError('Failed to fetch'));
    privacy();
    await userEvent.click(await screen.findByRole('button', { name: 'Set up encryption' }));
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Encrypt' }));
    await screen.findByText(/isn.t responding|didn.t work|couldn.t/i);
    expect(screen.queryByText('Failed to fetch')).not.toBeInTheDocument();
  });

  it('h22 — turning encryption off says the backup stops with it', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: true, locked: false });
    privacy(makeAccount({}, { state: 'ready', repo_full_name: 'octo/primnox-data' }, connected));
    await userEvent.click(await screen.findByRole('button', { name: 'Turn off encryption' }));
    expect(within(screen.getByRole('dialog')).getByText(/backup/i)).toBeInTheDocument();
  });

  it('h34 — a status it cannot read is said, not spun on for ever', async () => {
    vi.spyOn(api, 'vault').mockRejectedValue(new TypeError('Failed to fetch'));
    privacy();
    expect(await screen.findByText(/couldn.t (read|check)|isn.t responding/i)).toBeInTheDocument();
  });
});

describe('Study on a cloud model, from Settings › Privacy', () => {
  const allowed = () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: false, locked: false });
    vi.spyOn(api, 'describeSettings').mockResolvedValue({ stored: { 'study.cloud_ok': 'on' }, status: {} } as never);
    return renderWithAccount(<PrivacyTab />, makeAccount());
  };

  it('a yes given on the Study screen can be taken back here', async () => {
    const write = vi.spyOn(api, 'writeSettings').mockResolvedValue({} as never);
    allowed();
    const toggle = await screen.findByRole('switch', { name: 'Let Study use a cloud model' });
    await waitFor(() => expect(toggle).toBeChecked());
    await userEvent.click(toggle);
    expect(write).toHaveBeenCalledWith({ 'study.cloud_ok': 'off' });
    await waitFor(() => expect(toggle).not.toBeChecked());
  });

  it('a change the backend refuses is not shown as made', async () => {
    vi.spyOn(api, 'writeSettings').mockResolvedValue({ rejected: { 'study.cloud_ok': 'nope' } } as never);
    allowed();
    const toggle = await screen.findByRole('switch', { name: 'Let Study use a cloud model' });
    await waitFor(() => expect(toggle).toBeChecked());
    await userEvent.click(toggle);
    expect(await screen.findByText(/setting is unchanged/)).toBeInTheDocument();
    expect(toggle).toBeChecked();
  });

  it('is off when nothing was ever chosen', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: false, locked: false });
    privacy();
    const toggle = await screen.findByRole('switch', { name: 'Let Study use a cloud model' });
    await waitFor(() => expect(toggle).not.toBeDisabled());
    expect(toggle).not.toBeChecked();
  });
});

describe('the recovery words', () => {
  it('h21 — do not claim nothing on this computer keeps them', () => {
    renderWithAccount(<RecoveryWords words={WORDS} onDone={() => {}} />, makeAccount());
    // setup_vault() stores the phrase in the OS keychain, and escrow reads it back from there.
    expect(screen.queryByText(/aren.t stored anywhere this app can read back/)).not.toBeInTheDocument();
  });

  it('h31 — a failed switch-on retries with the words already written down, not new ones', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: false, locked: false });
    const phrase = vi.spyOn(api, 'newVaultPhrase').mockResolvedValue({ mnemonic: WORDS });
    const setup = vi
      .spyOn(api, 'setupVault')
      .mockRejectedValueOnce(new ApiError('keychain refused', 500, null))
      .mockResolvedValue({ mnemonic: WORDS });
    vi.spyOn(api, 'backupEnable').mockResolvedValue(makeAccount({}, { state: 'ready', repo_full_name: 'octo/primnox-data' }, connected));
    renderWithAccount(<BackupSetup variant="settings" onClose={() => {}} />, makeAccount({}, {}, connected));
    await screen.findByText('First, your 12 words');
    await writeDownAndConfirm();
    await userEvent.click(await screen.findByRole('button', { name: 'Try again' }));
    await waitFor(() => expect(setup).toHaveBeenCalledTimes(2));
    expect(setup).toHaveBeenLastCalledWith(WORDS);
    expect(phrase).toHaveBeenCalledOnce();              // the paper they hold is still the key
  });
});

describe('Settings › Account', () => {
  it('h24 — says when this computer could not keep the Primnox sign-in', () => {
    vi.spyOn(api, 'account').mockResolvedValue(makeAccount({ credentials_saved: false }));
    renderWithAccount(<AccountTab />, makeAccount({ credentials_saved: false }));
    expect(screen.getByText(/couldn.t save your Primnox sign-in/i)).toBeInTheDocument();
  });

  it('h25 — reads the account again when opened, instead of showing whatever it last saw', async () => {
    const fresh = vi.spyOn(api, 'account').mockResolvedValue(
      makeAccount({}, { state: 'error', last_error: 'GitHub is having trouble.', repo_full_name: 'octo/primnox-data' }, connected),
    );
    renderWithAccount(<AccountTab />, makeAccount({}, { state: 'ready', repo_full_name: 'octo/primnox-data' }, connected));
    await waitFor(() => expect(fresh).toHaveBeenCalled());
    expect(await screen.findByText('GitHub is having trouble.')).toBeInTheDocument();
  });

  it('h01 — keys not yet deleted are not described as gone', () => {
    vi.spyOn(api, 'account').mockReturnValue(new Promise(() => {}));
    renderWithAccount(
      <AccountTab />,
      makeAccount({
        beta: {
          checkin: true, escrow: false, escrow_pushed_at: null, escrow_error: null, escrow_warning: 'w',
          escrow_withdraw_pending: true,
        } as never,
      }),
    );
    expect(screen.queryByText(/nobody at Primnox can open your backup/)).not.toBeInTheDocument();
    expect(screen.getByText(/still on Primnox.s servers/i)).toBeInTheDocument();
  });

  it('h02 — signing out with escrow on says what happens to the keys', async () => {
    vi.spyOn(api, 'account').mockReturnValue(new Promise(() => {}));
    renderWithAccount(
      <AccountTab />,
      makeAccount({
        beta: { checkin: true, escrow: true, escrow_pushed_at: '2026-09-22T10:00:00Z', escrow_error: null, escrow_warning: 'w' },
      }),
    );
    await userEvent.click(screen.getByRole('button', { name: 'Sign out' }));
    expect(within(screen.getByRole('dialog')).getByText(/keys/i)).toBeInTheDocument();
  });
});

describe('the sign-in form', () => {
  /* A guard, not a bug: suspected (disabling a focused input drops its focus),
     then checked in Chromium on 2026-09-23 — focus stays on the password
     field through the request and after the error. Kept so it stays true. */
  it('guard — a failed sign-in leaves the cursor where the person can retry', async () => {
    vi.spyOn(api, 'signinPassword').mockRejectedValue(new ApiError("That email and password don't match an account.", 401, 'invalid_credentials'));
    renderWithAccount(<SignInScreen />, signedOut());
    await userEvent.type(screen.getByLabelText(/Email/), 'ada@example.com');
    await userEvent.type(screen.getByLabelText(/Password/), 'hunter2{Enter}');
    await screen.findByText("That email and password don't match an account.");
    await waitFor(() => expect(screen.getByLabelText(/Password/)).toHaveFocus());
  });
});

describe('backup setup, install step', () => {
  it("h37 — \"I've installed it\" when it is still not installed says so", async () => {
    const needs = makeAccount({}, { state: 'needs_install', last_error: null }, connected);
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: true, locked: false });
    const enable = vi.spyOn(api, 'backupEnable').mockResolvedValue(needs);
    renderWithAccount(<BackupSetup variant="settings" onClose={() => {}} />, needs);
    await userEvent.click(await screen.findByRole('button', { name: "I've installed it" }));
    await waitFor(() => expect(enable).toHaveBeenCalledOnce());
    // Same screen, same words, nothing new: indistinguishable from a dead button.
    expect(await screen.findByText(/still (isn.t|not) installed|can.t see the installation|not installed yet/i)).toBeInTheDocument();
  });
});

