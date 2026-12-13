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

import { ModelRouter, type ChatMessage, type ErrorCode, type StreamEvent } from '../../../web/client/src/model';
import { EventBus, FakeSocket } from './bus';
import { toModelProfile } from './profiles';
export { toModelProfile };
import { WebStore, type ConversationRow, type KV, type ProfileRow, type TurnRow } from './store';
import type { ChatSync, ConversationMetaPatch, SyncedTurn } from './sync';

export const WEB_API = 'https://backend.primnox.invalid';

const NOT_ON_WEB = 'That isn’t available in Primnox Web yet. It works in the Primnox desktop app.';
const DEFAULT_TITLE = 'New Chat';
const TITLE_MAX = 60;

type Req = { method: string; path: string; query: URLSearchParams; body: any };
type Handler = (req: Req, params: Record<string, string>) => Promise<unknown> | unknown;

export class HttpError extends Error {
  constructor(readonly status: number, readonly detail: string) {
    super(detail);
  }
}

export type BackendOptions = {
  kv: KV;
  /** Injected in tests; the real one streams from the person's provider. */
  router?: Pick<ModelRouter, 'stream'>;
  /** Token batching for live delivery, as web/client's turn driver. */
  flushMs?: number;
  /** Signed in: chats and keys live in the encrypted account (sync.ts). */
  sync?: ChatSync;
  /** After sign-out; the page reloads to the sign-in screen. */
  onSignedOut?: () => void;
};

const SAVE_FAILED = 'Primnox couldn\u2019t save this message to your account. Check your connection, then try again.';

export class WebBackend {
  readonly store: WebStore;
  readonly bus = new EventBus();
  private router: Pick<ModelRouter, 'stream'>;
  private running = new Map<string, AbortController>();
  private routes: { method: string; pattern: RegExp; keys: string[]; fn: Handler }[] = [];
  private ready: Promise<void>;
  private flushMs: number;
  private sync: ChatSync | undefined;
  private onSignedOut: (() => void) | undefined;
  /** Turns started on this device: their echo from the log isn't news here. */
  private mine = new Set<string>();
  /** What was last shown of each other device's turn. */
  private known = new Map<string, { status: string; len: number }>();

  constructor(opts: BackendOptions) {
    this.sync = opts.sync;
    this.onSignedOut = opts.onSignedOut;
    this.store = new WebStore(opts.kv, !!opts.sync);
    this.router = opts.router ?? new ModelRouter();
    this.flushMs = opts.flushMs ?? 300;
    this.ready = this.store.load().then(() => this.attachSync());
    this.defineRoutes();
  }

  // ── the encrypted account ──────────────────────────────────────────────
  private attachSync() {
    const sync = this.sync;
    if (!sync) return;
    const { rows, active } = sync.profiles();
    this.store.profiles = rows;
    this.store.activeProfile = active;
    this.project(true);
    // Never let a fault here reach the feed: an exception in a runtime
    // listener makes the feed drop the event it was folding (seen in tests).
    sync.subscribe(() => {
      try {
        this.project(false);
      } catch (e) {
        console.error('[primnox web] could not show an update from your account', e);
      }
    });
  }

  /* Folds the account's chats into the store the routes read, and tells the
     open interface about other devices' turns as the desktop backend would.
     A turn still running here keeps its own row: the log echoes it late. */
  private project(initial: boolean) {
    const sync = this.sync!;
    let listChanged = false;
    for (const sc of sync.snapshot()) {
      const had = this.store.conversations.get(sc.id);
      if (sc.deleted) {
        if (had) {
          for (const t of this.store.peekTurns(sc.id)) this.running.get(t.turn_id)?.abort();
          this.store.conversations.delete(sc.id);
          this.store.setTurns(sc.id, []);
          listChanged = true;
        }
        continue;
      }
      const local = this.store.peekTurns(sc.id);
      const byId = new Map(local.map((t) => [t.turn_id, t]));
      const synced = new Set(sc.turns.map((t) => t.id));
      const list: TurnRow[] = sc.turns.map((st) =>
        this.running.has(st.id) && byId.has(st.id) ? byId.get(st.id)! : turnRowFrom(sc.id, st),
      );
      // This device's turns the log hasn't echoed yet, or that never reached it.
      for (const t of local) if (!synced.has(t.turn_id)) list.push(t);
      this.store.setTurns(sc.id, list);

      const row: ConversationRow = {
        id: sc.id,
        title: sc.title ?? had?.title ?? titleFrom(sc.turns[0]?.userText ?? ''),
        created_at: had?.created_at ?? sc.createdAt,
        updated_at: Math.max(had?.updated_at ?? 0, sc.updatedAt),
        pinned_at: sc.pinnedAt,
        archived_at: sc.archivedAt,
        folder_id: sc.folderId,
        incognito: false,
        memory_off: sc.memoryOff,
        turn_count: list.length,
      };
      if (
        !had ||
        had.title !== row.title ||
        !!had.pinned_at !== !!row.pinned_at ||
        !!had.archived_at !== !!row.archived_at ||
        had.folder_id !== row.folder_id ||
        had.turn_count !== row.turn_count
      )
        listChanged = true;
      this.store.conversations.set(sc.id, had ? Object.assign(had, row) : row);

      for (const st of sc.turns) {
        if (this.mine.has(st.id)) continue;
        if (initial) {
          this.known.set(st.id, { status: st.status, len: st.assistantText.length });
          continue;
        }
        this.announce(sc.id, st);
      }
    }
    // The rail re-reads the list on this event (app/data/useChat.ts).
    if (listChanged && !initial) this.bus.emit(null, null, 'conversation.titled', {});
  }

  /** Another device's turn, as live events for the open chat. */
  private announce(cid: string, st: SyncedTurn) {
    const prev = this.known.get(st.id);
    const done = st.status === 'completed' || st.status === 'failed' || st.status === 'cancelled';
    if (prev && (prev.status === 'completed' || prev.status === 'failed' || prev.status === 'cancelled')) return;
    if (!prev) {
      this.bus.emit(cid, st.id, 'turn.created', {
        user_message: { text: st.userText },
        retry_of: st.retryOf,
        turn: { id: st.id, seq_in_conversation: st.seq },
      });
    }
    const len = prev?.len ?? 0;
    if (!done && st.status !== (prev?.status ?? 'queued')) this.bus.emit(cid, st.id, 'turn.status', { status: st.status });
    if (!done && st.assistantText.length > len) this.bus.emit(cid, st.id, 'token', { text: st.assistantText.slice(len) });
    if (st.status === 'completed') this.bus.emit(cid, st.id, 'turn.completed', { assistant_message: { text: st.assistantText } });
    else if (st.status === 'failed')
      this.bus.emit(cid, st.id, 'turn.failed', st.error ?? { code: 'error', message: 'The reply stopped with an error.', retryable: true });
    else if (st.status === 'cancelled') this.bus.emit(cid, st.id, 'turn.cancelled', { partial_text: st.assistantText });
    this.known.set(st.id, { status: st.status, len: st.assistantText.length });
  }

  private async setMeta(c: ConversationRow, patch: ConversationMetaPatch) {
    if (!this.sync || c.incognito) return;
    try {
      await this.sync.setMeta(c.id, patch);
    } catch {
      throw new HttpError(503, 'That change couldn\u2019t be saved to your account. Check your connection, then try again.');
    }
  }

  /** Provider keys: this browser's store, and the vault when signed in. */
  private async saveProfiles() {
    await this.store.saveProfiles();
    if (this.sync) {
      try {
        await this.sync.saveProfiles(this.store.profiles, this.store.activeProfile);
      } catch {
        throw new HttpError(503, 'Your models couldn\u2019t be saved to your account. Check your connection, then try again.');
      }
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

  async handle(method: string, url: URL, body: any): Promise<{ status: number; json: unknown }> {
    await this.ready;
    const path = url.pathname.replace(/\/+$/, '') || '/';
    for (const r of this.routes) {
      if (r.method !== method) continue;
      const m = r.pattern.exec(path);
      if (!m) continue;
      const params: Record<string, string> = {};
      r.keys.forEach((k, i) => (params[k] = decodeURIComponent(m[i + 1]!)));
      try {
        return { status: 200, json: await r.fn({ method, path, query: url.searchParams, body }, params) };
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
    this.on('POST', '/account/signout', async () => {
      await this.sync?.signOut();
      this.onSignedOut?.();
      return { state: 'signed_out', user: null, pending: null };
    });
    this.on('GET', '/account', () => ({
      state: 'signed_in',
      user: { name: null, email: this.sync?.account().email ?? null, avatar_url: null, provider: this.sync ? 'email' : 'web' },
      // Saved in this browser, so the desktop's "couldn't save to the keychain" warning doesn't apply.
      credentials_saved: true,
      pending: null,
      github: { connected: false, login: null, avatar_url: null, reauth_needed: false, credentials_saved: false, device: null },
      backup: { state: 'off', repo_full_name: null, repo_url: null, install_url: null, last_pushed_at: null, last_error: null },
      beta: { checkin: false, escrow: false, escrow_withdraw_pending: false, escrow_pushed_at: null, escrow_error: null, escrow_warning: '' },
      revoke_url: '',
    }));

    // Background jobs and the tool catalogue are desktop features: empty here.
    this.on('GET', '/tasks', () => ({ tasks: [] }));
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
      folders: [],
    }));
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
      await this.store.saveConversations();
      return row;
    });
    this.on('PATCH', '/conversations/{id}', async ({ body }, { id }) => {
      const c = this.conversation(id);
      if (typeof body?.title === 'string') c.title = body.title.trim().slice(0, TITLE_MAX) || DEFAULT_TITLE;
      if ('pinned' in (body ?? {})) c.pinned_at = body.pinned ? Date.now() : null;
      if ('archived' in (body ?? {})) c.archived_at = body.archived ? Date.now() : null;
      if ('memory_off' in (body ?? {})) c.memory_off = !!body.memory_off;
      if ('folder_id' in (body ?? {})) c.folder_id = body.folder_id || null;
      await this.store.saveConversations();
      const patch: ConversationMetaPatch = {};
      if (typeof body?.title === 'string') patch.title = c.title;
      if ('pinned' in (body ?? {})) patch.pinned = !!body.pinned;
      if ('archived' in (body ?? {})) patch.archived = !!body.archived;
      if ('memory_off' in (body ?? {})) patch.memory_off = c.memory_off;
      if ('folder_id' in (body ?? {})) patch.folder_id = c.folder_id;
      await this.setMeta(c, patch);
      return { ...c };
    });
    this.on('DELETE', '/conversations/{id}', async (_r, { id }) => {
      for (const t of await this.store.turnsOf(id)) this.running.get(t.turn_id)?.abort();
      const c = this.store.conversations.get(id);
      if (c) await this.setMeta(c, { deleted: true });
      await this.store.deleteConversation(id);
      return { ok: true, id };
    });
    this.on('GET', '/conversations/{id}/history', async (_r, { id }) => {
      const c = this.store.conversations.get(id);
      if (!c) return { turns: [], head: this.bus.current(), gone: true };
      return {
        turns: (await this.store.turnsOf(id)).map(publicTurn),
        head: this.bus.current(),
        incognito: c.incognito,
        memory_off: c.memory_off,
      };
    });
    this.on('GET', '/conversations/{id}/feedback', () => ({ feedback: {} }));
    this.on('POST', '/conversations/{id}/turns', ({ body }, { id }) =>
      this.createTurn(id, String(body?.text ?? ''), null, body?.model_profile),
    );
    this.on('DELETE', '/turns/{id}', (_r, { id }) => {
      this.running.get(id)?.abort();
      return { ok: true, turn_id: id };
    });
    this.on('POST', '/turns/{id}/retry', async ({ body }, { id }) => {
      const found = await this.findTurn(id);
      if (!found) throw new HttpError(404, 'That message no longer exists. It may have been deleted.');
      const text = typeof body?.text === 'string' ? body.text : found.turn.user_message.text;
      return this.createTurn(found.turn.conversation_id, text, id, body?.model_profile);
    });

    this.on('GET', '/search', ({ query }) => {
      const q = (query.get('q') ?? '').trim().toLowerCase();
      const conversations = q
        ? this.listConversations(false)
            .filter((c) => c.title.toLowerCase().includes(q))
            .map((c) => ({ id: c.id, title: c.title, archived: false, snippet: '' }))
        : [];
      return { conversations, documents: [] };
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
        api_key: typeof body?.api_key === 'string' && body.api_key ? body.api_key : prev?.api_key ?? '',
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
  private listConversations(archived: boolean): ConversationRow[] {
    const all = [...this.store.conversations.values()].filter((c) => !!c.archived_at === archived);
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
      primary: this.store.activeProfile,
    };
  }

  private async createTurn(cid: string, rawText: string, retryOf: string | null, profileName?: unknown) {
    const text = rawText.trim();
    if (!text) throw new HttpError(400, 'Type a message first.');
    const c = this.conversation(cid);
    const list = await this.store.turnsOf(cid);
    const now = Date.now();
    const turn: TurnRow = {
      turn_id: `turn_${crypto.randomUUID()}`,
      conversation_id: cid,
      seq: list.length + 1,
      status: 'queued',
      retry_of: retryOf,
      user_message: { text, partial: false, blocks: [], created_at: now },
      assistant_message: null,
      error: null,
    };
    list.push(turn);
    // A "New Chat" takes its name from its first message, as on desktop.
    if (c.title === DEFAULT_TITLE && list.length === 1) {
      c.title = titleFrom(text);
      void this.setMeta(c, { title: c.title }).catch(() => undefined);
    }
    this.mine.add(turn.turn_id);
    c.turn_count = list.length;
    c.updated_at = now;
    await Promise.all([this.store.saveTurns(cid), this.store.saveConversations()]);

    this.bus.emit(cid, turn.turn_id, 'turn.created', {
      user_message: { text },
      retry_of: retryOf,
      turn: { id: turn.turn_id, seq_in_conversation: turn.seq },
    });
    // Copied before the run starts: it moves the same row on synchronously.
    const answer = structuredClone(publicTurn(turn));
    void this.runTurn(turn, list, typeof profileName === 'string' ? profileName : null);
    return answer;
  }

  /** The model call for one turn: stream, batch, persist, and say how it ended. */
  private async runTurn(turn: TurnRow, list: TurnRow[], profileName: string | null): Promise<void> {
    const cid = turn.conversation_id;
    const tid = turn.turn_id;
    const setStatus = (status: string) => {
      turn.status = status;
      this.bus.emit(cid, tid, 'turn.status', { status });
    };
    const fail = async (code: string, message: string, retryable: boolean) => {
      turn.status = 'failed';
      turn.error = { code, message, retryable };
      await this.store.saveTurns(cid);
      this.bus.emit(cid, tid, 'turn.failed', { code, message, retryable });
    };

    const profile = this.activeProfile(profileName);
    if (!profile || !profile.api_key) {
      await fail(
        'provider_auth',
        'No model is set up yet. Open Settings, then Models, and add a provider with its API key.',
        false,
      );
      return;
    }

    const ac = new AbortController();
    this.running.set(tid, ac);
    setStatus('thinking');

    // Earlier turns of this chat, oldest first. A turn that was retried is
    // replaced by its retry, and one with no reply sends only its question.
    const retried = new Set(list.map((t) => t.retry_of).filter(Boolean));
    const clean: ChatMessage[] = [];
    for (const t of list) {
      if (t === turn) break;
      if (retried.has(t.turn_id)) continue;
      clean.push({ role: 'user', content: t.user_message.text });
      if (t.assistant_message?.text) clean.push({ role: 'assistant', content: t.assistant_message.text });
    }
    clean.push({ role: 'user', content: turn.user_message.text });

    const conv = this.store.conversations.get(cid);
    const source: AsyncIterable<StreamEvent> =
      this.sync && conv && !conv.incognito
        ? this.syncedStream(turn, clean.slice(0, -1), profile, ac)
        : this.router.stream(
            { system: SYSTEM_PROMPT, messages: clean, profile: toModelProfile(profile), signal: ac.signal },
            {},
          );

    let text = '';
    let pending = '';
    let timer: ReturnType<typeof setTimeout> | null = null;
    let streaming = false;
    // Same batching as web/client's turn driver: the interface re-renders per
    // event, so a token per event on a slow laptop is a re-render per token.
    const flush = () => {
      if (timer) clearTimeout(timer);
      timer = null;
      if (!pending) return;
      this.bus.emit(cid, tid, 'token', { text: pending });
      pending = '';
    };

    try {
      for await (const ev of source) {
        if (ac.signal.aborted) break;
        if (ev.type === 'token') {
          if (!streaming) {
            streaming = true;
            setStatus('streaming');
          }
          text += ev.text;
          pending += ev.text;
          if (!timer) timer = setTimeout(flush, this.flushMs);
        } else if (ev.type === 'error') {
          if (ev.code === 'cancelled_by_user' || ac.signal.aborted) break;
          flush();
          turn.assistant_message = text ? { text, partial: true, blocks: [], created_at: Date.now() } : null;
          await fail(ev.code, friendlyModelError(ev.code, ev.message), ev.retryable);
          return;
        }
      }
    } catch (e) {
      if (!ac.signal.aborted) {
        flush();
        await fail('provider_unreachable', 'The model couldn’t be reached. Check your connection, then try again.', true);
        return;
      }
    } finally {
      this.running.delete(tid);
    }
    flush();

    if (ac.signal.aborted) {
      turn.status = 'cancelled';
      turn.assistant_message = { text, partial: true, blocks: [], created_at: Date.now() };
      await this.store.saveTurns(cid);
      this.bus.emit(cid, tid, 'turn.cancelled', { partial_text: text });
      return;
    }
    turn.status = 'completed';
    turn.model = profile.model;
    turn.assistant_message = { text, partial: false, blocks: [], created_at: Date.now() };
    await this.store.saveTurns(cid);
    this.bus.emit(cid, tid, 'turn.completed', { assistant_message: { text } });
  }

  /* A signed-in turn: web/client seals it into the account's log as it
     streams, and its tokens reach this page as they arrive, the same events
     the local model loop produces. */
  private async *syncedStream(
    turn: TurnRow,
    history: ChatMessage[],
    profile: ProfileRow,
    ac: AbortController,
  ): AsyncGenerator<StreamEvent> {
    const sync = this.sync!;
    const queue: StreamEvent[] = [];
    let finished = false;
    let wake: (() => void) | null = null;
    const nudge = () => {
      wake?.();
      wake = null;
    };
    const push = (e: StreamEvent) => {
      queue.push(e);
      nudge();
    };
    const stop = () => sync.cancel(turn.turn_id);
    ac.signal.addEventListener('abort', stop, { once: true });
    sync
      .send({
        conversationId: turn.conversation_id,
        turnId: turn.turn_id,
        text: turn.user_message.text,
        retryOf: turn.retry_of,
        history: history.map((m) => ({ role: m.role as 'user' | 'assistant', text: m.content })),
        profileName: profile.name,
        systemPrompt: SYSTEM_PROMPT,
        onEvent: (e) => {
          if (e.type === 'token') push({ type: 'token', text: e.text });
          else if (e.type === 'error') push({ type: 'error', code: e.code as ErrorCode, message: e.message, retryable: e.retryable });
        },
      })
      .catch(() => push({ type: 'error', code: 'internal', message: SAVE_FAILED, retryable: true }))
      .finally(() => {
        finished = true;
        ac.signal.removeEventListener('abort', stop);
        nudge();
      });
    for (;;) {
      if (queue.length) {
        yield queue.shift()!;
        continue;
      }
      if (finished) return;
      await new Promise<void>((r) => (wake = r));
    }
  }
}

const SYSTEM_PROMPT =
  'You are Primnox, a helpful assistant. Answer clearly and directly. Use Markdown when it helps.';

function titleFrom(text: string): string {
  const one = text.replace(/\s+/g, ' ').trim();
  return one.length > TITLE_MAX ? `${one.slice(0, TITLE_MAX - 1).trimEnd()}…` : one || DEFAULT_TITLE;
}

function turnRowFrom(cid: string, st: SyncedTurn): TurnRow {
  const done = st.status === 'completed';
  return {
    turn_id: st.id,
    conversation_id: cid,
    seq: st.seq,
    status: st.status,
    retry_of: st.retryOf,
    user_message: { text: st.userText, partial: false, blocks: [], created_at: st.createdAt },
    assistant_message: st.assistantText ? { text: st.assistantText, partial: !done, blocks: [], created_at: st.createdAt } : null,
    error: st.error,
  };
}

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

function friendlyModelError(code: string, message: string): string {
  switch (code) {
    case 'provider_auth':
      return 'The provider turned down the API key. Check it in Settings, then Models.';
    case 'provider_rate_limited':
      return 'The provider is limiting requests right now. Wait a moment, then try again.';
    case 'model_unavailable':
      return 'That model isn’t available from the provider. Pick another one in the model menu.';
    default:
      return message && !/^\d{3}\b/.test(message)
        ? message
        : 'The model stopped with an error. Try again.';
  }
}

// ── installing it in the page ───────────────────────────────────────────────

/** Answer the interface's requests to WEB_API from `backend`, in this page. */
/** What install() routes to: the full backend, or sign-in only before the vault opens. */
export type Handles = Pick<WebBackend, 'handle' | 'bus'>;

export function install(backend: Handles): void {
  const realFetch = window.fetch.bind(window);
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    // Relative to the page, as fetch itself resolves them: `new URL('/x')` alone throws.
    const url = new URL(typeof input === 'string' ? input : input instanceof URL ? input.href : input.url, window.location.href);
    if (url.origin !== WEB_API) return realFetch(input as RequestInfo, init);
    const method = (init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase();
    let body: unknown = undefined;
    const raw = init?.body;
    if (typeof raw === 'string' && raw) {
      try {
        body = JSON.parse(raw);
      } catch {
        body = raw;
      }
    }
    const { status, json } = await backend.handle(method, url, body);
    return new Response(JSON.stringify(json), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const RealWS = window.WebSocket;
  const wsOrigin = WEB_API.replace(/^http/, 'ws');
  const Patched = function (this: unknown, url: string | URL, protocols?: string | string[]) {
    if (String(url).startsWith(wsOrigin)) return new FakeSocket(backend.bus);
    return new RealWS(url, protocols);
  } as unknown as typeof WebSocket;
  Object.assign(Patched, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });
  Patched.prototype = RealWS.prototype;
  window.WebSocket = Patched;
}
