import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { AccountGate } from '../src/app/account/AccountGate';
import { AUTO_CHECK_KEY, CHECK_EVERY_MS, CHECK_ON_RETURN_MS, DOWNLOAD_AGAIN_MS, FIRST_CHECK_MS, UpdateProvider } from '../src/app/updates/UpdateContext';
import { UpdatesSection } from '../src/app/updates/UpdatesSection';
import { signedOut } from './account-helpers';

/* The shell's four commands (src-tauri/src/updater.rs), as the webview sees
   them: invoke by name, progress over a Channel. */
const shell = vi.hoisted(() => ({
  handlers: {} as Record<string, (args?: any) => unknown>,
  calls: [] as string[],
}));

vi.mock('@tauri-apps/api/core', () => ({
  invoke: vi.fn(async (cmd: string, args?: any) => {
    shell.calls.push(cmd);
    const handler = shell.handlers[cmd];
    if (!handler) throw new Error(`no handler for ${cmd}`);
    return handler(args);
  }),
  Channel: class {
    onmessage: (m: unknown) => void = () => undefined;
  },
}));

/* Hours go by here on a fake clock, and the sign-in's drop would draw every frame of them. */
vi.mock('../src/app/Drop', () => ({ Drop: () => null }));

const UPDATE = { version: '2.0.1', currentVersion: '2.0.0', notes: 'Fixes sign-in on first launch.', date: null, downloaded: false };

function shellWith(over: Record<string, (args?: any) => unknown> = {}) {
  shell.calls = [];
  shell.handlers = {
    update_info: () => ({ currentVersion: '2.0.0', unavailable: null }),
    update_check: () => UPDATE,
    update_download: ({ onProgress }: any) => {
      onProgress.onmessage({ event: 'chunk', downloaded: 5_000_000, total: 10_000_000 });
      onProgress.onmessage({ event: 'chunk', downloaded: 10_000_000, total: 10_000_000 });
      onProgress.onmessage({ event: 'finished' });
    },
    update_install: () => undefined,
    ...over,
  };
}

const count = (cmd: string) => shell.calls.filter((c) => c === cmd).length;

const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

/* The first check is timed from when the shell has told the provider its
   version, not from the render. */
const launched = async () => {
  await vi.waitFor(() => expect(shell.calls).toContain('update_info'));
  await pass(0);
};

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  (window as any).__TAURI_INTERNALS__ = {};
  window.localStorage.removeItem(AUTO_CHECK_KEY);
  shellWith();
});

afterEach(() => {
  vi.useRealTimers();
  delete (window as any).__TAURI_INTERNALS__;
});

const renderAtSignIn = () => {
  vi.spyOn(api, 'account').mockResolvedValue(signedOut());
  return render(
    <PrimnoxFluentProvider>
      <UpdateProvider>
        <AccountGate>
          <div>the app</div>
        </AccountGate>
      </UpdateProvider>
    </PrimnoxFluentProvider>,
  );
};

const renderSection = () =>
  render(
    <PrimnoxFluentProvider>
      <UpdateProvider>
        <UpdatesSection />
      </UpdateProvider>
    </PrimnoxFluentProvider>,
  );

describe('updates', () => {
  it('reach the sign-in screen: a downloaded update shows in the title bar, and installs on the word', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    renderAtSignIn();
    expect(await screen.findByRole('button', { name: 'Continue with GitHub' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Update ready' })).not.toBeInTheDocument();

    await pass(FIRST_CHECK_MS);
    await user.click(await screen.findByRole('button', { name: 'Update ready' }));
    expect(count('update_install')).toBe(0);

    expect(await screen.findByText('Update to Primnox 2.0.1')).toBeInTheDocument();
    expect(screen.getByText('Fixes sign-in on first launch.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Restart and update' }));
    expect(count('update_install')).toBe(1);
  });

  it('never install by themselves, and are not fetched again once downloaded', async () => {
    renderAtSignIn();
    await launched();
    await pass(FIRST_CHECK_MS);
    expect(await screen.findByRole('button', { name: 'Update ready' })).toBeInTheDocument();
    await pass(CHECK_EVERY_MS * 3);
    expect(count('update_install')).toBe(0);
    expect(count('update_check')).toBe(1);
    expect(count('update_download')).toBe(1);
  });

  it('say so when a download fails its signature check, and offer nothing to install', async () => {
    shellWith({
      update_download: () => {
        throw 'The downloaded update didn\'t pass its signature check, so it was not installed.';
      },
    });
    renderSection();
    await launched();
    await pass(FIRST_CHECK_MS);
    expect(await screen.findByText(/didn't pass its signature check/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Restart and update' })).not.toBeInTheDocument();
    expect(count('update_install')).toBe(0);
  });

  it('show download progress in Settings, then the install button', async () => {
    let finish: () => void = () => undefined;
    shellWith({
      update_download: ({ onProgress }: any) =>
        new Promise<void>((resolve) => {
          onProgress.onmessage({ event: 'chunk', downloaded: 3 * 1024 * 1024, total: 12 * 1024 * 1024 });
          finish = resolve;
        }),
    });
    renderSection();
    await launched();
    await pass(FIRST_CHECK_MS);
    expect(await screen.findByText('Downloading Primnox 2.0.1 — 3.0 MB of 12 MB.')).toBeInTheDocument();
    await act(async () => finish());
    expect(await screen.findByRole('button', { name: 'Restart and update' })).toBeInTheDocument();
  });

  it('in a build without the update key: say why, and never ask the server', async () => {
    shellWith({ update_info: () => ({ currentVersion: '2.0.0', unavailable: "This build was made without an update key, so it can't check for updates." }) });
    renderSection();
    expect(await screen.findByText(/without an update key/)).toBeInTheDocument();
    await pass(FIRST_CHECK_MS + CHECK_EVERY_MS);
    expect(count('update_check')).toBe(0);
    expect(screen.getByRole('button', { name: 'Check for updates' })).toBeDisabled();
  });

  it('switched off: no check on their own, and the button still checks', async () => {
    window.localStorage.setItem(AUTO_CHECK_KEY, 'off');
    shellWith({ update_check: () => null });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    renderSection();
    await launched();
    await pass(FIRST_CHECK_MS + CHECK_EVERY_MS);
    expect(count('update_check')).toBe(0);
    expect(screen.getByRole('switch', { name: 'Check for updates automatically' })).not.toBeChecked();

    await user.click(screen.getByRole('button', { name: 'Check for updates' }));
    expect(await screen.findByText(/Primnox is up to date/)).toBeInTheDocument();
    expect(count('update_check')).toBe(1);
  });

  it('are looked for every hour, and when the person comes back or the internet does', async () => {
    shellWith({ update_check: () => null });
    renderSection();
    window.dispatchEvent(new Event('focus'));
    await launched();
    expect(count('update_check')).toBe(0);
    await pass(FIRST_CHECK_MS);
    expect(count('update_check')).toBe(1);

    window.dispatchEvent(new Event('focus'));
    await pass(0);
    expect(count('update_check')).toBe(1); // asked a moment ago

    await pass(CHECK_ON_RETURN_MS);
    window.dispatchEvent(new Event('focus'));
    await pass(0);
    expect(count('update_check')).toBe(2);
    await pass(CHECK_ON_RETURN_MS);
    window.dispatchEvent(new Event('online'));
    await pass(0);
    expect(count('update_check')).toBe(3);

    await pass(CHECK_EVERY_MS);
    expect(count('update_check')).toBe(4);
  });

  it('do not download the whole thing again every hour when that failed', async () => {
    shellWith({
      update_download: () => {
        throw 'The downloaded update didn\'t pass its signature check, so it was not installed.';
      },
    });
    renderSection();
    await launched();
    await pass(FIRST_CHECK_MS);
    await pass(CHECK_EVERY_MS * 2);
    window.dispatchEvent(new Event('focus'));
    await pass(0);
    expect(count('update_download')).toBe(1);
    await pass(DOWNLOAD_AGAIN_MS);
    expect(count('update_download')).toBe(2);
  });

  it('do not exist in a browser tab', async () => {
    delete (window as any).__TAURI_INTERNALS__;
    const { container } = renderSection();
    await pass(FIRST_CHECK_MS);
    expect(container.textContent).toBe('');
    expect(shell.calls).toEqual([]);
  });
});
