import { afterEach, expect, it } from 'vitest';
import { act, screen } from '@testing-library/react';
import { RemoteBar } from '../src/web/remote/RemoteBar';
import { setUsing } from '../src/web/remote/hub';
import type { RemoteBackend, RemoteState } from '../src/web/remote/backend';
import { makeAccount, renderWithAccount } from './account-helpers';

/* The bar across a tab that is using a PC (web/remote/RemoteBar.tsx). */
afterEach(() => act(() => setUsing(null)));

const using = (status: RemoteState) => act(() => setUsing({ status, subscribe: () => () => undefined } as unknown as RemoteBackend));

it('keeps the reason on screen while it tries again', () => {
  renderWithAccount(<RemoteBar />, makeAccount());
  using({ state: 'connecting', name: 'Study PC', message: null });
  expect(screen.getByRole('status')).toHaveTextContent('Connecting to Study PC…');
  using({ state: 'connecting', name: 'Study PC', message: 'That PC isn’t online.' });
  expect(screen.getByRole('status')).toHaveTextContent('That PC isn’t online.');
  using({ state: 'online', name: 'Study PC', message: null });
  expect(screen.getByRole('status')).toHaveTextContent('You’re using Study PC. Everything here runs on it.');
});
