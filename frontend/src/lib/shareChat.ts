/* Sharing a chat by a link: a copy, sealed here with a key made for it alone. The copy goes to Primnox's server, which can't read it; the
 * key is in the link, after the "#", which a browser never sends (web/server/src/shares.ts), and is kept by the app it was made in: the PC's
 * database (account/shares.py) or the sealed settings (web/backend.ts). So the link can be copied again and renewed there, and nowhere else.
 *
 * What was said goes in, and nothing else: no thinking, no steps, no files or their names, no memory, no name of whose chat it is. */
import { openJSON, sealJSON, b64ToBytes, bytesToB64, randomBytes, isSealed, type Sealed } from '../../../web/client/src/crypto';
import { API, errorText } from './crs';

export const WEB_APP = 'https://tester.primnox.tech/';
export type SharedTurn = { you: string; primnox: string; at?: number };
export type SharedChat = { v: 1; title: string; made: number; turns: SharedTurn[] };
export type ShareLink = { id: string; key: string };
export type What = 'all' | 'last';
/** `key` and `what` are there where the link was made. */
export type Share = { id: string; conversation_id: string; created_at: string; updated_at?: string; expires_at: string | null; key?: string; what?: What };

type Turn = {
  userText: string;
  assistantText: string;
  createdAt?: number;
  questions?: ReadonlyArray<{ question: string; answered?: string | null; answeredText?: string | null; options?: ReadonlyArray<{ id: string; label: string }> }>;
  notes?: ReadonlyArray<{ text: string }>;
  assets?: ReadonlyArray<{ sent?: boolean }>;
};

const MOST_TURNS = 2000;
const url = (b: Uint8Array) => bytesToB64(b).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const bytes = (s: string) => b64ToBytes(s.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (s.length % 4)) % 4));
const aad = (id: string) => `primnox/share/v1/${id}`;
const keyOf = (key: string, use: KeyUsage) => crypto.subtle.importKey('raw', bytes(key) as unknown as BufferSource, 'AES-GCM', false, [use]);

/** What others will see of it. A message or a reply that was only files says that, and not which. */
export function chatToShare(title: string, turns: ReadonlyArray<Turn>, now = Date.now()): SharedChat {
  const said = turns.map((t) => {
    const asked = (t.questions ?? []).flatMap((q) => {
      const answer = q.answeredText || q.options?.find((o) => o.id === q.answered)?.label;
      return answer ? [`${q.question}\n${answer}`] : [];
    });
    const files = (t.assets ?? []).some((a) => a.sent !== false);
    const you = [t.userText.trim() || (files ? '(Sent a file)' : ''), ...asked, ...(t.notes ?? []).map((n) => n.text.trim())].filter(Boolean).join('\n\n');
    const made = (t.assets ?? []).some((a) => a.sent === false);
    return { you, primnox: t.assistantText.trim() || (made ? '(Made a file)' : ''), ...(t.createdAt ? { at: t.createdAt } : {}) };
  });
  return { v: 1, title: title.trim() && title !== 'New Chat' ? title.trim() : 'A chat with Primnox', made: now, turns: said.filter((t) => t.you || t.primnox) };
}

async function ask<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await fetch(`${API}/web/shares${path}`, { method, ...(body === undefined ? {} : { headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }) });
  const got = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof got?.detail === 'string' ? got.detail : 'The chat couldn’t be shared. Try again.');
  return got as T;
}

export const linkOf = (s: { id: string; key: string }, page = WEB_APP): string => `${page}?share=${s.id}#${s.key}`;

/** Seals it, sends it, and gives the link's number and key. `days` null: until it is stopped. */
export async function makeShare(conversationId: string, chat: SharedChat, days: number | null, what: What = 'all'): Promise<Share & { key: string }> {
  const id = url(randomBytes(16));
  const key = url(randomBytes(32));
  const body = await sealJSON(await keyOf(key, 'encrypt'), chat, aad(id));
  const made = await ask<{ expires_at: string | null }>('POST', '', { id, conversation_id: conversationId, body, days, key, what });
  remember([...sharedHere().filter((x) => x !== conversationId), conversationId]);
  const now = new Date().toISOString();
  return { id, key, what, conversation_id: conversationId, created_at: now, updated_at: now, expires_at: made.expires_at };
}

/** The same link, with the chat as it is now. Its time stays as it was. */
export async function renewShare(share: { id: string; key: string }, chat: SharedChat, what: What): Promise<void> {
  await ask('PUT', `/${share.id}`, { body: await sealJSON(await keyOf(share.key, 'encrypt'), chat, aad(share.id)), what });
}

export const listShares = async (): Promise<Share[]> => (await ask<{ shares?: Share[] }>('GET', '')).shares ?? [];
export const stopShare = (id: string): Promise<unknown> => ask('DELETE', `/${encodeURIComponent(id)}`);
/* Which chats were shared from here, by number. The server stops a synced chat's links itself when the chat is deleted; for one that is only
 * on this PC it has to be told, and it isn't told of a chat that was never shared. */
const SHARED = 'pnx.shared';
const sharedHere = (): string[] => {
  try {
    const got: unknown = JSON.parse(localStorage.getItem(SHARED) ?? '[]');
    return Array.isArray(got) ? got.filter((x): x is string => typeof x === 'string') : [];
  } catch {
    return [];
  }
};
const remember = (ids: string[]) => {
  try {
    localStorage.setItem(SHARED, JSON.stringify(ids.slice(-500)));
  } catch {
    /* then only Settings can stop it */
  }
};
/** With a chat that is deleted. Not reached: it stays in the list, to be stopped in Settings. */
export function stopSharesOf(conversationId: string): void {
  const ids = sharedHere();
  if (!ids.includes(conversationId)) return;
  ask('DELETE', `/of/${encodeURIComponent(conversationId)}`).then(() => remember(ids.filter((x) => x !== conversationId)), () => undefined);
}

/** Is this page's address a shared chat's? "broken": it was one, and its end is missing, as when it was copied without it. */
export function readShareLink(at: Pick<Location, 'search' | 'hash'>): ShareLink | 'broken' | null {
  const id = new URLSearchParams(at.search).get('share');
  if (id === null) return null;
  const key = at.hash.replace(/^#/, '');
  return /^[A-Za-z0-9_-]{22}$/.test(id) && /^[A-Za-z0-9_-]{43}$/.test(key) ? { id, key } : 'broken';
}

/** Somebody else's words: taken only in the shape that is known. */
function checked(raw: unknown): SharedChat {
  const c = (raw ?? {}) as Partial<SharedChat>;
  if (c.v !== 1 || !Array.isArray(c.turns)) throw new Error('This chat was shared from a newer Primnox. Load the page again.');
  const text = (v: unknown) => (typeof v === 'string' ? v : '');
  return {
    v: 1,
    title: text(c.title).slice(0, 200) || 'A chat with Primnox',
    made: Number.isFinite(c.made) ? Number(c.made) : 0,
    turns: c.turns.slice(0, MOST_TURNS).map((t) => ({ you: text(t?.you), primnox: text(t?.primnox), ...(Number.isFinite(t?.at) ? { at: Number(t.at) } : {}) })),
  };
}

export async function openShare(base: string, link: ShareLink, f: typeof fetch = (...a) => fetch(...a)): Promise<SharedChat> {
  let r: Response;
  try {
    r = await f(`${base}/shares/${link.id}`, { referrerPolicy: 'no-referrer', signal: AbortSignal.timeout(75_000) });
  } catch {
    throw new Error('Primnox’s server doesn’t answer. Check your connection and try again.');
  }
  const got = (await r.json().catch(() => ({}))) as { body?: Sealed; error?: string };
  if (!r.ok || !isSealed(got.body)) throw new Error(got.error ?? 'Primnox’s server doesn’t answer. Try again in a minute.');
  let said: unknown;
  try {
    said = await openJSON(await keyOf(link.key, 'decrypt'), got.body, aad(link.id));
  } catch {
    throw new Error('This link can’t open the chat. A part of it is missing or was changed: ask for it again.');
  }
  return checked(said);
}

export async function reportShare(base: string, link: ShareLink, f: typeof fetch = (...a) => fetch(...a)): Promise<void> {
  const r = await f(`${base}/shares/${link.id}/report`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ key: link.key }) });
  if (!r.ok) throw new Error(((await r.json().catch(() => ({}))) as { error?: string }).error ?? 'That didn’t work. Try again in a minute.');
}

export const shareError = (e: unknown): string => errorText(e, 'The chat couldn’t be shared. Try again.');
