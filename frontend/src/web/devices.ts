/* Settings › Account › Signed-in devices, for Primnox Web: every device signed in to this account,
 * and signing one out. Primnox's server keeps the list (web/server/src/devices.ts); this asks it as the
 * signed-in person. On the desktop the PC's backend asks instead (account/admin_proxy.py). The local
 * mock gets a made-up list. */
import { inTime, said } from './said';

export type Device = {
  id: string;
  kind: 'desktop' | 'browser' | 'other';
  name: string;
  signed_in_at: string;
  last_used_at: string | null;
  this_device: boolean;
};

export class DevicesError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export interface DevicesApi {
  list(): Promise<Device[]>;
  signOut(id: string): Promise<void>;
  signOutOthers(): Promise<number>;
}

export function httpDevicesApi(base: string, accessToken: () => Promise<string>, f: typeof fetch = (...a) => fetch(...a)): DevicesApi {
  const call = async <T>(method: string, path: string): Promise<T> => {
    const res = await f(`${base}${path}`, { method, signal: inTime(), headers: { authorization: `Bearer ${await accessToken()}` } });
    const json = (await res.json().catch(() => ({}))) as { error?: string };
    if (!res.ok) throw new DevicesError(res.status, said(json, 'Primnox’s server didn’t take that. Try again.'));
    return json as T;
  };
  return {
    list: async () => (await call<{ devices: Device[] }>('GET', '/account/devices')).devices ?? [],
    signOut: async (id) => {
      await call('DELETE', `/account/devices/${encodeURIComponent(id)}`);
    },
    signOutOthers: async () => (await call<{ signed_out: number }>('POST', '/account/devices/sign-out-others')).signed_out ?? 0,
  };
}

export function memoryDevicesApi(): DevicesApi {
  const day = 86_400_000;
  let list: Device[] = [
    { id: 'this', kind: 'browser', name: 'This browser', signed_in_at: new Date(Date.now() - day).toISOString(), last_used_at: new Date().toISOString(), this_device: true },
    { id: 'pc', kind: 'desktop', name: 'Primnox on Studio PC', signed_in_at: new Date(Date.now() - 9 * day).toISOString(), last_used_at: new Date(Date.now() - 3600_000).toISOString(), this_device: false },
    { id: 'phone', kind: 'browser', name: 'Chrome on Android', signed_in_at: new Date(Date.now() - 30 * day).toISOString(), last_used_at: new Date(Date.now() - 6 * day).toISOString(), this_device: false },
  ];
  return {
    async list() {
      return list.map((d) => ({ ...d }));
    },
    async signOut(id) {
      if (list.find((d) => d.id === id)?.this_device) throw new DevicesError(409, 'That’s the device you’re using. Use Sign out to sign it out.');
      list = list.filter((d) => d.id !== id);
    },
    async signOutOthers() {
      const n = list.filter((d) => !d.this_device).length;
      list = list.filter((d) => d.this_device);
      return n;
    },
  };
}
