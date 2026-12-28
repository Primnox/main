import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { AccountGate } from '../src/app/account/AccountGate';
import { ApiError, api } from '../src/lib/crs';
import type { RemoteBackend, RemoteState } from '../src/web/remote/backend';
import { setUsing } from '../src/web/remote/hub';
import { makeAccount } from './account-helpers';

vi.mock('../src/lib/platform', () => ({ IN_BROWSER: true, IS_REMOTE: true, IS_WEB: false }));

/* A tab that is using a PC, opened or reloaded while that PC can't be reached. It said "Primnox couldn't start"
 * for good, with no bar: no trying again, and no way back to Primnox Web either. */
function pc(first: RemoteState) {
  const listeners = new Set<() => void>();
  const backend = { status: first, comeBack: vi.fn(), subscribe: (fn: () => void) => (listeners.add(fn), () => listeners.delete(fn)) };
  setUsing(backend as unknown as RemoteBackend);
  return {
    backend,
    now: (status: RemoteState) =>
      act(() => {
        backend.status = status;
        listeners.forEach((fn) => fn());
      }),
  };
}

const open = () =>
  render(
    <PrimnoxFluentProvider>
      <AccountGate>
        <div>the app</div>
      </AccountGate>
    </PrimnoxFluentProvider>,
  );

const unreachable = 'Study PC isn’t reachable right now.';

describe('a tab using a PC, before the PC has answered', () => {
  afterEach(() => act(() => setUsing(null)));

  it('says what is wrong, leaves the way back open, and goes on when the PC comes on', async () => {
    const { now } = pc({ state: 'offline', name: 'Study PC', message: unreachable });
    const asked = vi.spyOn(api, 'account').mockRejectedValue(new ApiError(unreachable, 503, null));
    open();
    await vi.waitFor(() => expect(asked.mock.calls.length).toBeGreaterThan(1));
    expect(screen.queryByText("Primnox couldn't start")).toBeNull();
    expect(screen.getByText(unreachable)).toBeInTheDocument();
    expect(screen.getByText('Waiting for your PC…')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Back to Primnox Web' })).toBeInTheDocument();
    asked.mockResolvedValue(makeAccount());
    now({ state: 'online', name: 'Study PC', message: null });
    expect(await screen.findByText('the app', {}, { timeout: 200 })).toBeInTheDocument();   // at once, not at the next try
  });

  it('disconnected at the PC, offers to connect again and doesn’t pretend to wait', async () => {
    const { backend } = pc({ state: 'sent-off', name: 'Study PC', message: 'This browser was disconnected at Study PC.' });
    vi.spyOn(api, 'account').mockRejectedValue(new ApiError('This browser was disconnected at Study PC.', 503, null));
    open();
    act(() => screen.getByRole('button', { name: 'Connect again' }).click());
    expect(backend.comeBack).toHaveBeenCalledOnce();
    expect(screen.queryByText('Waiting for your PC…')).toBeNull();
  });

  it('still shows what the PC itself answered', async () => {
    pc({ state: 'online', name: 'Study PC', message: null });
    vi.spyOn(api, 'account').mockRejectedValue(new ApiError('The account file on this PC can’t be read.', 409, null));
    open();
    expect(await screen.findByText("Primnox couldn't start")).toBeInTheDocument();
  });
});
