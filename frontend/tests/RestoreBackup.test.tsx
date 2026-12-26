import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ApiError, api, type BackupsFound } from '../src/lib/crs';
import { BackupSetup } from '../src/app/account/BackupSetup';
import { RestoreBackup } from '../src/app/account/RestoreBackup';
import { AccountTab } from '../src/app/settings/AccountTab';
import { connected, makeAccount, renderWithAccount } from './account-helpers';

const WORDS = 'able baby cable dance eagle fabric gadget habit ice jacket kangaroo label';
const found = (over: Partial<BackupsFound> = {}): BackupsFound => ({
  backups: [
    { id: 'new', this_computer: false, created_at: '2026-12-26T10:00:00Z', bytes: 12 * 1_048_576, newer: true },
    { id: 'old', this_computer: true, created_at: '2026-12-20T10:00:00Z', bytes: 900, newer: false },
  ],
  chats_here: 0,
  ...over,
});
const staged = () => makeAccount({}, { restore_from: '2026-12-20T10:00:00Z' }, connected);
const restoreButton = () => screen.getByRole('button', { name: 'Restore' });

describe('restoring a backup', () => {
  it('lists what is on GitHub, picks the newest this version can read, and sends the words once', async () => {
    vi.spyOn(api, 'backups').mockResolvedValue(found());
    const restore = vi.spyOn(api, 'backupRestore').mockResolvedValue(staged());
    renderWithAccount(<RestoreBackup variant="settings" onClose={() => {}} />, makeAccount({}, {}, connected));
    const [newer, older] = await screen.findAllByRole('radio');
    expect(newer).toBeDisabled();
    expect(screen.getByText(/Made by a newer Primnox/)).toBeInTheDocument();
    expect(older).toBeChecked();
    expect(screen.getByText('This computer · <1 MB')).toBeInTheDocument();

    expect(restoreButton()).toBeDisabled();
    await userEvent.type(screen.getByRole('textbox'), WORDS);
    await userEvent.click(restoreButton());
    expect(restore).toHaveBeenCalledExactlyOnceWith('old', WORDS);
    expect(await screen.findByText(/is ready$/)).toBeInTheDocument();
    expect(screen.queryByText(WORDS)).toBeNull();
  });

  it('says what is replaced here, and waits for a tick', async () => {
    vi.spyOn(api, 'backups').mockResolvedValue(found({ chats_here: 14 }));
    renderWithAccount(<RestoreBackup variant="settings" onClose={() => {}} />, makeAccount({}, {}, connected));
    await userEvent.type(await screen.findByRole('textbox'), WORDS);
    expect(restoreButton()).toBeDisabled();
    await userEvent.click(screen.getByRole('checkbox', { name: /14 chats/ }));
    expect(restoreButton()).toBeEnabled();
  });

  it('wrong words are said at the words, and stay to be put right', async () => {
    vi.spyOn(api, 'backups').mockResolvedValue(found());
    vi.spyOn(api, 'backupRestore').mockRejectedValue(new ApiError("Those words don't open this backup.", 'wrong_words', 422));
    renderWithAccount(<RestoreBackup variant="settings" onClose={() => {}} />, makeAccount({}, {}, connected));
    await userEvent.type(await screen.findByRole('textbox'), WORDS);
    await userEvent.click(restoreButton());
    expect(await screen.findByText("Those words don't open this backup.")).toBeInTheDocument();
    expect(screen.getByRole('textbox')).toHaveValue(WORDS);
  });

  it('with GitHub not connected, that comes first and nothing is looked for', () => {
    const look = vi.spyOn(api, 'backups');
    renderWithAccount(<RestoreBackup variant="settings" onClose={() => {}} />, makeAccount());
    expect(screen.getByRole('button', { name: 'Connect GitHub' })).toBeInTheDocument();
    expect(look).not.toHaveBeenCalled();
  });

  it('no backup, and a GitHub that can’t be reached, are two different things', async () => {
    const look = vi.spyOn(api, 'backups').mockRejectedValueOnce(new ApiError("Can't reach GitHub right now.", 'github_unreachable', 502));
    renderWithAccount(<RestoreBackup variant="settings" onClose={() => {}} />, makeAccount({}, {}, connected));
    expect(await screen.findByText("Can't reach GitHub right now.")).toBeInTheDocument();
    look.mockResolvedValue(found({ backups: [] }));
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText(/There is no backup in @octo's GitHub yet/)).toBeInTheDocument();
  });

  it('one that is ready is said in Settings until the restart, and can be called off', async () => {
    const cancel = vi.spyOn(api, 'backupRestoreCancel').mockResolvedValue(makeAccount({}, {}, connected));
    vi.spyOn(api, 'account').mockResolvedValue(staged());
    renderWithAccount(<AccountTab />, staged());
    expect(screen.getByText(/what you do until then isn't kept/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Keep what is here' }));
    expect(cancel).toHaveBeenCalledOnce();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Turn on backup' })).toBeInTheDocument());
  });

  it('is offered on a new computer, right after signing in, and Back is a way out', async () => {
    vi.spyOn(api, 'backups').mockResolvedValue(found());
    renderWithAccount(<BackupSetup variant="first-run" onClose={() => {}} />, makeAccount({}, {}, connected));
    await userEvent.click(screen.getByRole('button', { name: 'Restore a backup' }));
    expect(await screen.findAllByRole('radio')).toHaveLength(2);
    await userEvent.click(screen.getByRole('button', { name: 'Back' }));
    expect(screen.getByRole('button', { name: 'Turn on backup' })).toBeInTheDocument();
  });
});
