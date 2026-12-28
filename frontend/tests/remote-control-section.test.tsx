import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api, type RemoteControl } from '../src/lib/crs';
import { RemoteControlSection, describe as say } from '../src/app/settings/RemoteControlSection';
import { makeAccount, renderWithAccount } from './account-helpers';

/* Settings › Account › Remote control on the PC (backend remote/routes.py). */

const view = (over: Partial<RemoteControl> = {}, conn: Partial<RemoteControl['connection']> = {}): RemoteControl => ({
  enabled: false,
  signed_in: true,
  name: 'Study PC',
  server: 'https://main-2ubb.onrender.com',
  ...over,
  connection: { state: 'off', error: null, online_since: null, browsers_connected: 0, browsers: [], ...conn },
});

describe('RemoteControlSection', () => {
  it('turns remote control on from its switch', async () => {
    vi.spyOn(api, 'remoteControl').mockResolvedValue(view());
    const on = vi.spyOn(api, 'setRemoteControl').mockResolvedValue(view({ enabled: true }, { state: 'online' }));
    renderWithAccount(<RemoteControlSection />, makeAccount());
    const sw = await screen.findByRole('switch', { name: 'Use this PC from Primnox Web' });
    await userEvent.click(sw);
    expect(on).toHaveBeenCalledWith(true);
    expect(await screen.findByText('On. Open Primnox Web, signed in to this account, to use this PC.')).toBeInTheDocument();
  });

  it("can't be turned on before signing in, and says why", async () => {
    vi.spyOn(api, 'remoteControl').mockResolvedValue(view({ signed_in: false }));
    renderWithAccount(<RemoteControlSection />, makeAccount());
    expect(await screen.findByRole('switch', { name: 'Use this PC from Primnox Web' })).toBeDisabled();
    expect(screen.getByText(/Sign in to your Primnox account above first/)).toBeInTheDocument();
  });

  it('renames the PC and shows a refusal as a sentence', async () => {
    vi.spyOn(api, 'remoteControl').mockResolvedValue(view({ enabled: true }, { state: 'online' }));
    const rename = vi.spyOn(api, 'renameRemotePc').mockRejectedValue(new Error('The keychain is locked.'));
    renderWithAccount(<RemoteControlSection />, makeAccount());
    const box = await screen.findByRole('textbox', { name: 'This PC’s name in Primnox Web' });
    await userEvent.clear(box);
    await userEvent.type(box, 'Desk');
    await userEvent.click(screen.getByRole('button', { name: 'Rename' }));
    expect(rename).toHaveBeenCalledWith('Desk');
    await waitFor(() => expect(screen.getByText('The keychain is locked.')).toBeInTheDocument());
  });

  it('lists who is using the PC, and sends one off or all', async () => {
    const at = new Date();
    at.setHours(9, 40, 0, 0);
    const phone = { id: 'lnk_1', name: 'Chrome on Android', since: at.getTime() / 1000 };
    const laptop = { id: 'lnk_2', name: 'Firefox on Windows', since: at.getTime() / 1000 + 60 };
    vi.spyOn(api, 'remoteControl').mockResolvedValue(view({ enabled: true }, { state: 'online', browsers_connected: 2, browsers: [phone, laptop] }));
    const off = vi
      .spyOn(api, 'disconnectRemoteBrowsers')
      .mockResolvedValue(view({ enabled: true }, { state: 'online', browsers_connected: 1, browsers: [laptop] }));
    renderWithAccount(<RemoteControlSection />, makeAccount());
    const rows = await screen.findAllByRole('listitem');
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringMatching(/^Chrome on AndroidConnected since 9:40/),
      expect.stringMatching(/^Firefox on WindowsConnected since 9:41/),
    ]);
    expect(screen.getByRole('button', { name: 'Disconnect all' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /^Disconnect Chrome on Android, connected since 9:40/ }));
    expect(off).toHaveBeenCalledWith('lnk_1');
    await waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(1));
    // With one left its own button is enough.
    expect(screen.queryByRole('button', { name: 'Disconnect all' })).toBeNull();
  });
});

describe('what the status line says', () => {
  it('names how many browsers are using the PC', () => {
    expect(say(view({ enabled: true }, { state: 'online', browsers_connected: 1 })).text).toBe('On. One browser is using this PC now.');
    expect(say(view({ enabled: true }, { state: 'online', browsers_connected: 3 })).text).toBe('On. 3 browsers are using this PC now.');
  });

  it('passes on the connector’s own sentence while it reconnects', () => {
    const s = say(view({ enabled: true }, { state: 'connecting', error: 'Primnox Web’s server can’t be reached. Primnox keeps trying.' }));
    expect(s.tone).toBe('warn');
    expect(s.text).toMatch(/keeps trying/);
    expect(say(view()).text).toBe('Off. Primnox Web can’t see this PC.');
  });
});
