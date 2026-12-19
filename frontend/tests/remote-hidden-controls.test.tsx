import { describe, expect, it, vi } from 'vitest';
import { screen } from '@testing-library/react';

/* A browser using a PC (web/remote/) shows the desktop's own Settings, but
   what remote/policy.py keeps on the PC isn't offered there: it would only be
   refused. platform.ts reads the choice once at load, so it is stood in. */
vi.mock('../src/lib/platform', () => ({ IN_BROWSER: true, IS_REMOTE: true, IS_WEB: false }));

import { api } from '../src/lib/crs';
import { AccountTab } from '../src/app/settings/AccountTab';
import { makeAccount, renderWithAccount } from './account-helpers';

describe('Settings › Account from a browser using a PC', () => {
  it('shows the PC’s account but not signing out, GitHub, backup or the beta switches', async () => {
    const remote = vi.spyOn(api, 'remoteControl');
    renderWithAccount(<AccountTab />, makeAccount());
    expect(screen.getByText('Ada Lovelace')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sign out' })).toBeNull();
    expect(screen.queryByText('GitHub for backup')).toBeNull();
    expect(screen.queryByText('Encrypted backup')).toBeNull();
    expect(await screen.findByText(/can only be changed on the PC/)).toBeInTheDocument();
    // The switch isn't even asked about: it is refused from here.
    expect(remote).not.toHaveBeenCalled();
  });
});
