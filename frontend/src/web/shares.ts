/* Shared chats for Primnox Web: asked of Primnox's server as the signed-in person. On the desktop the PC's backend asks (account/admin_proxy.py).
 * What goes is sealed already (lib/shareChat.ts); the key never comes this way. */
import type { Share } from '../lib/shareChat';
import { inTime, said } from './said';

export class SharesError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}
export type NewShare = { id: string; conversation_id: string; body: unknown; days: number | null };
export interface SharesApi {
  list(): Promise<Share[]>;
  make(s: NewShare): Promise<{ id: string; expires_at: string | null }>;
  /** The same link, with a newer copy in it. */
  change(id: string, body: unknown): Promise<void>;
  stop(id: string): Promise<void>;
  stopOf(conversationId: string): Promise<void>;
}

export function httpSharesApi(base: string, accessToken: () => Promise<string>, f: typeof fetch = (...a) => fetch(...a)): SharesApi {
  const call = async <T>(method: string, path: string, body?: unknown): Promise<T> => {
    const res = await f(`${base}/shares${path}`, {
      method, signal: inTime(), headers: { authorization: `Bearer ${await accessToken()}`, ...(body === undefined ? {} : { 'content-type': 'application/json' }) },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    const json = (await res.json().catch(() => ({}))) as { error?: string };
    if (!res.ok) throw new SharesError(res.status, said(json, 'Primnox’s server refused that. Try again.'));
    return json as T;
  };
  return {
    list: async () => (await call<{ shares?: Share[] }>('GET', '')).shares ?? [],
    make: (s) => call('POST', '', s),
    change: async (id, body) => void (await call('PUT', `/${encodeURIComponent(id)}`, { body })),
    stop: async (id) => void (await call('DELETE', `/${encodeURIComponent(id)}`)),
    stopOf: async (id) => void (await call('DELETE', `/of/${encodeURIComponent(id)}`)),
  };
}

export function memorySharesApi(): SharesApi {
  let list: Share[] = [];
  return {
    list: async () => [...list],
    async make(s) {
      const made = { id: s.id, conversation_id: s.conversation_id, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), expires_at: s.days === null ? null : new Date(Date.now() + s.days * 86_400_000).toISOString() };
      list = [made, ...list];
      return { id: made.id, expires_at: made.expires_at };
    },
    async change(id) {
      list = list.map((x) => (x.id === id ? { ...x, updated_at: new Date().toISOString() } : x));
    },
    async stop(id) {
      list = list.filter((x) => x.id !== id);
    },
    async stopOf(id) {
      list = list.filter((x) => x.conversation_id !== id);
    },
  };
}
