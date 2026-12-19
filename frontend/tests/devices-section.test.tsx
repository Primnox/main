import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { DevicesSection, ago } from '../src/app/settings/DevicesSection';
import { WEB_API, WebBackend } from '../src/web/backend';
import { memoryDevicesApi, type Device } from '../src/web/devices';
import { memoryKV } from '../src/web/store';
import { makeAccount, renderWithAccount } from './account-helpers';

/* Settings › Account › Signed-in devices, for every user (server: web/server/src/devices.ts). */

const now = Date.now();
const list = (): Device[] => [
  { id: 'phone', kind: 'browser', name: 'Chrome on Android', signed_in_at: new Date(now - 30 * 86_400_000).toISOString(), last_used_at: new Date(now).toISOString(), this_device: true },
  { id: 'pc', kind: 'desktop', name: 'Primnox on Cyanexani', signed_in_at: new Date(now - 9 * 86_400_000).toISOString(), last_used_at: new Date(now - 3 * 3_600_000).toISOString(), this_device: false },
  { id: 'old', kind: 'browser', name: 'Firefox on Windows', signed_in_at: new Date(now - 60 * 86_400_000).toISOString(), last_used_at: new Date(now - 40 * 86_400_000).toISOString(), this_device: false },
];

function serve(devices: Device[], over: Record<string, () => Response> = {}) {
  const calls: string[] = [];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) => {
    const key = `${init?.method ?? 'GET'} ${String(url).replace(/^https?:\/\/[^/]+/, '')}`;
    calls.push(key);
    if (over[key]) return over[key]();
    if (key === 'GET /web/devices') return new Response(JSON.stringify({ devices }));
    if (key.startsWith('DELETE /web/devices/')) return new Response(JSON.stringify({ ok: true }));
    if (key === 'POST /web/devices/sign-out-others') return new Response(JSON.stringify({ signed_out: devices.length - 1 }));
    return new Response('{}', { status: 404 });
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe('Signed-in devices', () => {
  it('lists every device, marks this one, and says when each was last used', async () => {
    serve(list());
    renderWithAccount(<DevicesSection />, makeAccount());
    const rows = await screen.findAllByRole('listitem');
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining('Chrome on Android'),
      expect.stringContaining('Primnox on Cyanexani'),
      expect.stringContaining('Firefox on Windows'),
    ]);
    expect(within(rows[0]!).getByText('This device')).toBeInTheDocument();
    expect(within(rows[0]!).queryByRole('button')).toBeNull();          // this one is signed out with Sign out above
    expect(within(rows[1]!).getByText(/Last used 3 h ago/)).toBeInTheDocument();
  });

  it('signs out one device and says what happens to it', async () => {
    const calls = serve(list());
    renderWithAccount(<DevicesSection />, makeAccount());
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out Primnox on Cyanexani' }));
    expect(calls).toContain('DELETE /web/devices/pc');
    expect(await screen.findByText(/Primnox on Cyanexani is signed out. It stops working within a minute/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sign out Primnox on Cyanexani' })).toBeNull();
  });

  it('signs out everywhere else only after a second yes', async () => {
    const calls = serve(list());
    renderWithAccount(<DevicesSection />, makeAccount());
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out everywhere else' }));
    expect(calls).not.toContain('POST /web/devices/sign-out-others');
    expect(screen.getByText('Sign out all 2 other devices? This one stays signed in.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Sign them out' }));
    expect(calls).toContain('POST /web/devices/sign-out-others');
    expect(await screen.findByText('2 other devices are signed out.')).toBeInTheDocument();
    expect(screen.getAllByRole('listitem')).toHaveLength(1);
  });

  it('shows a refusal in words', async () => {
    serve(list(), { 'DELETE /web/devices/pc': () => new Response(JSON.stringify({ detail: 'That device is already signed out.' }), { status: 404 }) });
    renderWithAccount(<DevicesSection />, makeAccount());
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out Primnox on Cyanexani' }));
    expect(await screen.findByText('That device is already signed out.')).toBeInTheDocument();
  });

  it('with only this device there is nothing else to sign out', async () => {
    serve(list().slice(0, 1));
    renderWithAccount(<DevicesSection />, makeAccount());
    await screen.findAllByRole('listitem');
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Sign out everywhere else' })).toBeNull());
  });

  it('says times the way people do', () => {
    expect(ago(new Date(now - 30_000).toISOString(), now)).toBe('just now');
    expect(ago(new Date(now - 5 * 60_000).toISOString(), now)).toBe('5 min ago');
    expect(ago(new Date(now - 26 * 3_600_000).toISOString(), now)).toBe('yesterday');
    expect(ago(null, now)).toBe('a while ago');
  });
});

describe('Primnox Web answers the devices calls itself', () => {
  const call = (b: WebBackend, method: string, path: string) => b.handle(method, new URL(WEB_API + path), undefined);

  it('lists, signs out one, refuses this one, and signs out the rest', async () => {
    const b = new WebBackend({ kv: memoryKV(), devices: memoryDevicesApi() });
    const first = (await call(b, 'GET', '/web/devices')).json as { devices: Device[] };
    expect(first.devices).toHaveLength(3);
    expect((await call(b, 'DELETE', '/web/devices/this')).status).toBe(409);
    expect((await call(b, 'DELETE', '/web/devices/pc')).status).toBe(200);
    expect(((await call(b, 'POST', '/web/devices/sign-out-others')).json as { signed_out: number }).signed_out).toBe(1);
    expect(((await call(b, 'GET', '/web/devices')).json as { devices: Device[] }).devices.map((d) => d.id)).toEqual(['this']);
  });

  it('without an account there is nothing to show', async () => {
    const b = new WebBackend({ kv: memoryKV() });
    expect((await call(b, 'GET', '/web/devices')).status).toBe(404);
  });
});
