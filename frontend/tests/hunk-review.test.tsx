import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { GitFile, hunkOfLines, shiftKept } from '../src/app/code/CodeParts';
import { ApiError, api } from '../src/lib/crs';

/* Tracker 9.4: keep or reject one hunk of an uncommitted change. */

const TWO = ['diff --git a/app.py b/app.py', '--- a/app.py', '+++ b/app.py', '@@ -1,3 +1,3 @@', ' a', '-b', '+B', '@@ -20,3 +20,3 @@', ' x', '-y', '+Y', ''].join('\n');
const ONE = ['--- a/app.py', '+++ b/app.py', '@@ -1,3 +1,3 @@', ' a', '-b', '+B', ''].join('\n');

describe('hunk bookkeeping', () => {
  it('each line knows its hunk', () => {
    expect(hunkOfLines(['@@ 1', ' a', '-b', '@@ 2', '+c'])).toEqual([0, 0, 0, 1, 1]);
    expect(hunkOfLines([' before'])).toEqual([-1]);
  });
  it('kept marks after a rejected hunk move up one; its own mark goes', () => {
    expect([...shiftKept(new Set([0, 2, 3]), 2)].sort()).toEqual([0, 2]);
    expect([...shiftKept(new Set([0]), 1)]).toEqual([0]);
  });
});

const show = (onChanged = vi.fn()) => {
  render(
    <FluentProvider theme={webLightTheme}>
      <GitFile sessionId="s1" file={{ path: 'app.py', status: 'modified' }} selected={new Set()} onToggle={() => {}} onChanged={onChanged} />
    </FluentProvider>,
  );
  fireEvent.click(screen.getByRole('button', { name: /app\.py/ }));
  return onChanged;
};

describe('in the Uncommitted list', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('each hunk has Keep and Reject; Reject sends the hunk and the fingerprint shown', async () => {
    vi.spyOn(api, 'codeGitDiff').mockResolvedValue({ path: 'app.py', diff: TWO, binary: false, hash: 'h1' });
    const revert = vi.spyOn(api, 'codeRevertHunk').mockResolvedValue({ path: 'app.py', diff: ONE, binary: false, hash: 'h2' });
    show();
    expect(await screen.findAllByRole('button', { name: /^Reject change/ })).toHaveLength(2);
    await act(async () => fireEvent.click(screen.getByRole('button', { name: /^Reject change 2/ })));
    expect(revert).toHaveBeenCalledWith('s1', 'app.py', 1, 'h1');
    await waitFor(() => expect(screen.getAllByRole('button', { name: /^Reject change/ })).toHaveLength(1));
  });

  it('Keep marks the hunk and touches nothing', async () => {
    vi.spyOn(api, 'codeGitDiff').mockResolvedValue({ path: 'app.py', diff: TWO, binary: false, hash: 'h1' });
    const revert = vi.spyOn(api, 'codeRevertHunk');
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Keep change 1' }));
    expect(screen.getByText('Kept')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /change 1/ })).toBeNull();
    expect(screen.getByRole('button', { name: 'Keep change 2' })).toBeInTheDocument();
    expect(revert).not.toHaveBeenCalled();
  });

  it('a kept mark follows its hunk when one above it is rejected', async () => {
    vi.spyOn(api, 'codeGitDiff').mockResolvedValue({ path: 'app.py', diff: TWO, binary: false, hash: 'h1' });
    vi.spyOn(api, 'codeRevertHunk').mockResolvedValue({ path: 'app.py', diff: ONE, binary: false, hash: 'h2' });
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Keep change 2' }));
    await act(async () => fireEvent.click(screen.getByRole('button', { name: /^Reject change 1/ })));
    await waitFor(() => expect(screen.getByText('Kept')).toBeInTheDocument());
    expect(screen.queryByRole('button', { name: /^Reject change/ })).toBeNull();
  });

  it('the last hunk rejected: says so and asks the list to look again', async () => {
    vi.spyOn(api, 'codeGitDiff').mockResolvedValue({ path: 'app.py', diff: ONE, binary: false, hash: 'h1' });
    vi.spyOn(api, 'codeRevertHunk').mockResolvedValue({ path: 'app.py', diff: '', binary: false, hash: 'h0' });
    const changed = show();
    const btn = await screen.findByRole('button', { name: /^Reject change 1/ });
    await act(async () => fireEvent.click(btn));
    expect(await screen.findByText('Every change in this file was put back.')).toBeInTheDocument();
    expect(changed).toHaveBeenCalledOnce();
  });

  it('changed since it was shown: nothing touched, says why, shows it as it is now', async () => {
    const diff = vi.spyOn(api, 'codeGitDiff').mockResolvedValueOnce({ path: 'app.py', diff: TWO, binary: false, hash: 'h1' });
    diff.mockResolvedValueOnce({ path: 'app.py', diff: ONE, binary: false, hash: 'h9' });
    vi.spyOn(api, 'codeRevertHunk').mockRejectedValue(new ApiError('This file changed since it was shown. Look at it again before rejecting a part.', 409, null));
    show();
    const btn = await screen.findByRole('button', { name: /^Reject change 1/ });
    await act(async () => fireEvent.click(btn));
    expect(await screen.findByText(/changed since it was shown/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByRole('button', { name: /^Reject change/ })).toHaveLength(1));
  });

  it('a new file gets no Keep/Reject (rejecting would delete it)', async () => {
    vi.spyOn(api, 'codeGitDiff').mockResolvedValue({ path: 'app.py', diff: ONE, binary: false, hash: 'h1', untracked: true });
    show();
    await screen.findByLabelText('Changes');
    expect(screen.queryByRole('button', { name: /Reject change/ })).toBeNull();
  });

  it('while one is being put back, the others wait', async () => {
    vi.spyOn(api, 'codeGitDiff').mockResolvedValue({ path: 'app.py', diff: TWO, binary: false, hash: 'h1' });
    vi.spyOn(api, 'codeRevertHunk').mockReturnValue(new Promise(() => {}));
    show();
    fireEvent.click(await screen.findByRole('button', { name: /^Reject change 1/ }));
    await waitFor(() => expect(screen.getByRole('button', { name: /^Reject change 2/ })).toBeDisabled());
    expect(screen.getByRole('button', { name: 'Keep change 2' })).toBeDisabled();
  });
});
