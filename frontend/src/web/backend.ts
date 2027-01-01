/* Primnox Web's backend, running in the page.

   The desktop interface talks to its backend in two ways only: `fetch` to
   lib/crs.ts's API address, and one WebSocket at `${API}/ws`. The web build
   points API at WEB_API (an address that never resolves) and install()
   answers both here, with the same routes and shapes as backend/primnox2.
   So the interface is the desktop's own code, unchanged: every change made
   to it reaches the web build with no port.

   A route this backend doesn't have answers 501 with a sentence in
   `detail`, which the interface already shows as-is (lib/crs.ts `json`).
   Coding, desktop control and local models stay desktop-only (D10). */

import { ModelRouter, type ChatMessage } from '../../../web/client/src/model';
import type { Attachment } from '../../../web/client/src/model/types';
import { AdminError, type AdminApi, type Limits, type Role } from './admin';
import { openChats } from './adminChats';
import { RANGES } from './adminTrends';
import { DevicesError, type DevicesApi } from './devices';
import type { Job, Made, MadeFile } from './python';
import { onMachine, type MachineApi } from './python/machine';
import { WHERE, askWhere } from './python/where';
import { FILES_PROMPT, ScriptStream, namedIn } from './python/script';
import { LOOK_PROMPT, LookStream, MOST_LOOKS, aboutPage, inWords, pictureName, type PagesApi } from './pages/look';
import { SharesError, type SharesApi } from './shares';
import { applyEdits, editsIn } from '../lib/patchText';
import { FileMissing, Files, FilesFull, KEEP_VERSIONS, MAX_FILE_BYTES, isOffice, kindOf, madeKind, readBytes, toBase64, type FileMeta } from './files';
import { EventBus, FakeSocket } from './bus';
import { toModelProfile } from './profiles';
import { CreditsError, type CreditsApi } from './beta';
import { unanswered } from './said';
import { markedAside } from './marked';
import { DeleteError } from './deleteAccount';
import { TESTER_PROFILE_NAME, limitMessage, type TesterUsage } from '../../../web/client/src/model/testerCredit';
import {
  ARTIFACT_PROMPT,
  ArtifactStream,
  KINDS,
  MAX_CONTENT_BYTES,
  MAX_DATA_BYTES,
  artifactContext,
  titleOf,
  bytesOf,
  cardOf,
  current,
  fit,
  fullOf,
  kindOf as artifactKindOf,
  newArtifactId,
  rowOf,
  type ArtifactBlock,
  type ArtifactKind,
  type ArtifactRec, BY_HAND, SITTING_MS } from './artifacts';
import { cleanName, due, firstWordsOf, type Giver, MOST_ASKED, nothingYet, ROOM, RULES, type Said, script } from './naming';
import { cardsPrompt } from './cardsPrompt';
import { LAYOUT, SENT, SIZE } from './writingPrompt';
import { cardsInWords } from '../app/cards';
import { skillPrompt } from './skills';
import { sameHost } from '../lib/sameHost';
import { matcher, searchPhrase, searchTerms } from '../lib/searchWords';
import type { MessageQuery, MessageSort } from '../lib/crs';
import { WebMemory } from './memory';
import { neverKept } from './memory/lasting';
import { erasedAt, KEEP_DAYS, LONGEST, standing, wordsOf, type Fact } from './memory/store';
import { findMessages, type ChatToSearch } from './findMessages';
import { hear } from '../app/teamSaid';
import { isHere, isPublicModel, type IncognitoCount } from './beta';
import { isOpenRouter, webSearchPrompt, withWebSearch } from '../../../web/client/src/model/webSearch';
export { toModelProfile };
import { WebStore, type ChatStore, type ConversationRow, type FolderRow, type KV, type ProfileRow, type RemoteChange, type TurnRow } from './store';

export const WEB_API = 'https://backend.primnox.invalid';

const NOT_ON_WEB = 'That isn’t available in Primnox Web yet. It works in the Primnox desktop app.';
const DEFAULT_TITLE = 'New Chat';
/** A message past this can't be stored (512 KB sealed), so it is turned away while its words are still in the box. */
const MAX_MESSAGE_BYTES = 400_000;

const FINISHED = new Set(['completed', 'failed', 'cancelled']);
/** A reply on another device that has said nothing for this long is taken as left behind. */
const FOREIGN_QUIET_MS = 150_000;
const CHECKPOINT_MS = 1000;
/** How long to wait before a reply's words are next saved in this browser, `writing` ms into it. A refresh loses what
 *  came since the last save, and the first save used to be a whole second in: refreshing before that lost every word
 *  (18 of 30 tries). So: at once, then a little less often each time, then every second. */
export const checkpointGap = (writing: number) => Math.min(CHECKPOINT_MS, Math.max(100, writing / 2));

/** This browser, so a reply it started and never finished can be told from one another device is writing. */
const DEVICE = (() => {
  try {
    const had = localStorage.getItem('primnox.device');
    if (had) return had;
    const id = crypto.randomUUID();
    localStorage.setItem('primnox.device', id);
    return id;
  } catch {
    return 'this-page';
  }
})();
const turnLock = (tid: string) => `pnx-turn-${tid}`;
/** Whether some open tab of this browser is running the reply. The browser drops a closed page's locks itself. */
async function runningHere(tid: string): Promise<boolean> {
  const held = await navigator.locks?.query().catch(() => null);
  return !!held?.held?.some((l) => l.name === turnLock(tid));
}
const TITLE_MAX = 60;
/** Tokens more for a model that thinks before it writes: cut off in a thought there is no answer. */
const ROOM_TO_THINK = 2000;

/** "Shorter", "More detail" and "Simpler" under a reply (desktop: cognition/drift.py ADJUST_NOTES). */
const ADJUST_NOTES = {
  shorter:
    'The user wants a shorter reply to this message: well under half the length you would normally give, keeping only what they need.',
  longer:
    'The user wants more detail in the reply to this message: go deeper, with the reasons, the steps and an example where one helps.',
  simpler:
    'The user wants a simpler reply to this message: everyday words, short sentences, no jargon, as you would explain it to someone new to the subject.',
} as const;

/** Settings › General › Instructions for every chat, as the desktop sends them
 *  (context/service.py _personal_block). They were saved here and never sent. */
export function personal(text: unknown): string {
  const t = typeof text === 'string' ? text.trim().slice(0, 4000) : '';
  return t ? `\n\nThe user's instructions for every chat. Follow them unless the user's message says otherwise:\n${t}` : '';
}

/** What they want to be called (context/service.py _called). */
export function called(name: unknown): string {
  const t = typeof name === 'string' ? name.replace(/\s+/g, ' ').trim().slice(0, 40) : '';
  return t ? `\n\nThe user asked to be called "${t}", unless they have said otherwise since. Use it now and then, where a friend would, not in every reply.` : '';
}

const FOLDER_INSTRUCTIONS_MAX = 8000;

/** A project's own instructions (desktop: context/service.py _project_block). */
export function forProject(text: unknown): string {
  const t = typeof text === 'string' ? text.trim().slice(0, FOLDER_INSTRUCTIONS_MAX) : '';
  return t ? `\n\nThe user's instructions for this project. Follow them in this chat:\n${t}` : '';
}

type Req = { method: string; path: string; query: URLSearchParams; body: any };
type Handler = (req: Req, params: Record<string, string>) => Promise<unknown> | unknown;

export class HttpError extends Error {
  constructor(readonly status: number, readonly detail: string) {
    super(detail);
  }
}

export type BackendOptions = {
  /** No account: chats kept in this browser (WebStore on this KV). */
  kv?: KV;
  /** Signed in: the encrypted, synced account (engine/engine.ts). */
  store?: ChatStore;
  /** Who is signed in, and how to sign out. */
  account?: { email(): string | null; signOut(): Promise<void>; erase?(email: string): Promise<void> };
  /** The optional personal passphrase (engine/session.ts). */
  encryption?: { mode(): 'standard' | 'passphrase'; setPassphrase(p: string): Promise<{ mnemonic: string }> };
  /** Injected in tests; the real one streams from the person's provider. */
  router?: Pick<ModelRouter, 'stream'>;
  /** How long a chat has to be quiet before it is read for memory. */
  quietMs?: number;
  /** Whether chats are named by their model (naming.ts). The app says so (start.ts); a test that counts what a model is asked doesn't. */
  names?: boolean;
  /** Token batching for live delivery, as web/client's turn driver. */
  flushMs?: number;
  /** After sign-out; the page reloads to the sign-in screen. */
  onSignedOut?: () => void;
  /** A tester's beta-credit spend per window (server: GET /model-key/usage); null when they have none. */
  testerUsage?: () => Promise<TesterUsage | null>;
  /** Attachments, sealed and stored (files.ts). Without it, files can't be attached. */
  files?: Files;
  /** Roles and the admin dashboard (admin.ts). */
  admin?: AdminApi;
  /** Settings › Account › Signed-in devices (devices.ts). */
  devices?: DevicesApi;
  /** What runs a reply's script (python/index.ts), for tests, where there is no browser to run it in. */
  maker?: (job: Job) => Promise<Made>;
  /** Primnox's own computer for it (python/machine.ts), asked first by whoever chose it. */
  machine?: MachineApi;
  /** What opens web pages for a chat (pages/look.ts). */
  pages?: PagesApi;
  /** Chats shared by a link (shares.ts). */
  shares?: SharesApi;
  /** Email someone a link that signs them in (an invitation). */
  sendSignInLink?: (email: string) => Promise<void>;
  /** The beta condition (BetaNotice.tsx): whether to show it, and that it was. */
  betaNotice?: { needed(): Promise<boolean>; seen(): Promise<void> };
  /** Asking for AI credits (server: credits.ts). */
  credits?: CreditsApi;
  /** Try the beta credit again when there is no model to answer with; returns
   *  why it failed in words for the person, or null. */
  claimCredit?: (refused?: string) => Promise<string | null>;
  /** How a reply on beta credit went, with no text in it (server: turn_stats). */
  reportTurn?: (stat: {
    model: string;
    /** The model that actually answered, as the provider named it. */
    served_model: string | null;
    input_tokens: number | null;
    output_tokens: number | null;
    first_token_ms: number | null;
    total_ms: number | null;
    status: 'completed' | 'failed' | 'cancelled';
    error_code: string | null;
  }) => void;
  /** An incognito reply, for the day's totals of everybody's together: never with an account or a chat (beta.ts). */
  countIncognito?: (count: IncognitoCount) => void;
  /** Switched off for everybody by Primnox's team (app/teamSaid.ts). */
  rests?: (part: 'sync' | 'credits') => boolean;
};

export class WebBackend {
  readonly store: ChatStore;
  readonly bus = new EventBus();
  readonly memory: WebMemory;
  private router: Pick<ModelRouter, 'stream'>;
  private running = new Map<string, AbortController>();
  private routes: { method: string; pattern: RegExp; keys: string[]; fn: Handler }[] = [];
  private ready: Promise<void>;
  private flushMs: number;
  private account: BackendOptions['account'];
  private encryption: BackendOptions['encryption'];
  private onSignedOut: (() => void) | undefined;
  private testerUsage: BackendOptions['testerUsage'];
  private files: Files | undefined;
  private admin: AdminApi | undefined;
  private devices: DevicesApi | undefined;
  private maker: BackendOptions['maker'];
  private machine: MachineApi | undefined;
  private pages: PagesApi | undefined;
  private shares: SharesApi | undefined;
  private sendSignInLink: BackendOptions['sendSignInLink'];
  private betaNotice: BackendOptions['betaNotice'];
  private credits: BackendOptions['credits'];
  private reportTurn: BackendOptions['reportTurn'];
  private countIncognito: BackendOptions['countIncognito'];
  private rests: NonNullable<BackendOptions['rests']>;
  private claimCredit: BackendOptions['claimCredit'];

  constructor(opts: BackendOptions) {
    this.admin = opts.admin;
    this.names = !!opts.names;
    this.devices = opts.devices;
    this.maker = opts.maker;
    this.machine = opts.machine;
    this.pages = opts.pages;
    this.shares = opts.shares;
    this.sendSignInLink = opts.sendSignInLink;
    this.betaNotice = opts.betaNotice;
    this.credits = opts.credits;
    this.reportTurn = opts.reportTurn;
    this.countIncognito = opts.countIncognito;
    this.rests = opts.rests ?? (() => false);
    this.claimCredit = opts.claimCredit;
    this.testerUsage = opts.testerUsage;
    this.files = opts.files;
    this.account = opts.account;
    this.encryption = opts.encryption;
    this.onSignedOut = opts.onSignedOut;
    this.store = opts.store ?? new WebStore(opts.kv!);
    this.router = opts.router ?? new ModelRouter();
    this.flushMs = opts.flushMs ?? 300;
    this.memory = new WebMemory({
      store: this.store,
      quietMs: opts.quietMs,
      ask: (profile) => (system, user, maxTokens) => this.oneAnswer(profile, system, user, maxTokens),
      written: (f) => {
        if (f.conversation_id) this.bus.emit(f.conversation_id, f.turn_id, 'memory.written', { memory_id: f.id, text: f.text, category: 'personal', provenance: f.provenance });
      },
    });
    this.ready = this.store.load();
    if (typeof window !== 'undefined' && opts.store) {
      document.addEventListener('visibilitychange', () => document.visibilityState === 'hidden' && this.memory.leaving());
      // Out of the way of the first screen, and in one tab of them.
      const later = () => void this.memory.open_().catch(() => undefined);
      void this.ready.then(() => setTimeout(() => (navigator.locks ? void navigator.locks.request('pnx-memory', { ifAvailable: true }, (l) => (l ? this.memory.open_().catch(() => undefined) : undefined)) : later()), 20_000), () => undefined);
    }
    this.store.onRemote?.((e) => this.remote(e));
    // A tab that closed mid-reply can't say so; the ones still open notice.
    if (typeof window !== 'undefined' && opts.store) setInterval(() => void this.sweep(), 15_000);
    this.defineRoutes();
  }

  /* Another tab or device changed something: tell the open interface what
     the desktop backend would have. The rail re-reads the list on
     conversation.titled (app/data/useChat.ts). */
  private remote(e: RemoteChange) {
    if (e.type === 'list') {
      this.bus.emit(null, null, 'conversation.titled', {});
      return;
    }
    if (e.type === 'stop') {
      this.running.get(e.tid)?.abort();
      return;
    }
    if (e.type === 'gone') {
      window.dispatchEvent(new CustomEvent('primnox:chat-gone', { detail: e.cid }));
      return;
    }
    const { cid, prev, next } = e;
    this.heard.set(next.turn_id, Date.now());
    if (this.running.has(next.turn_id)) return; // this page is the one streaming it
    const done = (s?: string) => s === 'completed' || s === 'failed' || s === 'cancelled';
    if (done(prev?.status)) return;
    const tid = next.turn_id;
    if (!prev) {
      this.bus.emit(cid, tid, 'turn.created', {
        user_message: { text: next.user_message.text },
        assets: next.assets ?? [],
        retry_of: next.retry_of,
        turn: { id: tid, seq_in_conversation: next.seq },
      });
    }
    const before = prev?.assistant_message?.text ?? '';
    const after = next.assistant_message?.text ?? '';
    if (!done(next.status)) {
      if (next.status !== (prev?.status ?? 'queued')) this.bus.emit(cid, tid, 'turn.status', { status: next.status });
      if (after.length > before.length && after.startsWith(before)) this.bus.emit(cid, tid, 'token', { text: after.slice(before.length) });
      return;
    }
    if (next.status === 'completed') this.bus.emit(cid, tid, 'turn.completed', { assistant_message: { text: after } });
    else if (next.status === 'failed')
      this.bus.emit(cid, tid, 'turn.failed', next.error ?? { code: 'error', message: 'The reply stopped with an error.', retryable: true });
    else this.bus.emit(cid, tid, 'turn.cancelled', { partial_text: after });
  }

  /** When another tab or device last said something about a reply. */
  private heard = new Map<string, number>();

  /** Replies nothing is writing any more (the page was closed or reloaded mid-reply)
   *  are ended, with the words they got to and a way to ask again. They stayed on
   *  "Thinking…" for good, and Stop had nothing to stop. */
  private async settleLeftBehind(list: TurnRow[], stopping?: string): Promise<void> {
    for (const t of list) {
      if (FINISHED.has(t.status) || this.running.has(t.turn_id)) continue;
      const quiet = Date.now() - Math.max(t.user_message.created_at, this.heard.get(t.turn_id) ?? 0);
      const alive = (await runningHere(t.turn_id)) || (t.origin !== DEVICE && quiet < FOREIGN_QUIET_MS);
      if (alive && t.turn_id !== stopping) continue;
      if (FINISHED.has(t.status) || this.running.has(t.turn_id)) continue; // settled while asking
      if (alive) {
        this.store.stopTurn?.(t.turn_id);
        continue;
      }
      t.status = 'failed';
      t.error = {
        code: 'interrupted',
        message: 'Primnox was closed or reloaded before this reply finished. Try again to get all of it.',
        retryable: true,
      };
      await this.store.saveTurn(t).catch(() => undefined);
      this.bus.emit(t.conversation_id, t.turn_id, 'turn.failed', t.error);
    }
  }

  private async sweep() {
    for (const cid of this.store.conversations.keys()) {
      const open = this.store.peekTurns(cid);
      if (open.some((t) => !FINISHED.has(t.status))) await this.settleLeftBehind(open);
    }
  }

  /** Provider keys: this browser's store, or the vault when signed in. */
  private async saveProfiles() {
    try {
      await this.store.saveProfiles();
    } catch {
      throw new HttpError(503, 'Your models couldn\u2019t be saved to your account. Check your connection, then try again.');
    }
  }

  // ── routing ────────────────────────────────────────────────────────────
  private on(method: string, path: string, fn: Handler) {
    const keys: string[] = [];
    const pattern = new RegExp(
      '^' + path.replace(/\{(\w+)\}/g, (_, k) => (keys.push(k), '([^/]+)')) + '$',
    );
    this.routes.push({ method, pattern, keys, fn });
  }

  async handle(method: string, url: URL, body: any): Promise<{ status: number; json: unknown; raw?: Response }> {
    await this.ready;
    const path = url.pathname.replace(/\/+$/, '') || '/';
    for (const r of this.routes) {
      if (r.method !== method) continue;
      const m = r.pattern.exec(path);
      if (!m) continue;
      const params: Record<string, string> = {};
      r.keys.forEach((k, i) => (params[k] = decodeURIComponent(m[i + 1]!)));
      try {
        const out = await r.fn({ method, path, query: url.searchParams, body }, params);
        // A file's bytes, sent as they are.
        if (out instanceof Response) return { status: out.status, json: null, raw: out };
        return { status: 200, json: out };
      } catch (e) {
        // lib/crs.ts friendlyError shows a 400's own sentence only when it has a code.
        if (e instanceof HttpError)
          return { status: e.status, json: { detail: e.status === 400 ? { code: 'invalid', message: e.detail } : e.detail } };
        return { status: 500, json: { detail: 'Something went wrong in Primnox Web. Try again.' } };
      }
    }
    // Logged in development so the routes the interface still needs are easy to find.
    if (import.meta.env?.DEV) console.debug(`[primnox web] not on web: ${method} ${path}`);
    return { status: 501, json: { detail: NOT_ON_WEB } };
  }

  // ── the routes ─────────────────────────────────────────────────────────
  private defineRoutes() {
    this.on('GET', '/health', () => ({
      ok: true,
      crs: '1.0-web',
      head: this.bus.current(),
      model: this.activeProfile()?.model ?? null,
      sandbox: null,
      sandbox_warming: false,
      node: false,
      tools: [],
      web: true,
    }));

    // Phase 1: this browser is the account. Phase 2 answers from Supabase Auth
    // (web/client/src/auth) and the encrypted vault.
    // Settings › Privacy & Security: your own passphrase is optional.
    this.on('GET', '/web/encryption', () => {
      if (!this.encryption) throw new HttpError(404, 'Sign in to Primnox to use a passphrase.');
      return { mode: this.encryption.mode() };
    });
    this.on('POST', '/web/encryption', async ({ body }) => {
      if (!this.encryption) throw new HttpError(404, 'Sign in to Primnox to use a passphrase.');
      const pass = String(body?.passphrase ?? '');
      if (pass.length < 8) throw new HttpError(400, 'Use at least 8 characters.');
      if (this.encryption.mode() === 'passphrase') throw new HttpError(409, 'Your own passphrase is already on.');
      try {
        return { words: (await this.encryption.setPassphrase(pass)).mnemonic };
      } catch {
        throw new HttpError(503, 'Your passphrase couldn\u2019t be saved. Check your connection, then try again. Nothing changed.');
      }
    });
    // Settings › Account › People (admins and managers): roles, on Primnox's server.
    const admin = async <T,>(fn: (a: AdminApi) => Promise<T>): Promise<T> => {
      if (!this.admin) throw new HttpError(404, 'Sign in to Primnox to see this.');
      try {
        return await fn(this.admin);
      } catch (e) {
        if (e instanceof AdminError) throw new HttpError(e.status, e.message);
        const { status, words } = unanswered(e);
        throw new HttpError(status, words);
      }
    };
    // handle() has already decoded the path parameter.
    const person = (p: Record<string, string>) => p.email ?? '';
    this.on('GET', '/web/admin/me', async () => ({
      // No answer isn't "no role": the page asks again (web/staff.ts).
      role: this.admin ? await admin((a) => a.me()) : null,
      email: this.account?.email()?.toLowerCase() ?? null,
    }));
    this.on('GET', '/web/admin/overview', () => admin((a) => a.overview()));
    this.on('GET', '/web/admin/server', () => admin((a) => a.server()));
    this.on('GET', '/web/admin/trends', ({ query }) => admin((a) => a.trends(RANGES.find((d) => String(d) === query.get('days')) ?? 30)));
    this.on('PUT', '/web/admin/controls', async ({ body }) => {
      const said = await admin((a) => a.setControls({ notice: body?.notice ?? null, off: Array.isArray(body?.off) ? body.off : [] }));
      void hear();
      return said;
    });
    this.on('GET', '/web/admin/people', async () => ({ people: await admin((a) => a.people()) }));
    this.on('GET', '/web/admin/people/{email}', (_r, p) => admin((a) => a.person(person(p))));
    this.on('PUT', '/web/admin/people/{email}', async ({ body }, p) => {
      const role = (body?.role ?? null) as Role | null;
      await admin((a) => a.setRole(person(p), role));
      return { email: person(p).trim().toLowerCase(), role };
    });
    this.on('PUT', '/web/admin/people/{email}/credit', async ({ body }, p) => {
      const change: { paused?: boolean; limits?: Partial<Limits> } = {};
      if (typeof body?.paused === 'boolean') change.paused = body.paused;
      if (body?.limits && typeof body.limits === 'object') change.limits = body.limits as Partial<Limits>;
      await admin((a) => a.setCredit(person(p), change));
      return { ok: true };
    });
    this.on('POST', '/web/admin/people/{email}/fresh-key', async (_r, p) => {
      await admin((a) => a.freshKey(person(p)));
      return { ok: true };
    });
    this.on('POST', '/web/admin/invite', async ({ body }) => {
      const email = String(body?.email ?? '').trim().toLowerCase();
      const role = body?.role as Role;
      await admin((a) => a.invite(email, role));
      if (body?.send_link === false || !this.sendSignInLink) return { email, role, sent: false };
      try {
        await this.sendSignInLink(email);
        return { email, role, sent: true };
      } catch (e) {
        const m = e instanceof Error ? e.message : '';
        // The role is given either way; only the email didn't go.
        throw new HttpError(
          503,
          /rate|seconds|too many/i.test(m)
            ? `${email} has the role, but the sign-in email wasn\u2019t sent: Primnox\u2019s mail sender only allows a few emails an hour. They can still make an account at tester.primnox.tech with this email.`
            : `${email} has the role, but the sign-in email didn\u2019t go. They can still make an account at tester.primnox.tech with this email.`,
        );
      }
    });
    this.on('POST', '/web/admin/docs', async () => ({ url: await admin((a) => a.docsLink()) }));
    this.on('GET', '/web/admin/requests', async () => ({ requests: await admin((a) => a.requests()) }));
    this.on('POST', '/web/admin/requests/{id}', async ({ body }, p) => {
      await admin((a) => a.answer(p.id ?? '', body?.approve === true));
      return { ok: true };
    });
    this.on('GET', '/web/admin/log', async ({ query }) => ({ log: await admin((a) => a.log(Number(query.get('before') ?? 0) || undefined)) }));
    this.on('GET', '/web/admin/people/{email}/chats', async (_r, p) => ({
      chats: await admin(async (a) => openChats(await a.chats(person(p)))),
    }));

    // Settings › Account › Signed-in devices: every device on this account, on Primnox's server.
    const devices = async <T,>(fn: (d: DevicesApi) => Promise<T>): Promise<T> => {
      if (!this.devices) throw new HttpError(404, 'Sign in to Primnox to see your devices.');
      try {
        return await fn(this.devices);
      } catch (e) {
        if (e instanceof DevicesError) throw new HttpError(e.status, e.message);
        const { status, words } = unanswered(e);
        throw new HttpError(status, words);
      }
    };
    this.on('GET', '/web/devices', async () => ({ devices: await devices((d) => d.list()) }));
    this.on('DELETE', '/web/devices/{id}', async (_r, p) => {
      await devices((d) => d.signOut(p.id ?? ''));
      return { ok: true };
    });
    this.on('POST', '/web/devices/sign-out-others', async () => ({ signed_out: await devices((d) => d.signOutOthers()) }));

    // Chats shared by a link (lib/shareChat.ts). What goes to the server is named, one by one: the key of each stays in the sealed settings,
    // so that this person's other browsers can copy the link too.
    const shares = async <T,>(fn: (s: SharesApi) => Promise<T>): Promise<T> => {
      if (!this.shares) throw new HttpError(404, 'Sign in to Primnox to share a chat.');
      try {
        return await fn(this.shares);
      } catch (e) {
        if (e instanceof SharesError) throw new HttpError(e.status, e.message);
        const { status, words } = unanswered(e);
        throw new HttpError(status, words);
      }
    };
    type Kept = { key: string; what: 'all' | 'last'; conversation_id: string };
    const kept = () => (this.store.settings['shares.keys'] ?? {}) as Record<string, Kept>;
    const keep = async (next: Record<string, Kept>) => {
      this.store.settings['shares.keys'] = next;
      await this.store.saveSettings();
    };
    const part = (v: unknown): 'all' | 'last' => (v === 'last' ? 'last' : 'all');
    this.on('GET', '/web/shares', async () => ({ shares: (await shares((s) => s.list())).map((s) => (kept()[s.id] ? { ...s, key: kept()[s.id]!.key, what: kept()[s.id]!.what } : s)) }));
    this.on('POST', '/web/shares', async ({ body }) => {
      const [id, conversation_id] = [String(body?.id ?? ''), String(body?.conversation_id ?? '')];
      const made = await shares((s) => s.make({ id, conversation_id, body: body?.body, days: body?.days ?? null }));
      if (typeof body?.key === 'string') await keep({ ...kept(), [id]: { key: body.key, what: part(body.what), conversation_id } });
      return made;
    });
    this.on('PUT', '/web/shares/{id}', async ({ body }, p) => {
      const id = p.id ?? '';
      await shares((s) => s.change(id, body?.body));
      const was = kept()[id];
      if (was && was.what !== part(body?.what)) await keep({ ...kept(), [id]: { ...was, what: part(body?.what) } });
      return { ok: true };
    });
    this.on('DELETE', '/web/shares/{id}', async (_r, p) => {
      await shares((s) => s.stop(p.id ?? ''));
      if (kept()[p.id ?? '']) await keep(Object.fromEntries(Object.entries(kept()).filter(([id]) => id !== p.id)));
      return { ok: true };
    });
    this.on('DELETE', '/web/shares/of/{id}', async (_r, p) => {
      await shares((s) => s.stopOf(p.id ?? ''));
      const left = Object.entries(kept()).filter(([, k]) => k.conversation_id !== p.id);
      if (left.length !== Object.keys(kept()).length) await keep(Object.fromEntries(left));
      return { ok: true };
    });
    this.on('PUT', '/web/admin/shares/{id}', ({ body }, p) => admin((a) => a.settleShare(p.id ?? '', body?.down === true)));

    // The beta condition, shown once to people on beta credit (BetaNotice.tsx).
    this.on('GET', '/web/beta/notice', async () => ({ show: this.betaNotice ? await this.betaNotice.needed().catch(() => false) : false }));
    this.on('POST', '/web/beta/notice', async () => {
      await this.betaNotice?.seen();
      return { ok: true };
    });

    // Settings › Account: whether there are AI credits, when a break ends, and what became of a request. Never how much was used.
    const credit = async () => {
      const [u, mine] = await Promise.all([this.testerUsage ? this.testerUsage() : null, this.credits ? this.credits.mine().catch(() => null) : null]);
      return { has: !!u || !!mine?.has, paused_until: u?.pausedUntil ?? null, request: mine?.request ?? null, can_ask: !!mine?.can_ask, in_use: true };
    };
    this.on('GET', '/web/beta-credit', credit);
    this.on('POST', '/web/beta-credit/request', async ({ body }) => {
      if (!this.credits) throw new HttpError(404, 'Sign in to Primnox to ask for AI credits.');
      try {
        await this.credits.ask(String(body?.note ?? '').slice(0, 500));
      } catch (e) {
        if (e instanceof CreditsError) throw new HttpError(e.status, e.message);
        const { status, words } = unanswered(e);
        throw new HttpError(status, words);
      }
      return credit();
    });
    this.on('POST', '/account/signout', async () => {
      await this.account?.signOut();
      this.onSignedOut?.();
      return { state: 'signed_out', user: null, pending: null };
    });
    // Settings › Account › Delete account (deleteAccount.ts). It starts the page again itself.
    this.on('POST', '/web/account/delete', async ({ body }) => {
      if (!this.account?.erase) throw new HttpError(404, 'Sign in to Primnox to delete your account.');
      try {
        await this.account.erase(String(body?.email ?? ''));
      } catch (e) {
        if (e instanceof DeleteError) throw new HttpError(e.status, e.message);
        const { status, words } = unanswered(e);
        throw new HttpError(status, words);
      }
      return { ok: true };
    });
    this.on('GET', '/account', () => ({
      state: 'signed_in',
      user: { name: null, email: this.account?.email() ?? null, avatar_url: null, provider: this.account ? 'email' : 'web' },
      // Saved in this browser, so the desktop's "couldn't save to the keychain" warning doesn't apply.
      credentials_saved: true,
      pending: null,
      former_backup: null,
      beta: { checkin: false, stats: false, escrow: false, escrow_withdraw_pending: false, escrow_pushed_at: null, escrow_error: null, escrow_warning: '' },
    }));

    // The tool catalogue is a desktop feature: empty here.
    this.on('GET', '/tools', () => ({ tools: [] }));
    this.on('GET', '/turns/{id}/executions', () => ({ executions: [] }));
    this.on('GET', '/models/health', () => ({ circuits: [], chain: [], attempts_allowed: 1 }));
    this.on('GET', '/models/capabilities', () => ({ providers: [] }));

    // Unsent composer text (app/data/draftStore.ts). The interface never sends
    // one for an incognito chat.
    this.on('GET', '/drafts', () => ({ drafts: { ...this.store.drafts } }));
    this.on('PUT', '/drafts/{id}', async ({ body }, { id }) => {
      const text = typeof body?.text === 'string' ? body.text : '';
      if (text.trim()) this.store.drafts[id] = text;
      else delete this.store.drafts[id];
      await this.store.saveDrafts();
      return { ok: true };
    });

    this.on('GET', '/conversations', ({ query }) => ({
      conversations: this.listConversations(query.get('archived') === 'true'),
      folders: this.listFolders(),
    }));
    // Projects (desktop: chat/turns.py folders), sealed and synced like everything else.
    const folderNamed = (name: unknown) => {
      const v = typeof name === 'string' ? name.trim().slice(0, 120) : '';
      if (!v) throw new HttpError(400, 'Give the project a name.');
      return v;
    };
    const savedFolder = (write: Promise<void>) =>
      write.catch(() => {
        throw new HttpError(503, 'Your project couldn’t be saved to your account. Check your connection, then try again.');
      });
    const folder = (id: string) => {
      const f = this.store.folders.get(id);
      if (!f) throw new HttpError(404, 'That project no longer exists. It may have been deleted.');
      return f;
    };
    this.on('GET', '/folders', () => ({ folders: this.listFolders() }));
    this.on('POST', '/folders', async ({ body }) => {
      const f: FolderRow = { id: `folder_${crypto.randomUUID()}`, name: folderNamed(body?.name), created_at: Date.now(), instructions: '' };
      await savedFolder(this.store.saveFolder(f));
      return { ...f, conversation_count: 0 };
    });
    this.on('PATCH', '/folders/{id}', async ({ body }, { id }) => {
      const next = { ...folder(id) };
      if (body?.name !== undefined) next.name = folderNamed(body.name);
      if (typeof body?.instructions === 'string') {
        const text = body.instructions.trim();
        if (text.length > FOLDER_INSTRUCTIONS_MAX)
          throw new HttpError(400, `Project instructions can be at most ${FOLDER_INSTRUCTIONS_MAX.toLocaleString('en')} characters.`);
        next.instructions = text;
      }
      await savedFolder(this.store.saveFolder(next));
      return next;
    });
    this.on('DELETE', '/folders/{id}', async (_r, { id }) => {
      folder(id);
      await savedFolder(this.store.deleteFolder(id));
      // Its chats are kept and go back to the main list (listConversations does that
      // already for a project that is gone; this writes it down).
      for (const c of this.store.conversations.values()) {
        if (c.folder_id !== id) continue;
        c.folder_id = null;
        await this.store.saveConversation(c).catch(() => undefined);
      }
      return { id, deleted: true };
    });
    this.on('GET', '/conversations/waiting', () => ({ waiting: [] }));
    this.on('POST', '/conversations', async ({ body }) => {
      const now = Date.now();
      const row: ConversationRow = {
        id: `conv_${crypto.randomUUID()}`,
        title: (typeof body?.title === 'string' && body.title.trim()) || DEFAULT_TITLE,
        created_at: now,
        updated_at: now,
        pinned_at: null,
        archived_at: null,
        folder_id: null,
        incognito: !!body?.incognito,
        memory_off: !!body?.memory_off,
        turn_count: 0,
      };
      this.store.conversations.set(row.id, row);
      await this.store.saveConversation(row);
      return row;
    });
    this.on('PATCH', '/conversations/{id}', async ({ body }, { id }) => {
      const c = this.conversation(id);
      if (typeof body?.title === 'string') {
        c.title = body.title.trim().slice(0, TITLE_MAX) || DEFAULT_TITLE;
        c.named = 'person'; // theirs, and no model's to change
      }
      if ('pinned' in (body ?? {})) c.pinned_at = body.pinned ? Date.now() : null;
      if ('archived' in (body ?? {})) c.archived_at = body.archived ? Date.now() : null;
      if ('memory_off' in (body ?? {})) c.memory_off = !!body.memory_off;
      if ('folder_id' in (body ?? {})) {
        if (body.folder_id && c.incognito) throw new HttpError(400, 'Incognito chats can’t be moved into a project.');
        c.folder_id = body.folder_id ? folder(String(body.folder_id)).id : null;
      }
      await this.store.saveConversation(c);
      return { ...c };
    });
    this.on('POST', '/conversations/{id}/name', async (_r, { id }) => {
      const c = this.conversation(id);
      if (c.incognito) throw new HttpError(409, 'An incognito chat isn’t named by a model: nothing about it goes anywhere.');
      const said = this.saidIn(await this.store.turnsOf(id));
      if (!said.some((s) => s.who === 'person')) throw new HttpError(409, 'There is nothing in this chat to name it by yet.');
      const answer = await this.oneAnswer(this.ranOn.get(id) ?? null, RULES, script(said), ROOM);
      if (answer === null) throw new HttpError(409, 'The model didn’t answer, so the name stays as it is. Try again in a moment.');
      const name = cleanName(answer);
      if (!name) throw new HttpError(409, 'The model found nothing to name this chat by yet.');
      await this.nameTo(c, name);
      return { id, title: c.title };
    });
    this.on('DELETE', '/conversations/{id}', async (_r, { id }) => {
      for (const t of await this.store.turnsOf(id)) this.running.get(t.turn_id)?.abort();
      for (const a of [...this.store.artifacts.values()]) if (a.conversation_id === id) await this.store.deleteArtifact(a.id).catch(() => undefined);
      await this.store.deleteConversation(id);
      return { ok: true, id };
    });
    this.on('GET', '/conversations/{id}/history', async (_r, { id }) => {
      const c = this.store.conversations.get(id);
      if (!c) return { turns: [], head: this.bus.current(), gone: true };
      const list = await this.store.turnsOf(id);
      await this.settleLeftBehind(list);
      return {
        turns: list.map(publicTurn),
        head: this.bus.current(),
        incognito: c.incognito,
        memory_off: c.memory_off,
      };
    });
    this.on('GET', '/conversations/{id}/feedback', async (_r, { id }) => ({
      feedback: Object.fromEntries((this.store.conversations.has(id) ? await this.store.turnsOf(id) : []).filter((t) => t.feedback).map((t) => [t.turn_id, t.feedback])),
    }));
    this.on('PUT', '/turns/{id}/feedback', async ({ body }, { id }) => {
      const found = await this.findTurn(id);
      if (!found) throw new HttpError(404, 'That message no longer exists. It may have been deleted.');
      const rating = body?.rating === 1 || body?.rating === -1 ? (body.rating as 1 | -1) : null;
      found.turn.feedback = rating === null ? null : { rating, reason: typeof body?.reason === 'string' ? body.reason.slice(0, 500) : null };
      await this.store.saveTurn(found.turn);
      return { feedback: found.turn.feedback };
    });
    /* Margin notes (desktop: chat/margin.py). They are part of their turn, so they are sealed, synced,
       copied and deleted with it. */
    const NOTE_GONE = 'That note no longer exists. It may have been deleted.';
    const noteText = (body: any): string => {
      const text = typeof body?.text === 'string' ? body.text.trim() : '';
      if (!text) throw new HttpError(400, 'Write something in the note first.');
      if (text.length > 4000) throw new HttpError(400, 'A margin note can be 4,000 characters long at most. For more than that, make a note in Notes.');
      return text;
    };
    const findNote = async (id: string): Promise<{ turn: TurnRow; note: NonNullable<TurnRow['margin']>[number] }> => {
      for (const cid of this.store.conversations.keys()) {
        for (const turn of await this.store.turnsOf(cid)) {
          const note = turn.margin?.find((n) => n.id === id);
          if (note) return { turn, note };
        }
      }
      throw new HttpError(404, NOTE_GONE);
    };
    this.on('GET', '/conversations/{id}/margin-notes', async (_r, { id }) => ({
      notes: (this.store.conversations.has(id) ? await this.store.turnsOf(id) : []).flatMap((t) => [...(t.margin ?? [])].sort((a, b) => a.at - b.at).map((n) => ({ ...n, turn_id: t.turn_id }))),
    }));
    this.on('POST', '/turns/{id}/margin-notes', async ({ body }, { id }) => {
      const found = await this.findTurn(id);
      if (!found || this.store.conversations.get(found.turn.conversation_id)?.incognito) throw new HttpError(404, 'Notes can only be written beside a saved reply. An incognito chat keeps nothing.');
      const text = noteText(body);
      const { at, size, of } = (body ?? {}) as { at?: unknown; size?: unknown; of?: unknown };
      if (![at, size, of].every(Number.isInteger) || (at as number) < 0 || (size as number) < 1 || (at as number) + (size as number) > (of as number)) throw new HttpError(400, 'Select the words the note is about, then try again.');
      if ((found.turn.margin?.length ?? 0) >= 100) throw new HttpError(400, 'This reply already has 100 notes. Delete one to add another.');
      const now = Date.now();
      const note = { id: `mnote_${crypto.randomUUID()}`, at: at as number, size: size as number, of: of as number, text, created_at: now, updated_at: now };
      found.turn.margin = [...(found.turn.margin ?? []), note];
      await this.store.saveTurn(found.turn);
      return { ...note, turn_id: id };
    });
    this.on('PATCH', '/margin-notes/{id}', async ({ body }, { id }) => {
      const text = noteText(body);
      const { turn, note } = await findNote(id);
      Object.assign(note, { text, updated_at: Date.now() });
      await this.store.saveTurn(turn);
      return { ...note, turn_id: turn.turn_id };
    });
    this.on('DELETE', '/margin-notes/{id}', async (_r, { id }) => {
      const { turn } = await findNote(id);
      turn.margin = turn.margin!.filter((n) => n.id !== id);
      await this.store.saveTurn(turn);
      return { id, deleted: true };
    });
    // An edit of an older message: a new chat holding what came before it, asking
    // the new words. The original isn't touched (desktop: chat/turns.py branch_before).
    const copyChat = async (found: { turn: TurnRow; list: TurnRow[] }, including: boolean): Promise<ConversationRow> => {
      const from = this.conversation(found.turn.conversation_id);
      if (from.incognito) throw new HttpError(400, 'Incognito chats can’t be branched.');
      const retried = new Set(found.list.map((t) => t.retry_of).filter(Boolean));
      const keep = found.list.filter((t) => ((including && t === found.turn) || (t.seq < found.turn.seq && !retried.has(t.turn_id))) && FINISHED.has(t.status));
      const now = Date.now();
      const c: ConversationRow = {
        ...from,
        id: `conv_${crypto.randomUUID()}`,
        title: titleFrom(`${from.title} (${including ? 'continued' : 'edited'})`),
        created_at: now,
        updated_at: now,
        pinned_at: null,
        archived_at: null,
        turn_count: 0,
      };
      this.store.conversations.set(c.id, c);
      await this.store.saveConversation(c);
      const into = await this.store.turnsOf(c.id);
      for (const [i, old] of keep.entries()) {
        const t: TurnRow = { ...structuredClone(old), turn_id: `turn_${crypto.randomUUID()}`, conversation_id: c.id, seq: i + 1, retry_of: null };
        // Notes of its own: with the same ids, deleting one here deleted it in the first chat.
        if (t.margin) t.margin = t.margin.map((n) => ({ ...n, id: `mnote_${crypto.randomUUID()}` }));
        into.push(t);
        await this.store.saveTurn(t);
      }
      c.turn_count = into.length;
      return c;
    };
    this.on('POST', '/turns/{id}/branch', async ({ body }, { id }) => {
      const text = String(body?.text ?? '').trim();
      if (!text) throw new HttpError(400, 'Type a message first.');
      const found = await this.findTurn(id);
      if (!found) throw new HttpError(404, 'That message no longer exists, so there is nothing to branch from.');
      const c = await copyChat(found, false);
      return this.createTurn(c.id, text, null, null, (found.turn.assets ?? []).map((a) => a.id));
    });
    // "Continue in a new chat": up to and including this reply, with nothing asked.
    this.on('POST', '/turns/{id}/fork', async (_r, { id }) => {
      const found = await this.findTurn(id);
      if (!found) throw new HttpError(404, 'That reply no longer exists, so there is nothing to continue from.');
      const c = await copyChat(found, true);
      await this.store.saveConversation(c);
      return { conversation_id: c.id };
    });
    this.on('POST', '/conversations/{id}/turns', ({ body }, { id }) =>
      this.createTurn(id, String(body?.text ?? ''), null, body?.model_profile, Array.isArray(body?.asset_ids) ? body.asset_ids : [], '', body?.marked),
    );
    this.on('DELETE', '/turns/{id}', async (_r, { id }) => {
      const ac = this.running.get(id);
      if (ac) ac.abort();
      else {
        // Running in another tab or device: ask it to stop. Running nowhere: end it.
        const found = await this.findTurn(id);
        if (found) await this.settleLeftBehind([found.turn], id);
      }
      return { ok: true, turn_id: id };
    });
    this.on('POST', '/turns/{id}/retry', async ({ body }, { id }) => {
      const found = await this.findTurn(id);
      if (!found) throw new HttpError(404, 'That message no longer exists. It may have been deleted.');
      const text = typeof body?.text === 'string' ? body.text : found.turn.user_message.text;
      return this.createTurn(
        found.turn.conversation_id,
        text,
        id,
        body?.model_profile,
        (found.turn.assets ?? []).map((a) => a.id),
        Object.keys(ADJUST_NOTES).includes(String(body?.adjust)) ? ADJUST_NOTES[body.adjust as keyof typeof ADJUST_NOTES] : '',
        body?.marked,
      );
    });

    this.defineFileRoutes();

    // ── Artifacts (artifacts.ts): the desktop's routes, over sealed records ──
    const art = (id: string) => {
      const a = this.store.artifacts.get(id);
      if (!a) throw new HttpError(404, 'That artifact no longer exists. It may have been deleted.');
      return a;
    };
    const titled = (t: unknown, fallback: string) => {
      const v = typeof t === 'string' ? t.replace(/\s+/g, ' ').trim().slice(0, 120) : '';
      return v || fallback;
    };
    const fits = (content: unknown): string => {
      if (typeof content !== 'string') throw new HttpError(400, 'An artifact needs its content.');
      if (bytesOf(content) > MAX_CONTENT_BYTES) throw new HttpError(413, 'That is too large for an artifact on the web: keep it under 200 KB.');
      return content;
    };
    const nextVersion = async (a: ArtifactRec, content: string, summary: string | null) => {
      const v = current(a).version + 1;
      const next = fit({ ...a, updated_at: Date.now(), versions: [...a.versions, { version: v, content, summary, turn_id: null, created_at: Date.now() }] });
      await this.store.saveArtifact(next);
      this.bus.emit(a.conversation_id, null, 'artifact.updated', { ...event(next), change: 'edited' });
      return next;
    };
    const event = (a: ArtifactRec) => ({ artifact_id: a.id, title: a.title, kind: a.kind, language: a.language, version: current(a).version });
    this.on('GET', '/artifacts', ({ query }) => {
      const q = (query.get('q') ?? '').toLowerCase().trim();
      const cid = query.get('conversation_id');
      const list = [...this.store.artifacts.values()]
        .filter((a) => (!cid || a.conversation_id === cid) && (!q || a.title.toLowerCase().includes(q)) && (query.get('pinned') !== 'true' || !!a.pinned_at))
        .sort((x, y) => y.updated_at - x.updated_at)
        .map((a) => rowOf(a, this.store.conversations.get(a.conversation_id)?.title));
      return { artifacts: list };
    });
    this.on('GET', '/artifacts/{id}', ({ query }, { id }) => fullOf(art(id), Number(query.get('version')) || undefined));
    this.on('PATCH', '/artifacts/{id}', async ({ body }, { id }) => {
      // Pinning is not a change to the artifact: its date stays, and no card is told.
      if (typeof body?.pinned === 'boolean') {
        const was = art(id);
        const kept = { ...was, pinned_at: body.pinned ? was.pinned_at ?? Date.now() : null };
        await this.store.saveArtifact(kept);
        if (body.title === undefined) return rowOf(kept);
      }
      const a = { ...art(id), title: titled(body?.title, art(id).title), updated_at: Date.now() };
      await this.store.saveArtifact(a);
      this.bus.emit(a.conversation_id, null, 'artifact.updated', { ...event(a), change: 'renamed' });
      return rowOf(a);
    });
    this.on('DELETE', '/artifacts/{id}', async (_r, { id }) => {
      const a = art(id);
      await this.store.deleteArtifact(id);
      this.bus.emit(a.conversation_id, null, 'artifact.deleted', { artifact_id: id });
      return { id, deleted: true };
    });
    this.on('POST', '/artifacts/{id}/restore', async ({ body }, { id }) => {
      const a = art(id);
      const old = a.versions.find((v) => v.version === Number(body?.version));
      if (!old) throw new HttpError(404, 'That version is no longer kept. Older versions are dropped once an artifact’s history gets large.');
      const next = await nextVersion(a, old.content, `restored v${old.version}`);
      return { id, version: current(next).version };
    });
    this.on('POST', '/artifacts/{id}/duplicate', async (_r, { id }) => {
      const a = art(id);
      const now = Date.now();
      const copy: ArtifactRec = {
        ...a,
        id: newArtifactId(),
        title: `${a.title} (copy)`.slice(0, 120),
        created_at: now,
        updated_at: now,
        versions: [{ ...current(a), version: 1, summary: null, turn_id: null, created_at: now }],
        data: undefined,
        pinned_at: null,
      };
      await this.store.saveArtifact(copy);
      this.bus.emit(copy.conversation_id, null, 'artifact.created', event(copy));
      return rowOf(copy);
    });
    this.on('PUT', '/artifacts/{id}/content', async ({ body }, { id }) => {
      const a = art(id);
      const content = fits(body?.content);
      const now = current(a);
      if (typeof body?.base === 'number') {
        // What has been typed so far, by someone still typing.
        if (body.base !== now.version) throw new HttpError(409, 'This was changed while you were typing.');
        if (content === now.content) return { version: now.version, unchanged: true };
        if (BY_HAND.includes(now.summary ?? '') && Date.now() - now.created_at < SITTING_MS) {
          const same = fit({ ...a, updated_at: Date.now(), versions: [...a.versions.slice(0, -1), { ...now, content }] });
          await this.store.saveArtifact(same);
          return { version: now.version, unchanged: false };
        }
      }
      if (content === current(a).content) return { version: current(a).version, unchanged: true };
      const next = await nextVersion(a, content, 'edited by you');
      return { version: current(next).version, unchanged: false };
    });
    this.on('GET', '/artifacts/{id}/data', (_r, { id }) => ({ data: { ...(art(id).data ?? {}) } }));
    this.on('PUT', '/artifacts/{id}/data', async ({ body }, { id }) => {
      const a = art(id);
      const raw = body?.data && typeof body.data === 'object' ? (body.data as Record<string, unknown>) : {};
      const data: Record<string, string> = {};
      for (const [k, v] of Object.entries(raw)) if (typeof v === 'string') data[k] = v;
      const bytes = bytesOf(JSON.stringify(data));
      if (bytes > MAX_DATA_BYTES) throw new HttpError(413, 'This page saved more than the web keeps for it (100 KB). Clear some of its data, then try again.');
      await this.store.saveArtifact({ ...a, data });
      return { bytes };
    });
    this.on('GET', '/web/files/where', async () => ({ on: !!this.machine && (await this.machine.on()), where: this.store.settings[WHERE] ?? null }));
    this.on('PUT', '/web/files/where', async ({ body }) => {
      if (body?.where !== 'primnox' && body?.where !== 'browser') throw new HttpError(400, 'Choose where files are made.');
      this.store.settings[WHERE] = body.where;
      await this.store.saveSettings();
      return { where: body.where };
    });
    // By the same Python as on the desktop, in the page's box (python/index.ts).
    this.on('GET', '/artifacts/{id}/export', async ({ query }, { id }) => {
      const a = art(id);
      const format = query.get('format') === 'pptx' ? 'pptx' : 'docx';
      if (a.kind !== 'markdown') throw new HttpError(400, 'Only documents can be saved as Word or PowerPoint.');
      const { asOffice } = await import('./python');
      const data = await asOffice(a.title, current(a).content, format, this.maker).catch((e) => {
        console.warn('[files]', e);
        throw new HttpError(503, `Your browser couldn’t make the ${format === 'docx' ? 'Word file' : 'slides'}. Check your connection and try again.`);
      });
      return new Response(data as unknown as BodyInit, { headers: { 'content-type': madeKind(`x.${format}`).mime } });
    });
    this.on('POST', '/conversations/{id}/artifacts', async ({ body }, { id }) => {
      const c = this.store.conversations.get(id);
      if (!c) throw new HttpError(404, 'That chat no longer exists. It may have been deleted.');
      if (c.incognito) throw new HttpError(400, 'Artifacts aren’t saved in an incognito chat, because it keeps nothing.');
      const content = fits(body?.content);
      const summary = body?.started ? 'started by you' : null;
      const kind: ArtifactKind = (KINDS as readonly string[]).includes(body?.kind) ? body.kind : artifactKindOf({}, content);
      const now = Date.now();
      const a: ArtifactRec = {
        id: newArtifactId(),
        conversation_id: id,
        title: titled(body?.title, 'Untitled'),
        kind,
        language: null,
        created_at: now,
        updated_at: now,
        versions: [{ version: 1, content, summary, turn_id: null, created_at: now }],
      };
      await this.store.saveArtifact(a);
      this.bus.emit(id, null, 'artifact.created', event(a));
      return { id: a.id, title: a.title };
    });

    this.on('GET', '/search', async ({ query }) => {
      const typed = query.get('q') ?? '';
      const terms = searchTerms(typed);
      if (!terms.length) return { conversations: [], documents: [], files: [] };
      const has = matcher(typed);
      const all = [...this.listConversations(false), ...this.listConversations(true)].filter((c) => !c.incognito);
      const conversations: { id: string; title: string; archived: boolean; snippet: string }[] = [];
      // Opened a few at a time: the words are decrypted here, in this browser, the first time they're searched.
      for (let i = 0; i < all.length && conversations.length < 50; i += 16) {
        const found = await Promise.all(
          all.slice(i, i + 16).map(async (c) => {
            const text = cardsInWords((await this.store.textOf?.(c.id)) ?? '');
            if (!has(`${c.title} ${text}`)) return null;
            const low = text.toLowerCase();
            const needle = [searchPhrase(typed), ...terms].find((n) => low.includes(n)) ?? '';
            const at = needle ? low.indexOf(needle) : -1;
            const from = Math.max(0, at - 40);
            const snippet = at < 0 ? '' : `${from ? '…' : ''}${text.slice(from, at + needle.length + 80).replace(/\s+/g, ' ').trim()}…`;
            return { id: c.id, title: c.title, archived: !!c.archived_at, snippet };
          }),
        );
        conversations.push(...found.filter((f): f is NonNullable<typeof f> => !!f));
      }
      return { conversations, documents: [], files: [] };
    });
    this.on('GET', '/search/messages', async ({ query }) => {
      const at = (name: string) => (query.get(name) === null ? undefined : Number(query.get(name)));
      const all = [...this.listConversations(false), ...this.listConversations(true)].filter((c) => !c.incognito);
      const chats: ChatToSearch[] = [];
      for (let i = 0; i < all.length; i += 16)
        chats.push(...(await Promise.all(all.slice(i, i + 16).map(async (c) => ({ id: c.id, title: c.title, archived: !!c.archived_at, pinned: !!c.pinned_at, turns: await this.store.turnsOf(c.id) })))));
      const places = query.getAll('place');
      return findMessages(chats, {
        q: query.get('q') ?? '', who: (query.get('who') as 'me' | 'primnox' | null) ?? undefined, kinds: query.getAll('kind') as ('chats' | 'code')[],
        places: places.length ? places : null, has: query.getAll('has') as MessageQuery['has'], after: at('after'), before: at('before'),
        pinned: query.get('pinned') === 'true', sort: (query.get('sort') as MessageSort | null) ?? 'new', offset: at('offset') ?? 0,
      });
    });

    // Models: the person's own provider profiles. Phase 1 keeps the key in this
    // browser's storage; phase 2 moves it into the encrypted vault.
    this.on('GET', '/models', () => this.describeProfiles());
    this.on('POST', '/models', async ({ body }) => {
      const name = String(body?.name ?? '').trim();
      if (!name) throw new HttpError(400, 'Give the model a name first.');
      const prev = this.store.profiles.find((p) => p.name === name);
      const row: ProfileRow = {
        name,
        base_url: String(body?.base_url ?? prev?.base_url ?? ''),
        api_type: body?.api_type === 'anthropic' ? 'anthropic' : 'openai',
        model: String(body?.model ?? prev?.model ?? ''),
        kind: String(body?.kind ?? prev?.kind ?? 'cloud'),
        api_key: typeof body?.api_key === 'string' && body.api_key ? body.api_key
          : prev && sameHost(prev.base_url, String(body?.base_url ?? prev.base_url)) ? prev.api_key : '',
      };
      this.store.profiles = [...this.store.profiles.filter((p) => p.name !== name), row];
      if (body?.activate || !this.store.activeProfile) this.store.activeProfile = name;
      await this.saveProfiles();
      return this.describeProfiles();
    });
    this.on('DELETE', '/models/{name}', async (_r, { name }) => {
      this.store.profiles = this.store.profiles.filter((p) => p.name !== name);
      if (this.store.activeProfile === name) this.store.activeProfile = this.store.profiles[0]?.name ?? null;
      await this.saveProfiles();
      return this.describeProfiles();
    });
    this.on('POST', '/models/{name}/activate', async (_r, { name }) => {
      if (!this.store.profiles.some((p) => p.name === name)) throw new HttpError(404, 'That model isn’t set up any more.');
      this.store.activeProfile = name;
      await this.saveProfiles();
      return this.describeProfiles();
    });
    this.on('POST', '/models/{name}/model', async ({ body }, { name }) => {
      const p = this.store.profiles.find((x) => x.name === name);
      if (!p) throw new HttpError(404, 'That model isn’t set up any more.');
      p.model = String(body?.model ?? p.model);
      await this.saveProfiles();
      return this.describeProfiles();
    });

    // Test a provider and list its models, from this page: the browser calls
    // the provider's own /models, as the desktop backend does from its machine.
    this.on('POST', '/models/test', ({ body }) =>
      probeProvider(String(body?.base_url ?? ''), String(body?.api_key ?? ''), body?.api_type === 'anthropic' ? 'anthropic' : 'openai'),
    );
    this.on('POST', '/models/test-all', async () => ({
      results: await Promise.all(
        this.store.profiles.map(async (p) => ({ ...(await probeProvider(p.base_url, p.api_key, p.api_type)), profile: p.name })),
      ),
    }));
    this.on('POST', '/models/discover-all', async () => {
      for (const p of this.store.profiles) {
        const r = await probeProvider(p.base_url, p.api_key, p.api_type);
        if (r.ok) p.models = r.models;
      }
      await this.saveProfiles();
      return this.describeProfiles();
    });
    this.on('POST', '/models/{name}/test', async (_r, { name }) => {
      const p = this.profileNamed(name);
      return { ...(await probeProvider(p.base_url, p.api_key, p.api_type)), profile: p.name };
    });
    this.on('POST', '/models/{name}/discover', async (_r, { name }) => {
      const p = this.profileNamed(name);
      const r = await probeProvider(p.base_url, p.api_key, p.api_type);
      if (!r.ok) throw new HttpError(502, r.error || 'The provider didn\u2019t list its models. Check the address and key.');
      p.models = r.models;
      await this.saveProfiles();
      return { ...this.describeProfiles(), found: r.models };
    });

    // ── memory (memory/) ──
    const row = ({ deleted_at: _d, turn_id: _t, ...f }: Fact) => ({ ...f, category: 'personal' });
    const words = (body: any): string => {
      const text = typeof body?.text === 'string' ? body.text.replace(/\s+/g, ' ').trim() : '';
      if (!text) throw new HttpError(400, 'Type what Primnox should remember.');
      if (text.length > LONGEST) throw new HttpError(400, `Keep it to one fact, ${LONGEST} characters at most.`);
      const why = neverKept(text);
      if (why) throw new HttpError(400, `That contains ${why}, and memory never keeps that kind of thing. Nothing was saved.`);
      return text;
    };
    const there = (id: string): Fact => {
      const f = this.store.memories.get(id);
      if (!f) throw new HttpError(404, 'That memory no longer exists. It may have been deleted.');
      return f;
    };
    this.on('GET', '/memories', ({ query }) => {
      const all = [...this.store.memories.values()];
      const asked = wordsOf(query.get('q') ?? '');
      const live = all.filter((f) => !f.deleted_at && asked.every((w) => f.text.toLowerCase().includes(w))).sort((a, b) => b.created_at - a.created_at);
      const total = standing(all).length;
      return { memories: live.map(row), stats: { total, forgotten: all.filter((f) => f.deleted_at).length, by_category: { personal: total } }, categories: ['personal'] };
    });
    this.on('POST', '/memories', async ({ body }) => {
      if (this.memory.paused()) throw new HttpError(400, 'Memory is paused, so nothing was saved. Turn it back on at the foot of this screen.');
      const text = words(body);
      return this.memory.keep(text, text, 'explicit', null, null);
    });
    this.on('GET', '/memories/forgotten', () => ({
      forgotten: [...this.store.memories.values()].filter((f) => f.deleted_at).sort((a, b) => b.deleted_at! - a.deleted_at!).map((f) => ({ id: f.id, text: f.text, at: f.deleted_at!, until: erasedAt(f) })),
      days: KEEP_DAYS,
    }));
    const erase = async (which: Fact[]) => {
      for (const f of which) await this.store.dropMemory(f.id);
      return { erased: which.length };
    };
    this.on('DELETE', '/memories/forgotten', () => erase([...this.store.memories.values()].filter((f) => f.deleted_at)));
    this.on('DELETE', '/memories/forgotten/{id}', async (_r, { id }) => {
      if (!there(id).deleted_at) throw new HttpError(404, 'That is erased already, or it was put back.');
      await erase([there(id)]);
      return { id, erased: true };
    });
    // The desktop learns these too; here the screen leaves them out.
    this.on('GET', '/memories/organised', () => ({ actions: [] }));
    this.on('GET', '/memories/likes', () => ({ likes: [], on: false }));
    this.on('GET', '/memories/lately', () => ({ lately: [], on: false }));
    this.on('GET', '/memories/quiet', () => ({ quiet: [] }));
    this.on('PATCH', '/memories/{id}', async ({ body }, { id }) => {
      const f = there(id);
      if (body?.restore) {
        await this.memory.restore(id);
        return { id, restored: true };
      }
      await this.store.saveMemory({ ...f, text: words(body), provenance: 'explicit', updated_at: Date.now() });
      return { id };
    });
    this.on('DELETE', '/memories/{id}', async (_r, { id }) => {
      if (!(await this.memory.forget(id))) throw new HttpError(404, 'That memory is forgotten already.');
      return { id, forgotten: true };
    });
    this.on('DELETE', '/memories', async () => {
      const going = [...this.store.memories.values()].filter((f) => !f.deleted_at);
      for (const f of going) await this.memory.forget(f.id);
      return { forgotten: going.length };
    });
    this.on('GET', '/conversations/{id}/remembered', (_r, { id }) => ({
      remembered: [...this.store.memories.values()].filter((f) => f.conversation_id === id && f.turn_id && !f.deleted_at).map((f) => ({ id: f.id, text: f.text, turn_id: f.turn_id })),
    }));
    // Only the switches the web has: kept with the other settings.
    const SWITCHES: Record<string, number> = { 'chat.smart_titles': 1, 'memory.paused': 0, 'memory.notice': 1, 'memory.sensitive': 0 };
    const switches = () => ({ tunables: Object.entries(SWITCHES).map(([key, otherwise]) => ({ key, value: Number(this.store.settings[key] ?? otherwise), default: otherwise })) });
    this.on('GET', '/tunables', switches);
    this.on('PATCH', '/tunables', async ({ body }) => {
      for (const [key, v] of Object.entries((body?.tunables ?? {}) as Record<string, unknown>)) if (key in SWITCHES) this.store.settings[key] = Number(v) ? 1 : 0;
      await this.store.saveSettings();
      return switches();
    });

    this.on('GET', '/settings', () => ({
      stored: { ...this.store.settings },
      effective: {},
      defaults: {},
      allowed: {},
      api_key_present: !!this.activeProfile()?.api_key,
      env_file: '',
      status: { model: this.activeProfile()?.model ?? '', sandbox: 'none', database: 'browser', schema_version: 1, privacy_model: '' },
    }));
    this.on('PATCH', '/settings', async ({ body }) => {
      Object.assign(this.store.settings, body?.settings ?? {});
      await this.store.saveSettings();
      return { stored: { ...this.store.settings }, rejected: {} };
    });
  }

  // ── chat ───────────────────────────────────────────────────────────────
  private listFolders() {
    const inside = this.listConversations(false);
    return [...this.store.folders.values()]
      .map((f) => ({ ...f, memory_off: f.memory_off ? 1 : 0, conversation_count: inside.filter((c) => c.folder_id === f.id).length }))
      .sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }));
  }

  private listConversations(archived: boolean): ConversationRow[] {
    // A chat whose project is gone (deleted on another device) belongs in the main
    // list: left as it was, the sidebar would show it nowhere.
    const all = [...this.store.conversations.values()]
      .filter((c) => !!c.archived_at === archived)
      .map((c) => (c.folder_id && !this.store.folders.has(c.folder_id) ? { ...c, folder_id: null } : c));
    const pinned = all.filter((c) => c.pinned_at).sort((a, b) => (a.pinned_at! - b.pinned_at!) || a.id.localeCompare(b.id));
    const rest = all.filter((c) => !c.pinned_at).sort((a, b) => (b.updated_at - a.updated_at) || b.id.localeCompare(a.id));
    return [...pinned, ...rest].map((c) => ({ ...c }));
  }

  private conversation(id: string): ConversationRow {
    const c = this.store.conversations.get(id);
    if (!c) throw new HttpError(404, 'That chat no longer exists. It may have been deleted.');
    return c;
  }

  private async findTurn(turnId: string): Promise<{ turn: TurnRow; list: TurnRow[] } | null> {
    for (const cid of this.store.conversations.keys()) {
      const list = await this.store.turnsOf(cid);
      const turn = list.find((t) => t.turn_id === turnId);
      if (turn) return { turn, list };
    }
    return null;
  }

  private profileNamed(name: string): ProfileRow {
    const p = this.store.profiles.find((x) => x.name === name);
    if (!p) throw new HttpError(404, 'That model isn\u2019t set up any more.');
    return p;
  }

  private activeProfile(name?: string | null): ProfileRow | undefined {
    const want = name || this.store.activeProfile;
    return this.store.profiles.find((p) => p.name === want) ?? this.store.profiles[0];
  }

  private describeProfiles() {
    return {
      profiles: this.store.profiles.map((p) => ({
        name: p.name,
        base_url: p.base_url,
        api_type: p.api_type,
        model: p.model,
        models: p.models ?? [],
        kind: p.kind,
        has_key: !!p.api_key,
        active: p.name === this.store.activeProfile,
      })),
      active: this.store.activeProfile,
      // Keys are kept by this browser; the desktop's "no OS keyring" warning doesn't apply.
      keyring: true,
      notes: {},
      favourites: [],
    };
  }

  // ── attachments (files.ts) ─────────────────────────────────────────────
  private defineFileRoutes() {
    const meta = (id: string) => {
      const f = this.store.files.find((x) => x.id === id);
      if (!f)
        throw new HttpError(404, FROM_A_PC.test(id) ? 'That file is on your PC, and only its name is here. Open this chat in the Primnox app there to see it.' : 'That file no longer exists. It may have been deleted.');
      return f;
    };
    const row = (f: FileMeta) => ({
      id: f.id,
      kind: f.kind,
      source: f.made ? 'tool_output' : 'upload',
      original_name: f.name,
      bytes: f.bytes,
      status: 'ready',
      created_at: f.created_at,
      conversation_id: f.conversation_id,
    });
    this.on('POST', '/assets', async ({ body }) => {
      if (!this.files) throw new HttpError(400, 'Sign in to Primnox to attach files.');
      const file = body instanceof FormData ? body.get('file') : null;
      if (!(file instanceof Blob)) throw new HttpError(400, 'Choose a file to attach.');
      const name = (file as File).name || 'file';
      const cid = body.get('conversation_id');
      const conv = typeof cid === 'string' ? this.store.conversations.get(cid) : undefined;
      if (conv?.incognito) throw new HttpError(400, 'Incognito chats keep nothing, so files can\u2019t be attached here.');
      const kind = kindOf(name, file.type);
      if (!kind)
        throw new HttpError(400, /\.(doc|xls|ppt)$/i.test(name) ? `${name} is in an older Office format. Save it as .${name.split('.').pop()!.toLowerCase()}x, then add it again.` : `Primnox Web can read Word, Excel and PowerPoint files, pictures, PDFs and text. Save ${name} as one of those first.`);
      if (file.size > MAX_FILE_BYTES) throw new HttpError(400, `${name} is over 20 MB. Attach a smaller file, or use the desktop app.`);
      const f: FileMeta = {
        id: `asset_${crypto.randomUUID()}`,
        name,
        mime: kind.mime,
        kind: kind.kind,
        bytes: file.size,
        created_at: Date.now(),
        conversation_id: conv ? conv.id : null,
        sent: false,
      };
      try {
        await this.files.put(f.id, await readBytes(file));
      } catch (e) {
        if (e instanceof FilesFull) throw new HttpError(507, e.message);
        throw new HttpError(503, `${name} couldn\u2019t be uploaded. Check your connection, then try again.`);
      }
      this.store.files.unshift(f);
      await this.store.saveFiles();
      return row(f);
    });
    this.on('GET', '/assets', () => ({
      assets: [...this.store.files].sort((a, b) => b.created_at - a.created_at).slice(0, 200).map(row),
    }));
    this.on('GET', '/assets/{id}', (_r, { id }) => row(meta(id)));
    this.on('GET', '/assets/{id}/download', async ({ query }, { id }) => {
      const f = meta(id);
      const bytes = await this.fileBytes(f);
      const inline = query.get('inline') === '1';
      return new Response(bytes as unknown as BodyInit, {
        status: 200,
        headers: {
          'content-type': f.mime,
          'content-disposition': `${inline ? 'inline' : 'attachment'}; filename*=UTF-8''${encodeURIComponent(f.name)}`,
        },
      });
    });
    this.on('GET', '/assets/{id}/preview', async (_r, { id }) => {
      const f = meta(id);
      if (isOffice(f.kind)) return (await import('./office')).officePreview(f.kind, await this.fileBytes(f));
      if (f.kind !== 'text') return { kind: f.kind };
      const text = new TextDecoder().decode(await this.fileBytes(f));
      // The same shapes the desktop answers with, so a CSV is a sheet here too and a page is a page.
      if (/\.(csv|tsv)$/i.test(f.name)) return { kind: 'sheets', sheets: [(await import('./office/sheet')).csvSheet(text, f.name)] };
      const ext = /\.([^.]+)$/.exec(f.name)?.[1]?.toLowerCase() ?? 'text';
      const part = { text: text.slice(0, TEXT_CHARS), truncated: text.length > TEXT_CHARS };
      if (ext === 'html' || ext === 'htm') return { kind: 'web', language: 'html', ...part };
      return { kind: 'text', language: ext === 'md' ? 'markdown' : ext, ...part };
    });
    this.on('GET', '/assets/{id}/slide-image/{ref}', async (_r, { id, ref }) => {
      const f = meta(id);
      const pic = isOffice(f.kind) ? await (await import('./office')).officePicture(f.kind, await this.fileBytes(f), Number(ref)).catch(() => null) : null;
      if (!pic) throw new HttpError(404, 'That picture couldn\u2019t be read from the file.');
      return new Response(pic.bytes as unknown as BodyInit, { status: 200, headers: { 'content-type': pic.mime } });
    });
    this.on('DELETE', '/assets/{id}', async (_r, { id }) => {
      const f = this.store.files.find((x) => x.id === id);
      if (!f) return { deleted: true };
      // As on desktop: a file sent in a chat stays with that chat, for as long as there is one. `sent` alone kept
      // the files of deleted chats for good, with no way to remove them.
      if (f.sent && (await this.inAChat(id))) return { deleted: false };
      this.store.files = this.store.files.filter((x) => x.id !== id);
      await this.store.saveFiles();
      for (const b of [f.blob ?? id, ...(f.past ?? []).map((p) => p.blob)]) await this.files?.del(b).catch(() => undefined);
      return { deleted: true };
    });
    /* Versions, as on desktop. Here the file keeps its id and only its bytes move on, so the
       chat it was sent in, and the model, always have the newest. */
    const number = (f: FileMeta) => (f.past?.[f.past.length - 1]?.version ?? 0) + 1;
    const keep = async (f: FileMeta, bytes: Uint8Array, summary: string) => {
      const blob = `asset_${crypto.randomUUID()}`;
      try {
        await this.files!.put(blob, bytes);
      } catch (e) {
        if (e instanceof FilesFull) throw new HttpError(507, e.message);
        throw new HttpError(503, 'Your changes couldn\u2019t be saved. Check your connection, then try again.');
      }
      const past = [...(f.past ?? []), { blob: f.blob ?? f.id, version: number(f), bytes: f.bytes, at: f.changed_at ?? f.created_at, summary: f.summary ?? 'created' }];
      const gone = past.splice(0, Math.max(0, past.length - KEEP_VERSIONS));
      Object.assign(f, { blob, bytes: bytes.length, past, summary, changed_at: Date.now() });
      await this.store.saveFiles();
      for (const p of gone) void this.files!.del(p.blob).catch(() => undefined);
      return { asset_id: f.id, version: number(f) };
    };
    this.on('GET', '/assets/{id}/versions', (_r, { id }) => {
      const f = meta(id);
      const now = { version: number(f), asset_id: f.id, summary: f.summary ?? 'created', created_at: f.changed_at ?? f.created_at, bytes: f.bytes };
      return { versions: f.past?.length ? [...f.past.map((p) => ({ version: p.version, asset_id: p.blob === f.id ? `${f.id}:1` : p.blob, summary: p.summary, created_at: p.at, bytes: p.bytes })), now] : [], head: f.id, retention: 'keep' };
    });
    this.on('POST', '/assets/{id}/edited', async ({ body }, { id }) => {
      const f = meta(id);
      const file = body instanceof FormData ? body.get('file') : null;
      if (!this.files || !(file instanceof Blob)) throw new HttpError(400, 'The changed file didn\u2019t arrive whole, so it wasn\u2019t saved. Try again.');
      if (!isOffice(f.kind) && !/\.(csv|tsv)$/i.test(f.name)) throw new HttpError(400, 'Only Word, Excel, PowerPoint and CSV files can be changed here.');
      if (file.size > MAX_FILE_BYTES) throw new HttpError(413, 'The changed file is over 20 MB, so it can\u2019t be kept here. Download it instead.');
      return keep(f, await readBytes(file), 'Changed by you');
    });
    this.on('POST', '/assets/{id}/revert', async ({ body }, { id }) => {
      const f = meta(id);
      const was = f.past?.find((p) => p.version === Number((body as { version?: unknown })?.version));
      if (!was || !this.files) throw new HttpError(404, 'That file or version no longer exists.');
      return keep(f, await this.files.get(was.blob), `reverted to v${was.version}`);
    });
  }

  /** Whether a message in any chat still has this file. */
  private async inAChat(id: string): Promise<boolean> {
    for (const c of this.store.conversations.values())
      if ((await this.store.turnsOf(c.id)).some((t) => t.assets?.some((a) => a.id === id))) return true;
    return false;
  }

  private async fileBytes(f: FileMeta): Promise<Uint8Array> {
    if (!this.files) throw new HttpError(404, 'Sign in to Primnox to open files.');
    try {
      return await this.files.get(f.blob ?? f.id);
    } catch (e) {
      if (e instanceof FileMissing) throw new HttpError(404, `${f.name} is no longer stored.`);
      throw new HttpError(503, `${f.name} couldn\u2019t be opened. Check your connection, then try again.`);
    }
  }

  /** Put the chat's files into its messages: pictures and PDFs as attachments,
   *  text files as text. Newest first until the per-request budget is spent;
   *  older files are named so the model knows they existed. */
  private async attachFiles(asked: TurnRow[], clean: ChatMessage[]) {
    const users = clean.filter((m) => m.role === 'user');
    let count = 0;
    let bytes = 0;
    for (let i = asked.length - 1; i >= 0; i--) {
      const list = asked[i]!.assets ?? [];
      if (!list.length) continue;
      const msg = users[i]!;
      const parts: Attachment[] = [];
      const notes: string[] = [];
      for (const a of list) {
        const f = this.store.files.find((x) => x.id === a.id);
        if (!f && asked[i]!.origin === 'pc') {
          notes.push(`[${a.name} ${a.sent === false ? 'was made here' : 'was attached here'}, on the person's PC. It can't be opened in Primnox Web: say so if you need it, and they can attach it.]`);
          continue;
        }
        if (!f || !this.files) {
          notes.push(`[${a.name} was ${a.sent === false ? 'made' : 'attached'} here but is no longer stored.]`);
          continue;
        }
        // One a reply made: its script is beside that reply, which says more than the file does. Changed by hand since, it is read.
        if (f.kind === 'other' || (a.sent === false && !f.changed_at)) {
          notes.push(`[The file ${f.name} was made in answer to this. A script can open it by that name.]`);
          continue;
        }
        if (count >= FILES_PER_REQUEST || bytes + f.bytes > FILE_BYTES_PER_REQUEST) {
          notes.push(`[${f.name} was attached earlier in this chat; it isn't included again.]`);
          continue;
        }
        let data: Uint8Array;
        try {
          data = await this.files.get(f.blob ?? f.id);
        } catch {
          notes.push(`[${f.name} couldn't be opened, so it isn't included.]`);
          continue;
        }
        count++;
        bytes += data.length;
        if (f.kind === 'text' || isOffice(f.kind)) {
          let text: string;
          try {
            text = isOffice(f.kind) ? await (await import('./office')).officeText(f.kind, data) : new TextDecoder().decode(data);
          } catch {
            notes.push(`[${f.name} was attached, but it couldn't be read. It may be password-protected or damaged.]`);
            continue;
          }
          const cut = text.length > TEXT_CHARS ? `${text.slice(0, TEXT_CHARS)}\n[… the rest of ${f.name} is left out]` : text;
          // A fence longer than any in the file, so nothing in it can end the block and read as the person's words.
          const fence = '`'.repeat(Math.max(3, ...(cut.match(/`+/g) ?? []).map((r) => r.length + 1)));
          notes.push(`Attached file ${f.name}:\n${fence}\n${cut}\n${fence}`);
        } else if (f.kind === 'image') parts.push({ type: 'image', mime: f.mime, data: toBase64(data) });
        else parts.push({ type: 'pdf', name: f.name, data: toBase64(data) });
      }
      if (notes.length) msg.content = `${msg.content}\n\n${notes.join('\n\n')}`;
      if (parts.length) msg.attachments = parts;
    }
  }

  /** Runs what the reply wrote to make files, keeps what came of it with the chat, and shows it. What went wrong comes back: for the
   *  model, which may write the script once more, and for the person. */
  private async runScripts(turn: TurnRow, from: ScriptStream, notes: string[], signal: AbortSignal, made: (status: 'success' | 'error', summary: string) => void, setStatus: (s: string) => void, mayRetry: boolean):
    Promise<{ script: string; say: string; person: string } | null> {
    const again = (script: string, why: string, out = '') => ({
      script: script && `<make-files>\n${script}\n</make-files>`,
      say: `[Primnox] No file was made. ${why}${out.trim() ? ` It printed:\n${out.trim().slice(-4000)}` : ''}\nWrite the whole script again between the tags, corrected, and nothing else.`,
      person: `The file couldn’t be made. ${why} Ask again, or ask for something simpler.`,
    });
    const scripts = from.scripts.splice(0).filter((s) => s.trim());
    if (from.cut) {
      from.cut = false;
      if (!mayRetry) made('error', 'cut off before the end');
      return again('', 'The script stopped in the middle, so write a shorter one.');
    }
    if (!scripts.length) return null;
    const cid = turn.conversation_id;
    setStatus('tool_running');
    let wrong: ReturnType<typeof again> | null = null;
    let count = 0;
    for (const code of scripts) {
      let r: Made;
      try {
        const { safeName } = await import('./python');
        const turns = await this.store.turnsOf(cid);
        const mine = this.store.files.filter((f) => f.conversation_id === cid || turns.some((t) => t.assets?.some((a) => a.id === f.id)));
        const files = await Promise.all(namedIn(code, mine, safeName).slice(0, 20).map(async (f) => ({ name: f.name, data: await this.files!.get(f.blob ?? f.id) })));
        r = await this.makeFiles(cid, { code, files, signal, onStep: (step) => this.bus.emit(cid, turn.turn_id, 'tool.step', { step }) });
      } catch (e) {
        if (signal.aborted) return null;
        console.warn('[files]', e);
        made('error', 'Python didn’t start');
        notes.push('The file couldn’t be made: this browser didn’t start the part that makes it. Check your connection and ask again, or use the Primnox app.');
        return null;
      }
      if (!r.ok || !r.files.length) {
        wrong = again(code, r.ok ? 'The script ran, but it saved nothing.' : r.why, r.out);
        break;
      }
      turn.scripts = [...(turn.scripts ?? []), code].slice(-4);
      for (const f of r.files) {
        const what = await this.keepMade(turn, f).catch(() => `${f.name} was made, but it couldn’t be kept. Check your connection and ask again.`);
        if (what) notes.push(what);
        else count++;
      }
      if (r.leftOut) notes.push(`${r.leftOut === 1 ? 'One more file was' : `${r.leftOut} more files were`} made than fit here.`);
    }
    // One that is written again is still being made: the person sees one step, and it ends as the second try does.
    if (wrong && mayRetry) this.bus.emit(cid, turn.turn_id, 'tool.step', { step: 'Trying once more' });
    else made(wrong ? 'error' : 'success', wrong ? 'the script had an error' : count === 1 ? 'one file' : `${count} files`);
    return wrong;
  }

  /** On Primnox's computer for whoever chose that, and in the browser for everybody else and whenever that one can't. */
  private async makeFiles(chat: string, job: Job): Promise<Made> {
    const { makeFiles, safeName } = await import('./python');
    if (this.machine && this.store.settings[WHERE] !== 'browser' && (await this.machine.on())) {
      let where = this.store.settings[WHERE] as string | undefined;
      if (where !== 'primnox') {
        job.onStep?.('Waiting for your answer');
        where = (await askWhere(job.signal)) ?? undefined;
        if (where) {
          this.store.settings[WHERE] = where;
          await this.store.saveSettings();
        }
      }
      const there = where === 'primnox' ? await onMachine(job, chat, this.machine, safeName) : null;
      if (there) return there;
    }
    return (this.maker ?? makeFiles)(job);
  }

  /** One file a script made: sealed like an attachment, and under the reply. A sentence when it can't be. */
  private async keepMade(turn: TurnRow, made: MadeFile): Promise<string | null> {
    if (made.data.length > MAX_FILE_BYTES) return `${made.name} is over 20 MB, which is more than Primnox Web keeps. Ask for a smaller one, or use the Primnox app.`;
    const what = madeKind(made.name);
    const f: FileMeta = { id: `asset_${crypto.randomUUID()}`, name: made.name, mime: what.mime, kind: what.kind, bytes: made.data.length, created_at: Date.now(), conversation_id: turn.conversation_id, sent: true, made: true };
    try {
      await this.files!.put(f.id, made.data);
    } catch (e) {
      if (e instanceof FilesFull) return e.message;
      throw e;
    }
    this.store.files.unshift(f);
    await this.store.saveFiles();
    turn.assets = [...(turn.assets ?? []), { id: f.id, name: f.name, kind: f.kind, sent: false }];
    this.bus.emit(turn.conversation_id, turn.turn_id, 'asset.ready', { asset_id: f.id, name: f.name, kind: f.kind, sent: false });
    return null;
  }

  /** An artifact the reply wrote: made, or a new version of one in this chat.
   *  Returns a sentence for the reply when something needs saying. */
  private async keepArtifact(b: ArtifactBlock, turn: TurnRow, misfits: ArtifactRec[]): Promise<string | null> {
    const cid = turn.conversation_id;
    const tid = turn.turn_id;
    const result = (status: string, summary: string) => this.bus.emit(cid, tid, 'tool.result', { status, summary });
    if (!b.content.trim()) {
      result('error', 'nothing in it');
      return null;
    }
    if (bytesOf(b.content) > MAX_CONTENT_BYTES) {
      result('error', 'too large');
      return 'That artifact was too large to keep on the web (over 200 KB), so it was left out. Ask for a smaller version.';
    }
    const now = Date.now();
    const cut = b.closed ? null : 'cut off before the end';
    const found = b.attrs.id ? this.store.artifacts.get(b.attrs.id.trim()) : undefined;
    const had = found?.conversation_id === cid ? found : undefined;
    // Only the changes were sent (patchText.ts): made to the text as it is now, all or none.
    const edits = editsIn(b.content);
    if (edits) {
      const whole = had && edits.length ? applyEdits(current(had).content, edits) : null;
      if (whole === null || !had) {
        if (had) misfits.push(had);
        result('error', 'the change didn\u2019t fit');
        return had ? null : 'That change was for an artifact this chat doesn\u2019t have, so nothing was changed.';
      }
      b = { ...b, content: whole, closed: true };
    }
    let a: ArtifactRec;
    let made = false;
    if (had) {
      if (current(had).content === b.content) {
        result('success', 'no changes');
        return null;
      }
      const title = b.attrs.title?.replace(/\s+/g, ' ').trim().slice(0, 120) || had.title;
      const summary = cut ?? (b.attrs.summary?.replace(/\s+/g, ' ').trim().slice(0, 120) || null);
      a = fit({
        ...had,
        title,
        updated_at: now,
        versions: [...had.versions, { version: current(had).version + 1, content: b.content, summary, turn_id: tid, created_at: now }],
      });
    } else {
      // No id, or one this chat doesn't have: a new artifact.
      const kind = artifactKindOf(b.attrs, b.content);
      a = {
        id: newArtifactId(),
        conversation_id: cid,
        title: (b.attrs.title || titleOf(b.content)).replace(/\s+/g, ' ').trim().slice(0, 120) || 'Untitled',
        kind,
        language: kind === 'code' ? b.attrs.language?.trim().slice(0, 40) || null : null,
        created_at: now,
        updated_at: now,
        versions: [{ version: 1, content: b.content, summary: cut, turn_id: tid, created_at: now }],
      };
      made = true;
    }
    await this.store.saveArtifact(a);
    const card = cardOf(a);
    turn.artifacts = [...(turn.artifacts ?? []).filter((x) => x.id !== a.id), card];
    this.bus.emit(cid, tid, made ? 'artifact.created' : 'artifact.updated', {
      artifact_id: a.id,
      title: a.title,
      kind: a.kind,
      language: a.language,
      version: card.version,
    });
    result('success', made ? `created ${a.kind} artifact "${a.title}"` : `${a.title} is now v${card.version}`);
    return cut ? 'The artifact was cut off before the end; ask to finish it.' : null;
  }

  private async createTurn(cid: string, rawText: string, retryOf: string | null, profileName?: unknown, assetIds: unknown[] = [], note = '', marked?: unknown) {
    const text = rawText.trim();
    if (new TextEncoder().encode(text).length > MAX_MESSAGE_BYTES)
      throw new HttpError(400, 'That message is too long to keep. Save it as a text file and attach that instead.');
    const c = this.conversation(cid);
    const assets = assetIds
      .map((id) => this.store.files.find((f) => f.id === id))
      .filter((f): f is FileMeta => !!f);
    // A file by itself is a message (desktop: chat/wordless.py). Asked again, also when the file has gone since.
    if (!text && !assets.length && !retryOf) throw new HttpError(400, 'Type a message or attach a file first.');
    if (assets.length && c.incognito) throw new HttpError(400, 'Incognito chats keep nothing, so files can\u2019t be attached here.');
    const list = await this.store.turnsOf(cid);
    await this.settleLeftBehind(list);
    const now = Date.now();
    const turn: TurnRow = {
      turn_id: `turn_${crypto.randomUUID()}`,
      conversation_id: cid,
      // Not how many there are: some of a chat from the PC may have stayed there.
      seq: Math.max(0, ...list.map((t) => t.seq)) + 1,
      status: 'queued',
      retry_of: retryOf,
      user_message: { text, partial: false, blocks: [], created_at: now },
      assistant_message: null,
      error: null,
      origin: DEVICE,
      ...(assets.length ? { assets: assets.map((f) => ({ id: f.id, name: f.name, kind: f.kind, bytes: f.bytes })) } : {}),
    };
    list.push(turn);
    // Sent now: it stays with this chat.
    if (assets.some((f) => !f.sent)) {
      for (const f of assets) f.sent = true;
      void this.store.saveFiles().catch(() => undefined);
    }
    // A "New Chat" takes its name from its first message, as on desktop.
    const titled = c.title === DEFAULT_TITLE && list.length === 1;
    if (titled) c.named = 'words';
    if (titled) c.title = titleFrom(text || (assets[0]?.name ?? '').replace(/(.)\.[^.]*$/, '$1'));
    c.turn_count = list.length;
    c.updated_at = now;
    // Saved behind the reply, not before it: the model is asked right away.
    // A signed-in store sends both in one request (engine write batching).
    void Promise.all([this.store.saveTurn(turn), titled ? this.store.saveConversation(c) : null]).catch(() => undefined);

    this.bus.emit(cid, turn.turn_id, 'turn.created', {
      user_message: { text },
      assets: turn.assets ?? [],
      retry_of: retryOf,
      turn: { id: turn.turn_id, seq_in_conversation: turn.seq },
    });
    // Copied before the run starts: it moves the same row on synchronously.
    const answer = structuredClone(publicTurn(turn));
    const profile = typeof profileName === 'string' ? profileName : null;
    // What it asks of memory ("forget my job") is done before the reply is written, and the model told.
    const heard = retryOf ? '' : this.memory.heard(c, turn, list);
    void this.runTurn(turn, list, profile, [heard, note].filter(Boolean).join('\n\n'), markedAside(marked)).finally(() => this.memory.ended(turn, profile));
    return answer;
  }

  /** One request to a chat's own model with nobody waiting for it: its words, or null when there were none. */
  private async oneAnswer(profileName: string | null, system: string, user: string, maxTokens: number): Promise<string | null> {
    const profile = this.activeProfile(profileName);
    if (!profile?.api_key) return null;
    const ac = new AbortController();
    const late = setTimeout(() => ac.abort(), 60_000);
    let text = '';
    try {
      for await (const ev of this.router.stream({ system, messages: [{ role: 'user', content: user }], profile: { ...toModelProfile(profile), maxOutputTokens: maxTokens + ROOM_TO_THINK }, signal: ac.signal }, {})) {
        if (ev.type === 'token') text += ev.text;
        else if (ev.type === 'error') return null;
      }
      return ac.signal.aborted ? null : text;
    } catch {
      return null;
    } finally {
      clearTimeout(late);
    }
  }

  private renewing: Promise<string | null> | null = null;
  /** After a refused credit key: the new one, if there is one to be had. Once for all the replies under way. */
  private renewCredit(refused: string): Promise<string | null> {
    this.renewing ??= Promise.resolve(this.claimCredit?.(refused) ?? null)
      .catch(() => null)
      .finally(() => (this.renewing = null));
    return this.renewing;
  }

  /** The model call for one turn: stream, batch, persist, and say how it ended. */
  private async runTurn(turn: TurnRow, list: TurnRow[], profileName: string | null, note = '', marks = ''): Promise<void> {
    const cid = turn.conversation_id;
    const tid = turn.turn_id;
    const setStatus = (status: string) => {
      turn.status = status;
      this.bus.emit(cid, tid, 'turn.status', { status });
    };
    let making = false;
    const made = (status: 'success' | 'error', summary: string) => {
      if (making) this.bus.emit(cid, tid, 'tool.result', { name: 'make_files', status, summary });
      making = false;
    };
    const fail = async (code: string, message: string, retryable: boolean) => {
      made('error', 'the reply broke off');
      turn.status = 'failed';
      turn.error = { code, message, retryable };
      await this.store.saveTurn(turn).catch(() => undefined);
      this.bus.emit(cid, tid, 'turn.failed', { code, message, retryable });
    };

    let profile = this.activeProfile(profileName);
    // No model yet: a tester's credit may have failed or arrived after the page opened. One more try, then say which it was.
    let creditError: string | null = null;
    if ((!profile || !profile.api_key) && this.claimCredit) {
      creditError = await this.claimCredit().catch(() => null);
      profile = this.activeProfile(profileName);
    }
    if (!profile || !profile.api_key) {
      await fail('provider_auth', creditError ?? 'No model is set up yet. Open Settings, then Models, and add a provider with its API key.', false);
      return;
    }

    if (profile.name === TESTER_PROFILE_NAME && this.rests('credits')) {
      await fail('credits_rest', 'AI credits are resting for a moment: Primnox’s team has switched them off while it fixes something. Choose another model under the message box, or try again later.', true);
      return;
    }

    await this.memory.ready(cid);
    // Artifacts are kept for good, so an incognito chat gets none (as on desktop).
    const conv = this.store.conversations.get(cid);
    const keeps = !!conv && !conv.incognito;
    // Files a reply makes are kept with the chat, so there has to be somewhere to keep them.
    const makes = keeps && !!this.files && typeof WebAssembly === 'object' && typeof document === 'object';
    // OpenRouter can search the web for the model (webSearch.ts); other providers can't.
    const searches = isOpenRouter(profile.base_url);
    // Known from before, or said at once: no reply waits for it.
    const looking = !!this.pages && (await Promise.race([this.pages.on(), new Promise<boolean>((r) => setTimeout(() => r(false), 1500))]));
    const system =
      (keeps
        ? SYSTEM_PROMPT + cardsPrompt(this.store.settings['chat.cards'], this.store.settings['look.style']) + (makes ? FILES_PROMPT : '') + ARTIFACT_PROMPT + artifactContext([...this.store.artifacts.values()].filter((a) => a.conversation_id === cid))
        : SYSTEM_PROMPT + cardsPrompt(this.store.settings['chat.cards'], this.store.settings['look.style'])) +
      (searches ? webSearchPrompt(new Date(), looking) : '') +
      (looking ? LOOK_PROMPT : '') +
      (conv?.incognito ? '' : called(this.store.settings['person.name'])) +
      this.memory.prompt(conv, list) +
      personal(this.store.settings['chat.instructions']) +
      forProject(conv?.folder_id ? this.store.folders.get(conv.folder_id)?.instructions : '') +
      (note ? `\n\n${note}` : '');

    const ac = new AbortController();
    this.running.set(tid, ac);
    // Held while this runs: how other tabs know a reply is alive (runningHere).
    let release = () => {};
    void navigator.locks?.request(turnLock(tid), () => new Promise<void>((r) => (release = r))).catch(() => undefined);
    let checkpointed = -Infinity;
    setStatus('thinking');
    // Other tabs and devices see the question now, and the reply as it streams.
    this.store.liveTurn?.(turn, 0, '');

    // Earlier turns of this chat, oldest first. A turn that was retried is
    // replaced by its retry, and one with no reply sends only its question.
    const retried = new Set(list.map((t) => t.retry_of).filter(Boolean));
    const asked: TurnRow[] = [];
    const clean: ChatMessage[] = [];
    for (const t of list) {
      if (t === turn) break;
      if (retried.has(t.turn_id)) continue;
      asked.push(t);
      clean.push({ role: 'user', content: messageOf(t) + saidMeanwhile(t) });
      const said = [t.assistant_message?.text, ...scriptsOf(t, list)].filter(Boolean).join('\n\n');
      if (said) clean.push({ role: 'assistant', content: said });
    }
    asked.push(turn);
    clean.push({ role: 'user', content: messageOf(turn) + marks });
    await this.attachFiles(asked, clean);

    const howTo = await skillPrompt(turn.user_message.text);

    let servedModel: string | null = null;
    let base = toModelProfile(profile);
    let renewed = false;
    const open = () =>
      this.router.stream(
        {
          system,
          systemForNow: howTo,
          messages: clean,
          profile: searches ? { ...base, extraBody: withWebSearch(base.extraBody) } : base,
          signal: ac.signal,
          conversationId: cid,
        },
        {},
      );
    let source = open();

    let text = '';
    let pending = '';
    let timer: ReturnType<typeof setTimeout> | null = null;
    let streaming = false;
    // How the reply went, for beta credit only (the condition testers are shown): numbers, never text.
    const started = performance.now();
    let firstAt: number | null = null;
    /** Used by an earlier go at this same answer. */
    let spentIn = 0;
    let spentOut = 0;
    let tokensIn: number | null = null;
    let tokensOut: number | null = null;
    const report = (status: 'completed' | 'failed' | 'cancelled', code: string | null = null) => {
      // Its own way, and never the other: an incognito reply on AI credits went up with the account it was from (2026-12-31).
      if (conv?.incognito) {
        if (this.store.settings['privacy.count_incognito'] === 'off') return;
        try {
          this.countIncognito?.({
            place: 'web',
            model: profile.name === TESTER_PROFILE_NAME || isPublicModel(profile.base_url) ? profile.model : isHere(profile.base_url) ? 'local' : 'other',
            status,
            first_reply: list.length === 1,
            first_token_ms: firstAt === null ? null : Math.round(firstAt - started),
            total_ms: Math.round(performance.now() - started),
          });
        } catch {
          /* a count that can't be sent changes nothing for the person */
        }
        return;
      }
      if (profile.name !== TESTER_PROFILE_NAME || !this.reportTurn) return;
      try {
        this.reportTurn({
          model: profile.model,
          served_model: servedModel,
          input_tokens: tokensIn,
          output_tokens: tokensOut,
          first_token_ms: firstAt === null ? null : Math.round(firstAt - started),
          total_ms: Math.round(performance.now() - started),
          status,
          error_code: code,
        });
      } catch {
        /* a report that can't be sent changes nothing for the person */
      }
    };
    // Same batching as web/client's turn driver: the interface re-renders per
    // event, so a token per event on a slow laptop is a re-render per token.
    // This screen gets the words nearly as they come, less often as a reply grows
    // (each batch is laid out again); other devices get them every flushMs, as one
    // message is sent to each. At flushMs here too, replies arrived in lumps.
    const paintMs = () => (this.flushMs < 40 ? this.flushMs : text.length < 6000 ? 40 : text.length < 24_000 ? 90 : 180);
    let shared = 0;
    let sharedAt = 0;
    const share = () => {
      if (text.length === shared) return;
      this.store.liveTurn?.(turn, shared, text.slice(shared));
      shared = text.length;
      sharedAt = performance.now();
    };
    const flush = (last = true) => {
      if (timer) clearTimeout(timer);
      timer = null;
      if (pending) this.bus.emit(cid, tid, 'token', { text: pending });
      pending = '';
      if (last || performance.now() - sharedAt >= this.flushMs) share();
      if (text && performance.now() - checkpointed > checkpointGap(performance.now() - (firstAt ?? started))) {
        checkpointed = performance.now();
        void this.store.checkpointTurn?.({ ...turn, assistant_message: { text, partial: true, blocks: [], created_at: Date.now() } }).catch(() => undefined);
      }
    };
    // The reply is read as it streams: what's between <artifact> tags becomes
    // an artifact (artifacts.ts) and the rest is the reply. While one is being
    // written the person sees it as a step, as the desktop shows its tool call.
    /** Anything but blanks arrived; a reply lost on the way is asked for once more. */
    let replied = false;
    let askedAgain = false;
    let saving: Promise<void> = Promise.resolve();
    const notes: string[] = [];
    /** Artifacts whose change didn't match their text: asked for once more, whole. */
    const misfits: ArtifactRec[] = [];
    let askedWhole = false;
    const arts = keeps
      ? new ArtifactStream({
          open: (attrs) => {
            flush();
            this.bus.emit(cid, tid, 'tool.call', {
              name: attrs.id ? 'artifact_update' : 'artifact_create',
              arguments: { title: attrs.title ?? '' },
            });
          },
          close: (b) => {
            saving = saving
              .then(() => this.keepArtifact(b, turn, misfits))
              .then((note) => void (note && notes.push(note)))
              .catch(() => void notes.push('The artifact couldn’t be saved. Ask again to make it.'));
          },
        })
      : null;
    // A script that makes files is taken out before that (python/script.ts), and run when the reply is whole.
    /** The script had an error and is being written again: the words around it were said already. */
    let mending = false;
    let broken = '';
    const scripts = makes
      ? new ScriptStream(() => {
          if (making) return;
          making = true;
          if (!mending) flush();
          this.bus.emit(cid, tid, 'tool.call', { name: 'make_files', arguments: {} });
        })
      : null;
    // A page it asks to look at (pages/look.ts): opened when it has stopped, and then it goes on.
    const looks = looking ? new LookStream() : null;
    let looked = 0;
    /** Where in `text` this go began. */
    let goFrom = 0;
    const pagesShown: ChatMessage[] = [];
    const read = (given: string) => {
      const piece = looks ? looks.push(given) : given;
      const shown = arts ? arts.push(piece) : piece;
      if (!shown || mending) return;
      // A reply that begins with its script begins, for the person, with a few empty lines.
      const words = text ? shown : shown.trimStart();
      text += words;
      pending += words;
      if (!timer) timer = setTimeout(() => flush(false), paintMs());
    };
    const finishArtifacts = async () => {
      if (scripts) read(scripts.end());
      if (looks) {
        const held = looks.end();
        looks.take();
        if (held) read(held);
      }
      if (making && ac.signal.aborted) made('error', 'stopped');
      if (!arts) return;
      const tail = arts.end();
      if (tail) {
        text += tail;
        pending += tail;
      }
      flush();
      await saving;
      if (misfits.length) notes.push(`The change to ${misfits.splice(0).map((a) => `\u201c${a.title}\u201d`).join(' and ')} didn\u2019t fit, so it is as it was. Ask again, or point at the part to change.`);
      if (notes.length) {
        const add = `${text ? '\n\n' : ''}${notes.join(' ')}`;
        notes.length = 0;
        text += add;
        pending += add;
        flush();
      }
    };

    let finish = 'stop';
    try {
      attempts: for (;;) {
      for await (const ev of source) {
        if (ac.signal.aborted) break;
        if (ev.type === 'model') {
          servedModel = ev.model;
        } else if (ev.type === 'usage') {
          tokensIn = spentIn + (ev.inputTokens ?? 0);
          tokensOut = spentOut + (ev.outputTokens ?? 0);
          // OpenRouter says at the end whether it searched: shown as a step, as desktop shows its web tools.
          if (ev.webSearches) {
            this.bus.emit(cid, tid, 'tool.call', { name: 'web_search', arguments: {} });
            this.bus.emit(cid, tid, 'tool.result', {
              status: 'success',
              summary: ev.webSearches === 1 ? 'searched the web' : `searched the web ${ev.webSearches} times`,
            });
          }
        } else if (ev.type === 'token') {
          if (!streaming) {
            streaming = true;
            firstAt = performance.now();
            setStatus('streaming');
            this.nameSoon(cid, profileName); // the name may be there before the reply is
          }
          if (ev.text.trim()) replied = true;
          read(scripts ? scripts.push(ev.text) : ev.text);
        } else if (ev.type === 'done') {
          finish = ev.finishReason;
        } else if (ev.type === 'error') {
          if (ev.code === 'cancelled_by_user' || ac.signal.aborted) break;
          // The picture of a page was for a model that reads words only. It has the words.
          if (ev.code === 'no_pictures' && pagesShown.some((m) => m.attachments)) {
            for (const m of pagesShown) {
              if (!m.attachments) continue;
              delete m.attachments;
              m.content += '\n[You can’t be shown the picture: this model reads words only. Never say how the page looks.]';
            }
            source = open();
            continue attempts;
          }
          // A paused or spent beta key looks like a refused key to OpenRouter's caller:
          // say which limit it was and when it frees up, not "check your key".
          const onCredits = profile.name === TESTER_PROFILE_NAME && (ev.code === 'provider_auth' || ev.code === 'provider_quota');
          const limit = onCredits
            ? await this.testerUsage?.()
                .then((u) => (u ? limitMessage(u, Date.now()) : null))
                .catch(() => null)
            : null;
          // An admin's fresh key switches the old one off. A page that was open went on with that one, and said to
          // check it in Settings, until it was loaded again. As the desktop does it (account/admin_proxy.py
          // key_after_refusal): the new key, and the same question once more.
          let why: string | null = null;
          if (onCredits && !limit && !renewed && !text && this.claimCredit) {
            renewed = true;
            why = await this.renewCredit(base.apiKey);
            const now = this.activeProfile(profileName);
            if (!ac.signal.aborted && now?.name === TESTER_PROFILE_NAME && now.api_key && now.api_key !== base.apiKey) {
              base = toModelProfile(now);
              source = open();
              continue attempts;
            }
          }
          await finishArtifacts();
          turn.assistant_message = text ? { text, partial: true, blocks: [], created_at: Date.now() } : null;
          report('failed', limit ? 'usage_limit' : ev.code);
          if (limit) await fail('usage_limit', limit, false);
          else {
            const words = friendlyModelError(ev.code, ev.message, !!text);
            // Whoever is on AI credits has no key or account with a provider to look after.
            if (onCredits) await fail(ev.code, why ?? 'Your AI credits didn’t work just now. Try again in a minute, or pick another model.', true);
            else await fail(ev.code, words, ev.retryable || ev.code === 'internal');
          }
          return;
        }
      }
      const wanted = looks && !ac.signal.aborted ? looks.take() : null;
      if (wanted) {
        flush();
        const more = looked < MOST_LOOKS;
        this.bus.emit(cid, tid, 'tool.call', { name: 'look_at_page', arguments: { url: wanted.url } });
        setStatus('tool_running');
        const page = more ? await this.pages!.look(wanted, ac.signal).catch(() => null) : ({ ok: false, why: 'enough' } as const);
        if (!page || ac.signal.aborted) {
          this.bus.emit(cid, tid, 'tool.result', { name: 'look_at_page', status: 'error', summary: 'stopped' });
          break;
        }
        this.bus.emit(cid, tid, 'tool.result', page.ok
          ? { name: 'look_at_page', status: 'success', summary: page.title || page.url, links: [{ title: page.title, url: page.url }] }
          : { name: 'look_at_page', status: 'error', summary: page.why === 'enough' ? 'enough pages for one answer' : inWords(page.why) });
        if (page.ok && keeps && this.files) {
          const data = Uint8Array.from(atob(page.picture), (c) => c.charCodeAt(0));
          const what = await this.keepMade(turn, { name: pictureName(page.title, page.url), data }).catch(() => 'The picture of the page couldn’t be kept.');
          if (what) notes.push(what);
        }
        // One more than it may have: told once, and after that what it asks for is left alone.
        if (looked > MOST_LOOKS) break;
        looked++;
        const told: ChatMessage = page.ok
          ? { role: 'user', content: aboutPage(page, looked < MOST_LOOKS), attachments: [{ type: 'image', mime: 'image/jpeg', data: page.picture }] }
          : { role: 'user', content: `[Primnox] ${wanted.url} wasn’t opened. ${page.why === 'enough' ? 'That were enough pages for one answer.' : inWords(page.why)} Go on with your answer without it, and say so if it matters. Don’t repeat what you said before.` };
        pagesShown.push(told);
        clean.push({ role: 'assistant', content: `${text.slice(goFrom).trim()}\n<look-at>${wanted.url}</look-at>`.trim() }, told);
        if (text.trim() && !text.endsWith('\n\n')) {
          text = `${text.trimEnd()}\n\n`;
          pending = '\n\n';
        }
        goFrom = text.length;
        replied = false;
        spentIn = tokensIn ?? 0;
        spentOut = tokensOut ?? 0;
        source = open();
        continue attempts;
      }
      if (!replied && !askedAgain && !ac.signal.aborted) {
        askedAgain = true;
        spentIn = tokensIn ?? 0;
        spentOut = tokensOut ?? 0;
        source = open();
        continue attempts;
      }
      await saving;
      if (scripts && !ac.signal.aborted) {
        const more = scripts.end();
        if (more) read(more);
        const wrong = await this.runScripts(turn, scripts, notes, ac.signal, made, setStatus, !mending);
        if (ac.signal.aborted) break;
        if (wrong && !mending) {
          mending = true;
          broken = wrong.person;
          clean.push({ role: 'assistant', content: `${text.trim()}\n\n${wrong.script}`.trim() }, { role: 'user', content: wrong.say });
          spentIn = tokensIn ?? 0;
          spentOut = tokensOut ?? 0;
          source = open();
          continue attempts;
        }
        // Still wrong, or it was asked to write the script again and wrote none.
        if (wrong || (mending && !turn.scripts?.length)) {
          made('error', 'the script had an error');
          notes.push(wrong?.person ?? broken);
        }
      }
      if (misfits.length && !askedWhole && !ac.signal.aborted) {
        askedWhole = true;
        const names = misfits.splice(0).map((a) => `"${a.title}" (id ${a.id})`).join(', ');
        clean.push(
          { role: 'assistant', content: text.trim() || 'Here is the change.' },
          { role: 'user', content: `The text in <old> wasn't found in ${names}, so nothing was changed. Write the whole artifact again with the change made, with its id and nothing outside the tags.` },
        );
        spentIn = tokensIn ?? 0;            // already holds what went before it
        spentOut = tokensOut ?? 0;
        source = open();
        continue attempts;
      }
      break;
      }
    } catch (e) {
      if (!ac.signal.aborted) {
        await finishArtifacts();
        turn.assistant_message = text ? { text, partial: true, blocks: [], created_at: Date.now() } : null;
        report('failed', 'provider_unreachable');
        await fail('provider_unreachable', friendlyModelError('provider_unreachable', e instanceof Error ? e.message : '', !!text), true);
        return;
      }
    } finally {
      this.running.delete(tid);
      release();
    }
    await finishArtifacts();
    flush();

    if (ac.signal.aborted) {
      turn.status = 'cancelled';
      turn.assistant_message = { text, partial: true, blocks: [], created_at: Date.now() };
      await this.store.saveTurn(turn).catch(() => undefined);
      this.bus.emit(cid, tid, 'turn.cancelled', { partial_text: text });
      report('cancelled');
      return;
    }
    if (!text.trim() && !turn.artifacts?.length && !turn.scripts?.length) {
      report('failed', 'empty_reply');
      await fail('empty_reply', 'The model sent back nothing. Try again.', true);
      return;
    }
    const blocks: unknown[] = [];
    if (finish === 'length' || finish === 'max_tokens' || finish === 'MAX_TOKENS') {
      const n = { code: 'reply_cut_off', message: 'This reply hit the length limit, so it stops early.' };
      blocks.push({ type: 'notice', ...n });
      this.bus.emit(cid, tid, 'turn.notice', n);
    }
    turn.status = 'completed';
    turn.model = profile.model;
    turn.assistant_message = { text, partial: false, blocks, created_at: Date.now() };
    await this.store.saveTurn(turn).catch(() => undefined);
    this.bus.emit(cid, tid, 'turn.completed', { assistant_message: { text } });
    report('completed');
    this.nameSoon(cid, profileName, true);
  }

  // ── names ──────────────────────────────────────────────────────────────
  private readonly names: boolean;
  /** The model each chat's last reply was asked of; null, or none: the one in use. */
  private ranOn = new Map<string, string | null>();
  /** The chats being asked about, and whether that is to be done again: a quick reply ends while its beginning is still being dealt with. */
  private naming = new Map<string, boolean>();

  private saidIn(list: readonly TurnRow[]): Said[] {
    const again = new Set(list.map((t) => t.retry_of).filter(Boolean));
    return list.filter((t) => !again.has(t.turn_id)).flatMap((t) => [
      { who: 'person' as const, words: t.user_message.text || (t.assets ?? []).map((a) => a.name).join(', ') },
      ...(t.assistant_message?.text ? [{ who: 'primnox' as const, words: t.assistant_message.text }] : []),
    ]).filter((s) => s.words.trim());
  }

  private async nameTo(c: ConversationRow, name: string | null): Promise<void> {
    const other = !!name && name !== c.title;
    if (name) { c.title = name; c.named = 'model'; }
    c.looked_at = c.turn_count;
    await this.store.saveConversation(c);
    if (other) this.bus.emit(c.id, null, 'conversation.titled', { title: name });
  }

  /** In the background: a chat with no name yet gets one (when a reply begins, or has `ended`), and one that has grown is looked at again. */
  private nameSoon(cid: string, profile: string | null, ended = false): void {
    this.ranOn.set(cid, profile);
    if (this.naming.has(cid)) { if (ended) this.naming.set(cid, true); return; }
    this.naming.set(cid, false);
    void this.nameNow(cid, ended).catch(() => undefined).finally(() => {
      const more = this.naming.get(cid);
      this.naming.delete(cid);
      if (more) this.nameSoon(cid, this.ranOn.get(cid) ?? null, true);
    });
  }

  private async nameNow(cid: string, ended: boolean): Promise<void> {
    const c = this.store.conversations.get(cid);
    if (!this.names || !c || c.incognito || Number(this.store.settings['chat.smart_titles'] ?? 1) !== 1) return;
    const list = await this.store.turnsOf(cid);
    const said = this.saidIn(list);
    const theirs = said.filter((s) => s.who === 'person').map((s) => s.words);
    /* One from before this was written down has its first message's words, or else a name that may be the person's own. */
    const by: Giver = c.named ?? (c.title === DEFAULT_TITLE || firstWordsOf(c.title, theirs[0] ?? '') ? 'words' : 'person');
    const replies = c.turn_count;
    if (!due(by, c.looked_at ?? 0, replies) || (by !== 'words' && !ended) || nothingYet(theirs)) return;
    const { title, named } = c;
    const answer = await this.oneAnswer(this.ranOn.get(cid) ?? null, RULES, script(said, by === 'model' ? title : null), ROOM);
    const now = this.store.conversations.get(cid);
    // Not asked, really; or renamed or deleted while it was: theirs stands.
    if (answer === null || !now || now.title !== title || now.named !== named) return;
    const name = cleanName(answer);
    if (name || by === 'model' || replies > MOST_ASKED) await this.nameTo(now, name);
  }
}

const SYSTEM_PROMPT = `You are Primnox, a helpful assistant. ${SIZE} ${SENT}\n\n${LAYOUT}`;

/** What the model is given as the message: the person's words, or that there were none (desktop: chat/wordless.py).
 *  Providers refuse a message with nothing in it. */
function messageOf(t: TurnRow): string {
  if (t.user_message.text.trim()) return t.user_message.text;
  const files = (t.assets ?? []).filter((a) => a.sent !== false).map((a) => `"${a.name.replace(/"/g, "'").replace(/\s+/g, ' ').trim().slice(0, 120)}"`);
  if (!files.length) return '(I sent a file here with no words. It is no longer available.)';
  const more = files.length > 5 ? ` and ${files.length - 5} more` : '';
  return `(I sent ${files.length === 1 ? 'this file' : 'these files'} with no words: ${files.slice(0, 5).join(', ')}${more}.)`;
}

function titleFrom(text: string): string {
  const one = text.replace(/\s+/g, ' ').trim();
  return one.length > TITLE_MAX ? `${one.slice(0, TITLE_MAX - 1).trimEnd()}…` : one || DEFAULT_TITLE;
}


/** The scripts of a chat's last two replies that made files, as the model wrote them: it changes what it can see. */
function scriptsOf(t: TurnRow, list: TurnRow[]): string[] {
  const last = list.filter((x) => x.scripts?.length).slice(-2);
  return last.includes(t) ? t.scripts!.filter((s) => s.length < 30_000).map((s) => `<make-files>\n${s}\n</make-files>`) : [];
}

/** Files sent with the chat, newest first, until this much has gone with one request. */
const FILES_PER_REQUEST = 10;
const FILE_BYTES_PER_REQUEST = 24 * 1024 * 1024;
/** A text file's words past this are left out (about 50k tokens). */
const TEXT_CHARS = 200_000;

function publicTurn(t: TurnRow) {
  const { conversation_id: _c, ...rest } = t;
  return { ...rest, conversation_id: t.conversation_id };
}

/** The desktop profile shape → web/client's provider adapters. */

/** GET {base}/models with the key, the way each kind of provider expects it. */
export async function probeProvider(baseUrl: string, apiKey: string, apiType: 'anthropic' | 'openai') {
  const started = performance.now();
  const result = (ok: boolean, reason: string, error: string, models: string[] = [], status: number | null = null) => ({
    ok,
    reason,
    error,
    latency_ms: Math.round(performance.now() - started),
    models,
    status,
    profile: null,
  });
  const base = baseUrl.trim().replace(/\/+$/, '');
  if (!/^https?:\/\//i.test(base)) return result(false, 'no_endpoint', 'Enter the provider\u2019s address, starting with https://.');
  const headers: Record<string, string> =
    apiType === 'anthropic'
      ? { 'x-api-key': apiKey, 'anthropic-version': '2023-06-01', 'anthropic-dangerous-direct-browser-access': 'true' }
      : apiKey
        ? { Authorization: `Bearer ${apiKey}` }
        : {};
  let r: Response;
  try {
    r = await fetch(`${apiType === 'anthropic' && !/\/v1$/.test(base) ? `${base}/v1` : base}/models`, { headers });
  } catch {
    return result(false, 'provider_unreachable', 'The provider couldn\u2019t be reached from this browser. Check the address, or the provider may not allow web pages to call it.');
  }
  if (r.status === 401 || r.status === 403) return result(false, 'provider_auth', 'The provider turned down that API key.', [], r.status);
  if (!r.ok) return result(false, 'error', `The provider answered with an error (${r.status}).`, [], r.status);
  let j: { data?: { id?: string }[]; models?: { id?: string; name?: string }[] };
  try {
    j = await r.json();
  } catch {
    return result(false, 'not_json', 'That address didn\u2019t answer like a model provider.', [], r.status);
  }
  const ids = [...(j.data ?? []), ...(j.models ?? [])]
    .map((m) => (m as { id?: string }).id ?? (m as { name?: string }).name ?? '')
    .filter(Boolean);
  return result(true, 'ok', '', ids, r.status);
}

/** How the desktop app names a file (backend ids.py). A browser's own have dashes in them. */
const FROM_A_PC = /^asset_[0-9a-f]{32}$/;

/** The answers given on question cards and the notes sent meanwhile, on their PC, as that PC tells its models (chat/told.py). */
const saidMeanwhile = (t: TurnRow): string =>
  (t.said ?? []).map((s) => (s.question !== null ? `\n(You asked: "${s.question}" I said: "${s.text}")` : `\n(While you worked I added: "${s.text}")`)).join('');

/** What went wrong, for the person. What the provider or the browser said ("TypeError:
 *  Failed to fetch", a block of JSON) goes to the console, never on screen. */
function friendlyModelError(code: string, raw: string, started = false): string {
  if (raw) console.warn(`[primnox web] model error ${code}: ${raw}`);
  if (code === 'context_overflow' || /context.{0,20}(length|window)|maximum context|too many tokens|prompt is too long/i.test(raw))
    return 'This chat has grown too long for the model. Start a new chat, or pick a model that takes more.';
  if (code === 'provider_unreachable' && typeof navigator !== 'undefined' && navigator.onLine === false)
    return 'You’re offline. Reconnect, then try again.';
  switch (code) {
    case 'provider_auth':
      return 'The provider turned down the API key. Check it in Settings, then Models.';
    case 'provider_quota':
      return 'The model provider says this account is out of credit. Add credit with them, or pick another model.';
    case 'provider_rate_limited':
      return 'The provider is limiting requests right now. Wait a moment, then try again.';
    case 'model_unavailable':
      return 'That model isn’t available from the provider. Pick another one in the model menu.';
    case 'no_pictures':
      return 'This model can’t look at pictures, so your message wasn’t answered. Pick another model in the model menu, then try again.';
    case 'provider_unreachable':
      return started
        ? 'The connection to the model dropped, so this reply was cut off. Try again to get all of it.'
        : 'The model couldn’t be reached. Check your connection, then try again.';
    default:
      return 'The model turned this message down. Try again, or pick another model.';
  }
}

// ── installing it in the page ───────────────────────────────────────────────

/** Answer the interface's requests to WEB_API from `backend`, in this page. */
/** What install() routes to: the full backend, or sign-in only before the vault opens. */
export type Handles = Pick<WebBackend, 'handle' | 'bus'> & {
  /* Remote control (web/remote/backend.ts) takes a request whole, body and
     all, to send on to the PC; null leaves it to handle(). */
  passThrough?: (url: URL, method: string, init: RequestInit | undefined, input: RequestInfo | URL) => Promise<Response> | null;
  /** A socket of its own for this address, or null for the page's event bus. */
  socket?: (url: string) => WebSocket | null;
};

export function install(backend: Handles): void {
  const realFetch = window.fetch.bind(window);
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    // Relative to the page, as fetch itself resolves them: `new URL('/x')` alone throws.
    const url = new URL(typeof input === 'string' ? input : input instanceof URL ? input.href : input.url, window.location.href);
    if (url.origin !== WEB_API) return realFetch(input as RequestInfo, init);
    const method = (init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase();
    const through = backend.passThrough?.(url, method, init, input);
    if (through) return through;
    let body: unknown = undefined;
    const raw = init?.body;
    if (typeof raw === 'string' && raw) {
      try {
        body = JSON.parse(raw);
      } catch {
        body = raw;
      }
    } else if (raw instanceof FormData) body = raw; // an upload
    const { status, json, raw: bytes } = await backend.handle(method, url, body);
    if (bytes) return bytes;
    return new Response(JSON.stringify(json), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const RealWS = window.WebSocket;
  const wsOrigin = WEB_API.replace(/^http/, 'ws');
  const Patched = function (this: unknown, url: string | URL, protocols?: string | string[]) {
    if (String(url).startsWith(wsOrigin)) return backend.socket?.(String(url)) ?? new FakeSocket(backend.bus);
    return new RealWS(url, protocols);
  } as unknown as typeof WebSocket;
  Object.assign(Patched, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });
  Patched.prototype = RealWS.prototype;
  window.WebSocket = Patched;
}
