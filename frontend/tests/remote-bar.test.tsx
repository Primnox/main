import { afterEach, expect, it, vi } from 'vitest';
import { act, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { RemoteBar } from '../src/web/remote/RemoteBar';
import { setUsing } from '../src/web/remote/hub';
import type { RemoteBackend, RemoteState } from '../src/web/remote/backend';
import { makeAccount, renderWithAccount } from './account-helpers';

/* The bar across a tab that is using a PC (web/remote/RemoteBar.tsx). */
afterEach(() => act(() => setUsing(null)));

const comeBack = vi.fn();
const using = (status: RemoteState) => act(() => setUsing({ status, comeBack, subscribe: () => () => undefined } as unknown as RemoteBackend));

it('keeps the reason on screen while it tries again', () => {
  renderWithAccount(<RemoteBar />, makeAccount());
  using({ state: 'connecting', name: 'Study PC', message: null });
  expect(screen.getByRole('status')).toHaveTextContent('Connecting to Study PC…');
  using({ state: 'connecting', name: 'Study PC', message: 'That PC isn’t online.' });
  expect(screen.getByRole('status')).toHaveTextContent('That PC isn’t online.');
  using({ state: 'online', name: 'Study PC', message: null });
  expect(screen.getByRole('status')).toHaveTextContent('You’re using Study PC. Everything here runs on it.');
});

it('offers the way back only to a tab that was disconnected at the PC', async () => {
  renderWithAccount(<RemoteBar />, makeAccount());
  using({ state: 'offline', name: 'Study PC', message: 'Study PC isn’t reachable right now.' });
  expect(screen.queryByRole('button', { name: 'Connect again' })).toBeNull();
  using({ state: 'sent-off', name: 'Study PC', message: 'This browser was disconnected at Study PC.' });
  expect(screen.getByRole('status')).toHaveTextContent('This browser was disconnected at Study PC.');
  await userEvent.click(screen.getByRole('button', { name: 'Connect again' }));
  expect(comeBack).toHaveBeenCalledOnce();
});
