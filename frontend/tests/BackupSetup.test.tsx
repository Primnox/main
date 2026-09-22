import { describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { ApiError, api } from '../src/lib/crs';
import { BackupSetup } from '../src/app/account/BackupSetup';
import { RecoveryWords } from '../src/app/account/RecoveryWords';
import { connected, makeAccount, pendingDevice, renderWithAccount } from './account-helpers';

const WORDS = 'able baby cable dance eagle fabric gadget habit ice jacket kangaroo label';

async function writeDownAndConfirm() {
  const list = within(screen.getByRole('list', { name: /Recovery phrase/ }))
    .getAllByRole('listitem')
    .map((li) => li.textContent!.replace(/^\d+/, ''));
  await userEvent.click(screen.getByRole('checkbox'));
  await userEvent.click(screen.getByRole('button', { name: 'Continue' }));
  for (const input of screen.getAllByRole('textbox')) {
    const label = input.closest('[class*="fui-Field"]')!.querySelector('label')!.textContent!;
    const pos = Number(label.replace('Word ', '')) - 1;
    await userEvent.type(input, list[pos]);
  }
  await userEvent.click(screen.getByRole('button', { name: 'Confirm' }));
}

const ready = () => makeAccount({}, { state: 'ready', repo_full_name: 'octo/primnox-data' }, connected);

describe('BackupSetup', () => {
  it('"Not now" is a real answer: nothing is set up or sent', async () => {
    const enable = vi.spyOn(api, 'backupEnable');
    const vault = vi.spyOn(api, 'vault');
    const onClose = vi.fn();
    renderWithAccount(<BackupSetup variant="first-run" onClose={onClose} />, makeAccount());
    await userEvent.click(screen.getByRole('button', { name: 'Not now' }));
    expect(onClose).toHaveBeenCalledOnce();
    expect(enable).not.toHaveBeenCalled();
    expect(vault).not.toHaveBeenCalled();
  });

  it('with encryption off, the 12 words come first and GitHub only after they are confirmed', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: false, locked: false });
    const phrase = vi.spyOn(api, 'newVaultPhrase').mockResolvedValue({ mnemonic: WORDS });
    const setup = vi.spyOn(api, 'setupVault').mockResolvedValue({ mnemonic: WORDS });
    const enable = vi.spyOn(api, 'backupEnable').mockResolvedValue(ready());
    renderWithAccount(<BackupSetup variant="first-run" onClose={() => {}} />, makeAccount({}, {}, connected));

    await userEvent.click(screen.getByRole('button', { name: 'Turn on backup' }));
    expect(phrase).toHaveBeenCalledOnce();
    expect(await screen.findByText('First, your 12 words')).toBeInTheDocument();
    /* Nothing is encrypted yet: the phrase on screen is only a proposal until
       they prove they wrote it down. Leaving now leaves the data as it was. */
    expect(setup).not.toHaveBeenCalled();
    expect(enable).not.toHaveBeenCalled();

    await writeDownAndConfirm();
    expect(setup).toHaveBeenCalledWith(WORDS);
    expect(enable).toHaveBeenCalledOnce();
    expect(await screen.findByText('Backed up')).toBeInTheDocument();
    expect(screen.getByText(/octo\/primnox-data/)).toBeInTheDocument();
  });

  it('with GitHub not connected, asks to connect it before anything reaches GitHub', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: true, locked: false });
    const enable = vi.spyOn(api, 'backupEnable');
    const connect = vi.spyOn(api, 'githubConnect').mockResolvedValue(makeAccount({}, {}, { device: pendingDevice() }));
    renderWithAccount(<BackupSetup variant="first-run" onClose={() => {}} />, makeAccount());

    await userEvent.click(screen.getByRole('button', { name: 'Turn on backup' }));
    expect(await screen.findByText('Connect GitHub for backup')).toBeInTheDocument();
    expect(screen.getByText(/doesn't change how you sign in/)).toBeInTheDocument();
    expect(enable).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Connect GitHub' }));
    expect(connect).toHaveBeenCalledOnce();
    expect(await screen.findByText('WDJB-MJHT')).toBeInTheDocument();
  });

  it('carries on by itself the moment GitHub is connected', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: true, locked: false });
    const enable = vi.spyOn(api, 'backupEnable').mockResolvedValue(ready());
    const { push } = renderWithAccount(
      <BackupSetup variant="first-run" onClose={() => {}} />,
      makeAccount({}, {}, { device: pendingDevice() }),
    );
    await userEvent.click(screen.getByRole('button', { name: 'Turn on backup' }));
    expect(await screen.findByText('WDJB-MJHT')).toBeInTheDocument();
    // What the gate's poll would deliver once GitHub approves:
    push(makeAccount({}, {}, connected));
    expect(await screen.findByText('Backed up')).toBeInTheDocument();
    expect(enable).toHaveBeenCalledOnce();
  });

  it('a GitHub connect that ended badly is explained and can be retried', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: true, locked: false });
    renderWithAccount(
      <BackupSetup variant="first-run" onClose={() => {}} />,
      makeAccount({}, {}, { device: pendingDevice('denied') }),
    );
    await userEvent.click(screen.getByRole('button', { name: 'Turn on backup' }));
    expect(await screen.findByText('You cancelled on GitHub.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Connect GitHub' })).toBeEnabled();
  });

  it('asks for the GitHub install when the App is not installed, then checks again', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: true, locked: false });
    const enable = vi
      .spyOn(api, 'backupEnable')
      .mockResolvedValueOnce(makeAccount({}, { state: 'needs_install' }, connected))
      .mockResolvedValueOnce(ready());
    const open = vi.spyOn(api, 'openAccountPage').mockResolvedValue(makeAccount({}, { state: 'needs_install' }, connected));
    renderWithAccount(<BackupSetup variant="first-run" onClose={() => {}} />, makeAccount({}, {}, connected));

    await userEvent.click(screen.getByRole('button', { name: 'Turn on backup' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Install Primnox on GitHub' }));
    expect(open).toHaveBeenCalledWith('install');
    await userEvent.click(screen.getByRole('button', { name: "I've installed it" }));
    expect(enable).toHaveBeenCalledTimes(2);
    expect(await screen.findByText('Backed up')).toBeInTheDocument();
  });

  it('a public repo is explained and can be retried', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: true, locked: false });
    vi.spyOn(api, 'backupEnable').mockRejectedValue(
      new ApiError('octo/primnox-data is public. Primnox only backs up to a private repo.', 409, 'repo_public'),
    );
    renderWithAccount(<BackupSetup variant="first-run" onClose={() => {}} />, makeAccount({}, {}, connected));
    await userEvent.click(screen.getByRole('button', { name: 'Turn on backup' }));
    expect(await screen.findByText(/is public/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument();
  });

  it('a snapshot too large for GitHub is explained without a pointless retry', async () => {
    vi.spyOn(api, 'vault').mockResolvedValue({ enabled: true, locked: false });
    vi.spyOn(api, 'backupEnable').mockRejectedValue(new ApiError('Your encrypted data is 120 MB.', 413, 'snapshot_too_large'));
    renderWithAccount(<BackupSetup variant="first-run" onClose={() => {}} />, makeAccount({}, {}, connected));
    await userEvent.click(screen.getByRole('button', { name: 'Turn on backup' }));
    expect(await screen.findByText(/120 MB/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument();
  });

  it('from Settings it starts at once, and resumes at the install step if that is where it stopped', async () => {
    const enable = vi.spyOn(api, 'backupEnable');
    renderWithAccount(
      <BackupSetup variant="settings" onClose={() => {}} />,
      makeAccount({}, { state: 'needs_install' }, connected),
    );
    expect(await screen.findByRole('button', { name: 'Install Primnox on GitHub' })).toBeInTheDocument();
    expect(enable).not.toHaveBeenCalled();
  });
});

describe('RecoveryWords', () => {
  const renderWords = (onDone = vi.fn()) => {
    render(
      <PrimnoxFluentProvider>
        <RecoveryWords words={WORDS} requireConfirm positions={[0, 5, 11]} onDone={onDone} />
      </PrimnoxFluentProvider>,
    );
    return onDone;
  };

  it('refuses the wrong words', async () => {
    const onDone = renderWords();
    await userEvent.click(screen.getByRole('checkbox'));
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }));
    const [a, b, c] = screen.getAllByRole('textbox');
    await userEvent.type(a, 'able');
    await userEvent.type(b, 'wrong');
    await userEvent.type(c, 'label');
    await userEvent.click(screen.getByRole('button', { name: 'Confirm' }));
    expect(onDone).not.toHaveBeenCalled();
    expect(screen.getByText("Those don't match. Check what you wrote down.")).toBeInTheDocument();
  });

  it('accepts the right words, ignoring case and spaces', async () => {
    const onDone = renderWords();
    await userEvent.click(screen.getByRole('checkbox'));
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }));
    const [a, b, c] = screen.getAllByRole('textbox');
    await userEvent.type(a, ' Able ');
    await userEvent.type(b, 'fabric');
    await userEvent.type(c, 'LABEL');
    await userEvent.click(screen.getByRole('button', { name: 'Confirm' }));
    expect(onDone).toHaveBeenCalledOnce();
  });

  it('cannot continue before acknowledging the words are written down', () => {
    renderWords();
    expect(screen.getByRole('button', { name: 'Continue' })).toBeDisabled();
  });
});
