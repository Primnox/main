/* Primnox Web's engine: the signed-in person's chats, sealed, synced, cached.
 *
 * What makes it fast, measured against the v1 runtime it replaces:
 *
 * - One row per chat and per turn, replaced in place (web/server records.ts),
 *   not an event per streamed token batch kept forever. An exchange is one
 *   row, deflated before sealing when long.
 * - The model answers first. Saving is write-behind: writes made in the same
 *   moment (a turn and its chat's new title) go to the server as one request,
 *   from an outbox that survives a closed tab and retries when back online.
 * - Opens from this browser's cache (sealed rows in IndexedDB) and asks the
 *   server only for what changed since last time.
 * - Decrypts lazily: chat titles at open, a chat's turns only when it's
 *   opened. Ordering and counts come from row metadata, with no decryption.
 * - Other devices see a reply stream over a sealed broadcast that touches no
 *   database; a "changed" ping tells them to fetch the final rows.
 *
 * The routes in ../backend.ts use this through ChatStore, the same interface
 * the one-browser WebStore has, in the desktop interface's own shapes: there
 * is no second format to translate. */
import type { ArtifactRec } from '../artifacts';
import type { ChatStore, ConversationRow, FolderRow, KV, ProfileRow, RemoteChange, TurnRow } from '../store';
import { ACCOUNT_FULL, HttpFail, type Cache, type Live, type RecordsApi, type Row } from './io';
import type { FileMeta } from '../files';
import { noMark, type Fact, type ReadMark } from '../memory/store';
import { openLive, openRecord, sealLive, sealRecord, type Kind } from './seal';

type ConvBody = Pick<ConversationRow, 'title' | 'created_at' | 'pinned_at' | 'archived_at' | 'folder_id' | 'memory_off' | 'named' | 'looked_at'>;

/** Streaming text for one turn, as broadcast between devices. */
type LiveMsg =
  | { p: number }
  | { x: string }
  | { t: string; c: string; o: number; d: string; s: string; u?: string; r?: string | null; q?: number };

export type KeyStore = {
  load(): { profiles: ProfileRow[]; active: string | null };
  save(profiles: ProfileRow[], active: string | null): Promise<void>;
};

export type EngineDeps = {
  dek: CryptoKey;
  api: RecordsApi;
  cache: Cache;
  live?: Live | null;
  /** drafts: this device only */
  kv: KV;
  keys: KeyStore;
  /** ms to gather writes into one request. Default 25. */
  batchMs?: number;
  /** ms between background checks while the page is visible. Default 60 s. */
  pollMs?: number;
  now?: () => number;
  /** Saving to the account has been failing (false), or works again (true). */
  onSaving?: (ok: boolean, full?: boolean) => void;
  /** Was the account started over in another browser (Session.startedOver)? Asked when what the server has doesn't fit what is here. */
  startedOver?: () => Promise<boolean>;
  /** It was: nothing here is this account's any more, and the page has to begin again. */
  onStartedOver?: () => void;
};

const SETTINGS_ID = 'set_main';
/** The attachment list (files.ts), sealed like settings. A 'set' row, so the server needs no new kind. */
const FILES_ID = 'set_files';
/** One record per artifact (artifacts.ts): set_art_… , also a 'set' row. */
const ARTIFACT_PREFIX = 'set_';
/** One record per project: set_folder_… */
const isFolderRecord = (id: string) => id.startsWith('set_folder_');
const isArtifactRecord = (id: string) => id.startsWith('set_art_');
/** One record per remembered fact: set_mem_… . How far the chats were read is one more. A page from before these passes them over. */
const isMemoryRecord = (id: string) => id.startsWith('set_mem_');
const MARK_ID = 'set_memread';
const MAX_BATCH = 200;
/* The server keeps room of their own for saves up to 256 KB (web/server/src/inflight.ts), so that big uploads can't
   keep them out. As one 2 MB save on a slow line, with six accounts pushing uploads at the server, two people in five got
   nothing through in three tries (2026-12-28). In pieces this size each is in within seconds, and what got through stays. */
const MAX_BATCH_BYTES = 200 * 1024;

/** The next records to send, oldest first: at least one, however big it is. */
export function nextBatch(rows: Iterable<Row>): Row[] {
  const batch: Row[] = [];
  let bytes = 0;
  for (const r of rows) {
    bytes += (r.body?.length ?? 0) + 250; // sealed text is plain letters; 250 for the ids and names around it
    if (batch.length && (bytes > MAX_BATCH_BYTES || batch.length >= MAX_BATCH)) break;
    batch.push(r);
  }
  return batch;
}
/** The server takes 512 KB a record (web/server records.ts MAX_BODY). */
const MAX_SEALED = 512 * 1024;
/** Said only once it has lasted: a blip that fixes itself is nobody's business. */
const SAY_UNSAVED_MS = 5000;
const TERMINAL = new Set(['completed', 'failed', 'cancelled']);

export class Engine implements ChatStore {
  conversations = new Map<string, ConversationRow>();
  profiles: ProfileRow[] = [];
  activeProfile: string | null = null;
  settings: Record<string, unknown> = {};
  drafts: Record<string, string> = {};
  files: FileMeta[] = [];
  artifacts = new Map<string, ArtifactRec>();
  folders = new Map<string, FolderRow>();
  memories = new Map<string, Fact>();
  memoryMark: ReadMark = noMark();

  /** Every record known here, sealed, by id. */
  private rows = new Map<string, Row>();
  /** cid → its turn ids */
  private turnIds = new Map<string, Set<string>>();
  /** cid → decrypted turns, for chats that were opened */
  private turns = new Map<string, TurnRow[]>();
  private opening = new Map<string, Promise<TurnRow[]>>();
  /** other devices' turns mid-stream, by turn id */
  private live = new Map<string, TurnRow>();
  private cursor = 0;
  private outbox = new Map<string, Row>();
  private dirty = new Set<string>();
  private removed = new Set<string>();
  private listeners = new Set<(e: RemoteChange) => void>();
  private sealing: Promise<unknown> = Promise.resolve();
  private flushTimer: ReturnType<typeof setTimeout> | null = null;
  private flushing: Promise<void> | null = null;
  private retryMs = 0;
  private failingSince: number | null = null;
  private texts = new Map<string, { key: string; text: string }>();
  private syncing: Promise<void> | null = null;
  private syncAgain = false;
  private askedWhose = false;
  private saveTimer: ReturnType<typeof setTimeout> | null = null;
  private stops: (() => void)[] = [];
  private now: () => number;
  /** Measured: the last open, for the boot log and tests. */
  readonly stats = { openMs: 0, decrypted: 0, rows: 0, requests: 0 };

  constructor(private d: EngineDeps) {
    this.now = d.now ?? Date.now;
  }

  // ── open ───────────────────────────────────────────────────────────────

  /** Saved models changed outside the engine (the beta credit arrived late). */
  reloadKeys(): void {
    const keys = this.d.keys.load();
    this.profiles = keys.profiles;
    this.activeProfile = keys.active;
  }

  async load(): Promise<void> {
    const t0 = performance.now();
    const [kept, drafts] = await Promise.all([this.d.cache.load(), this.d.kv.get<Record<string, string>>('drafts')]);
    let cached = kept;
    if (!(await this.opensWithThis(kept))) {
      await this.d.cache.clear().catch(() => undefined);
      cached = { rows: [], cursor: 0, outbox: [] };
    }
    const keys = this.d.keys.load();
    this.profiles = keys.profiles;
    this.activeProfile = keys.active;
    for (const r of cached.rows) this.index(r);
    for (const r of cached.outbox) {
      this.outbox.set(r.id, r);
      this.index(r);
    }
    this.cursor = cached.cursor;
    // Chats and settings only; turns wait until their chat is opened.
    await Promise.all(
      [...this.rows.values()].filter((r) => r.kind !== 'turn' && !r.deleted && r.body).map((r) => this.applyMeta(r)),
    );
    for (const cid of this.conversations.keys()) this.refreshCounts(cid);
    // Only this account's: drafts used to be kept under one name for everyone who used the browser.
    this.drafts = Object.fromEntries(Object.entries(drafts ?? {}).filter(([cid]) => this.conversations.has(cid)));
    this.stats.openMs = Math.round(performance.now() - t0);
    this.stats.rows = this.rows.size;

    const live = this.d.live;
    if (live) this.stops.push(live.subscribe((b) => void this.onLive(b)));
    if (typeof window !== 'undefined') {
      const wake = () => {
        if (document.visibilityState !== 'hidden') {
          void this.sync();
          this.scheduleFlush(0);
        }
      };
      window.addEventListener('online', wake);
      document.addEventListener('visibilitychange', wake);
      // A page about to go: write the last words to this browser now, not in a moment.
      const leave = () => void this.persist();
      window.addEventListener('pagehide', leave);
      this.stops.push(() => {
        window.removeEventListener('pagehide', leave);
        window.removeEventListener('online', wake);
        document.removeEventListener('visibilitychange', wake);
      });
      const poll = setInterval(() => document.visibilityState === 'visible' && void this.sync(), this.d.pollMs ?? 60_000);
      this.stops.push(() => clearInterval(poll));
    }
    // What changed elsewhere since the cache was written, and anything this
    // device wrote but never got to send.
    void this.sync();
    if (this.outbox.size) this.scheduleFlush(0);
  }

  /** Is what this browser kept sealed with this key? Not when the account was started over in another browser (Session.startOver):
   *  the server's count began again at 1 then, and going on from the old place would never see what is new. One that opens is
   *  enough, so a damaged record doesn't cost the rest. The smallest first: chats, before turns and artifacts. */
  private async opensWithThis({ rows, outbox }: { rows: Row[]; outbox: Row[] }): Promise<boolean> {
    const sealed = [...outbox, ...rows].filter((r) => r.body && !r.deleted).sort((a, b) => a.body!.length - b.body!.length);
    for (const r of sealed)
      if (
        await openRecord(this.d.dek, r.kind, r.id, r.body!).then(
          () => true,
          () => false,
        )
      )
        return true;
    return !sealed.length;
  }

  /** Started over elsewhere while this one is open: let go of it all, send nothing more, and say so. */
  private async startedOver(): Promise<boolean> {
    if (!(await this.d.startedOver?.().catch(() => false))) return false;
    this.close();
    this.outbox.clear();
    await this.d.cache.clear().catch(() => undefined);
    this.d.onStartedOver?.();
    return true;
  }

  close(): void {
    for (const s of this.stops.splice(0)) s();
    if (this.flushTimer) clearTimeout(this.flushTimer);
    if (this.saveTimer) clearTimeout(this.saveTimer);
    this.d.live?.close();
  }

  onRemote(fn: (e: RemoteChange) => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private emit(e: RemoteChange) {
    for (const l of this.listeners) {
      try {
        l(e);
      } catch (err) {
        console.error('[primnox web] a listener failed on an update from your account', err);
      }
    }
  }

  // ── reading ────────────────────────────────────────────────────────────

  peekTurns(cid: string): TurnRow[] {
    return this.turns.get(cid) ?? [];
  }

  turnsOf(cid: string): Promise<TurnRow[]> {
    const have = this.turns.get(cid);
    if (have) return Promise.resolve(have);
    let p = this.opening.get(cid);
    if (!p) {
      p = (async () => {
        const ids = [...(this.turnIds.get(cid) ?? [])];
        const opened = await Promise.all(ids.map((id) => this.openTurn(this.rows.get(id)!)));
        const list = opened.filter((t): t is TurnRow => !!t);
        for (const t of this.live.values()) if (t.conversation_id === cid && !list.some((x) => x.turn_id === t.turn_id)) list.push(t);
        list.sort(byOrder);
        // A turn saved while this was decrypting is already in the list it made.
        const raced = this.turns.get(cid);
        if (raced) return raced;
        this.turns.set(cid, list);
        this.opening.delete(cid);
        return list;
      })();
      this.opening.set(cid, p);
    }
    return p;
  }

  private async openTurn(r: Row | undefined): Promise<TurnRow | null> {
    if (!r?.body || r.deleted) return null;
    try {
      this.stats.decrypted++;
      return await openRecord<TurnRow>(this.d.dek, 'turn', r.id, r.body);
    } catch {
      return null; // not ours or damaged: leave it out rather than fail the chat
    }
  }

  // ── writing ────────────────────────────────────────────────────────────

  saveConversation(c: ConversationRow): Promise<void> {
    if (c.incognito) return Promise.resolve();
    this.conversations.set(c.id, c);
    const body: ConvBody = {
      title: c.title,
      created_at: c.created_at,
      pinned_at: c.pinned_at,
      archived_at: c.archived_at,
      folder_id: c.folder_id,
      memory_off: c.memory_off,
      ...(c.named && { named: c.named, looked_at: c.looked_at ?? 0 }),
    };
    return this.write('conv', c.id, c.id, body);
  }

  saveTurn(t: TurnRow): Promise<void> {
    const c = this.conversations.get(t.conversation_id);
    if (!c || c.incognito) return Promise.resolve();
    let ids = this.turnIds.get(t.conversation_id);
    if (!ids) this.turnIds.set(t.conversation_id, (ids = new Set()));
    ids.add(t.turn_id);
    if (!this.turns.has(t.conversation_id) && !this.opening.has(t.conversation_id)) this.turns.set(t.conversation_id, [t]);
    c.turn_count = ids.size;
    c.updated_at = Math.max(c.updated_at, this.now());
    return this.write('turn', t.turn_id, t.conversation_id, t);
  }

  async deleteConversation(cid: string): Promise<void> {
    const c = this.conversations.get(cid);
    this.dropConversation(cid);
    if (c?.incognito) return;
    await this.write('conv', cid, cid, null);
  }

  saveSettings(): Promise<void> {
    return this.write('set', SETTINGS_ID, null, this.settings);
  }

  saveFiles(): Promise<void> {
    return this.write('set', FILES_ID, null, { files: this.files });
  }

  saveArtifact(a: ArtifactRec): Promise<void> {
    this.artifacts.set(a.id, a);
    if (this.conversations.get(a.conversation_id)?.incognito) return Promise.resolve();
    return this.write('set', ARTIFACT_PREFIX + a.id, null, a);
  }

  deleteArtifact(id: string): Promise<void> {
    const had = this.artifacts.get(id);
    this.artifacts.delete(id);
    if (had && this.conversations.get(had.conversation_id)?.incognito) return Promise.resolve();
    return this.write('set', ARTIFACT_PREFIX + id, null, null);
  }

  async saveFolder(f: FolderRow): Promise<void> {
    await this.write('set', `set_${f.id}`, null, f);
    this.folders.set(f.id, f);
  }

  async deleteFolder(id: string): Promise<void> {
    await this.write('set', `set_${id}`, null, null);
    this.folders.delete(id);
  }

  async saveMemory(f: Fact): Promise<void> {
    this.memories.set(f.id, f);
    await this.write('set', `set_${f.id}`, null, f);
  }

  async dropMemory(id: string): Promise<void> {
    this.memories.delete(id);
    await this.write('set', `set_${id}`, null, null);
  }

  async saveMemoryMark(): Promise<void> {
    await this.write('set', MARK_ID, null, this.memoryMark);
  }

  async saveDrafts(): Promise<void> {
    await this.d.kv.set('drafts', this.drafts);
  }

  saveProfiles(): Promise<void> {
    return this.d.keys.save(this.profiles, this.activeProfile);
  }

  checkpointTurn(t: TurnRow): Promise<void> {
    const c = this.conversations.get(t.conversation_id);
    if (!c || c.incognito) return Promise.resolve();
    return this.write('turn', t.turn_id, t.conversation_id, t, true);
  }

  stopTurn(tid: string): void {
    const live = this.d.live;
    if (live) void sealLive(this.d.dek, { x: tid } satisfies LiveMsg).then((b) => live.publish(b));
  }

  async textOf(cid: string): Promise<string> {
    const ids = [...(this.turnIds.get(cid) ?? [])];
    const key = ids.map((id) => `${id}:${this.rows.get(id)?.ts ?? 0}`).join();
    const had = this.texts.get(cid);
    if (had?.key === key) return had.text;
    const turns = this.turns.get(cid) ?? (await Promise.all(ids.map((id) => this.openTurn(this.rows.get(id))))).filter((t): t is TurnRow => !!t).sort(byOrder);
    const text = turns.map((t) => `${t.user_message.text}\n${t.assistant_message?.text ?? ''}`).join('\n');
    this.texts.set(cid, { key, text });
    return text;
  }

  /** Send what's waiting, then forget this account in this browser. What couldn't be
   *  sent is kept (sealed) rather than lost; signing in again here sends it. */
  async forget(): Promise<void> {
    this.scheduleFlush(0);
    await Promise.race([this.sealing.then(() => this.flush()), new Promise((r) => setTimeout(r, 3000))]).catch(() => undefined);
    this.close();
    await this.d.kv.del('drafts').catch(() => undefined);
    if (this.outbox.size) await this.persist();
    else await this.d.cache.clear().catch(() => undefined);
  }

  /** The account is deleted: what was waiting to be sent isn't, and nothing of it stays in this browser. */
  async erase(): Promise<void> {
    await this.sealing;
    this.close();
    this.outbox.clear();
    await this.d.kv.del('drafts').catch(() => undefined);
    await this.d.cache.clear().catch(() => undefined);
  }

  /** Seal, keep locally, queue for the server. Resolves once it's safe on this device. */
  private write(kind: Kind, id: string, cid: string | null, value: unknown | null, local = false): Promise<void> {
    const ts = this.now();
    // Sealed in call order, so a later write of a row can't land before an earlier one.
    const p = this.sealing.then(async () => {
      const body = value === null ? null : await sealRecord(this.d.dek, kind, id, value);
      // Deleted while its last words were still being sealed: nothing brings it back.
      if (kind === 'turn' && cid && !this.conversations.has(cid)) return;
      const keep = local || (body?.length ?? 0) > MAX_SEALED;
      const row: Row = { id, kind, conversation_id: cid, seq: 0, ts, deleted: value === null, body, ...(keep ? { local: true } : {}) };
      this.rows.set(id, row);
      if (keep) {
        this.outbox.delete(id);
        this.dirty.add(id);
        this.scheduleSave();
        return;
      }
      this.outbox.set(id, row);
      this.dirty.add(id);
      this.removed.delete(id);
      this.scheduleSave();
      this.scheduleFlush(this.d.batchMs ?? 25);
    });
    this.sealing = p.catch(() => undefined);
    return p;
  }

  private scheduleFlush(ms: number) {
    if (this.flushTimer) return;
    this.flushTimer = setTimeout(() => {
      this.flushTimer = null;
      void this.flush();
    }, ms);
  }

  /** Send the outbox, a batch per request. Safe to call any time. */
  flush(): Promise<void> {
    if (this.flushing) return this.flushing;
    if (!this.outbox.size) return Promise.resolve();
    // Cleared below only if it's still this run: an async body that finishes
    // before the assignment would otherwise leave a settled promise here for
    // good, and nothing would ever be sent again (found by the engine tests).
    const run = (async () => {
      try {
        while (this.outbox.size) {
          const batch = nextBatch(this.outbox.values());
          this.stats.requests++;
          const head = await this.send(batch);
          this.retryMs = 0;
          if (this.failingSince !== null) {
            this.failingSince = null;
            this.d.onSaving?.(true);
          }
          this.scheduleSave();
          if (head) void this.ping(head);
        }
      } catch (e) {
        this.failingSince ??= this.now();
        // Being full doesn't pass by itself, so it is said at once.
        const full = e instanceof HttpFail && e.status === ACCOUNT_FULL;
        if (full || this.now() - this.failingSince >= SAY_UNSAVED_MS) this.d.onSaving?.(false, full);
        // Offline or the server is down: keep the outbox and try again later.
        this.retryMs = Math.min(this.retryMs ? this.retryMs * 2 : 1000, 30_000);
        this.scheduleFlush(this.retryMs);
      }
    })();
    this.flushing = run;
    void run.finally(() => {
      if (this.flushing === run) this.flushing = null;
    });
    return run;
  }

  /** One batch. The server refuses a whole batch for one record it won't take, and
   *  sending that again can never work: it held up every later save, for good. So a
   *  refused batch is split until the record is found, and only that one stays here. */
  private async send(batch: Row[]): Promise<number> {
    let head = 0;
    try {
      head = (await this.d.api.put(batch)).head;
    } catch (e) {
      // The account is full (web/server/src/room.ts). Deleted chats still go, and make room for the rest.
      if (e instanceof HttpFail && e.status === ACCOUNT_FULL) {
        const gone = batch.filter((r) => r.deleted);
        if (!gone.length || gone.length === batch.length) throw e;
        head = await this.send(gone);
        return Math.max(head, await this.send(batch.filter((r) => !r.deleted)));
      }
      if (!(e instanceof HttpFail) || (e.status !== 400 && e.status !== 413)) throw e;
      if (batch.length > 1) {
        const half = batch.length >> 1;
        head = await this.send(batch.slice(0, half));
        return Math.max(head, await this.send(batch.slice(half)));
      }
      console.warn('[primnox web] the server refused a record; it stays in this browser', batch[0]!.id);
      batch[0]!.local = true;
      this.dirty.add(batch[0]!.id);
    }
    for (const r of batch) if (this.outbox.get(r.id) === r) this.outbox.delete(r.id);
    return head;
  }

  // ── sync ───────────────────────────────────────────────────────────────

  /** Fetch and apply everything that changed after the cursor. */
  sync(): Promise<void> {
    if (this.syncing) {
      this.syncAgain = true;
      return this.syncing;
    }
    const run = (async () => {
      try {
        do {
          this.syncAgain = false;
          for (;;) {
            this.stats.requests++;
            const page = await this.d.api.sync(this.cursor);
            // The count went back: another store, or the server's own older copy, which is then read from its start.
            if (page.head < this.cursor) {
              if (await this.startedOver()) return;
              this.cursor = 0;
              continue;
            }
            const strange = await this.apply(page.records);
            // It may have passed the old place already. Asked once: a damaged record stays one.
            if (strange && !this.askedWhose) {
              this.askedWhose = true;
              if (await this.startedOver()) return;
            }
            const last = page.records[page.records.length - 1]?.seq ?? this.cursor;
            this.cursor = page.more ? last : Math.max(last, page.head);
            if (!page.more) break;
          }
          this.scheduleSave();
        } while (this.syncAgain);
      } catch {
        // Next ping, focus, reconnect or poll tries again.
      }
    })();
    this.syncing = run;
    void run.finally(() => {
      if (this.syncing === run) this.syncing = null;
    });
    return run;
  }

  /** True when one of them doesn't open with this key. */
  private async apply(records: Row[]): Promise<boolean> {
    // Decrypt the page in parallel, then fold it in order.
    const fresh = records.filter((r) => {
      if (this.outbox.has(r.id)) return false; // this device's newer write wins
      const had = this.rows.get(r.id);
      if (had?.local && had.ts > r.ts) return false; // newer words kept only here
      if (had && had.body === r.body && had.deleted === r.deleted) {
        had.seq = r.seq; // our own write, back from the server
        this.dirty.add(r.id);
        return false;
      }
      return true;
    });
    const opened = await Promise.all(
      fresh.map((r) => {
        if (r.deleted || !r.body) return null;
        if (r.kind === 'turn') {
          const cid = r.conversation_id!;
          return this.turns.has(cid) || this.live.has(r.id) ? this.openTurn(r) : null;
        }
        return openRecord<unknown>(this.d.dek, r.kind, r.id, r.body).catch(() => null);
      }),
    );
    let listChanged = false;
    fresh.forEach((r, i) => {
      this.index(r);
      this.dirty.add(r.id);
      if (r.kind === 'conv') {
        if (r.deleted) {
          if (this.conversations.has(r.id)) {
            listChanged = true;
            this.emit({ type: 'gone', cid: r.id });
          }
          this.dropConversation(r.id);
        } else if (opened[i]) {
          this.setConversation(r, opened[i] as ConvBody);
          listChanged = true;
        }
      } else if (r.kind === 'set') {
        if (opened[i]) this.applySet(r.id, opened[i]);
        else if (r.deleted && isArtifactRecord(r.id)) this.artifacts.delete(r.id.slice(ARTIFACT_PREFIX.length));
        else if (r.deleted && isFolderRecord(r.id)) this.folders.delete(r.id.slice('set_'.length));
        else if (r.deleted && isMemoryRecord(r.id)) this.memories.delete(r.id.slice('set_'.length));
        // The sidebar lists projects with the chats.
        if (isFolderRecord(r.id)) listChanged = true;
      } else {
        const cid = r.conversation_id!;
        this.refreshCounts(cid);
        listChanged = true;
        const next = opened[i] as TurnRow | null;
        if (!next) return;
        const list = this.turns.get(cid);
        const prev = list?.find((t) => t.turn_id === next.turn_id) ?? this.live.get(next.turn_id) ?? null;
        if (TERMINAL.has(next.status)) this.live.delete(next.turn_id);
        if (list) upsert(list, next);
        this.emit({ type: 'turn', cid, prev, next });
      }
    });
    if (listChanged) this.emit({ type: 'list' });
    // A turn that isn't open here was never tried.
    return fresh.some((r, i) => r.kind !== 'turn' && !r.deleted && !!r.body && !opened[i]);
  }

  // ── live ───────────────────────────────────────────────────────────────

  liveTurn(t: TurnRow, offset: number, delta: string): void {
    const live = this.d.live;
    const c = this.conversations.get(t.conversation_id);
    if (!live || !c || c.incognito) return;
    const msg: LiveMsg = { t: t.turn_id, c: t.conversation_id, o: offset, d: delta, s: t.status };
    if (offset === 0) Object.assign(msg, { u: t.user_message.text, r: t.retry_of, q: t.seq });
    void sealLive(this.d.dek, msg).then((b) => live.publish(b));
  }

  private async ping(head: number) {
    if (this.d.live) this.d.live.publish(await sealLive(this.d.dek, { p: head } satisfies LiveMsg));
  }

  private async onLive(body: string) {
    let m: LiveMsg;
    try {
      m = await openLive<LiveMsg>(this.d.dek, body);
    } catch {
      return; // not sealed with this account's key
    }
    if ('p' in m) {
      if (m.p > this.cursor) void this.sync();
      return;
    }
    if ('x' in m) {
      this.emit({ type: 'stop', tid: m.x });
      return;
    }
    const list = this.turns.get(m.c);
    const prev = list?.find((t) => t.turn_id === m.t) ?? this.live.get(m.t) ?? null;
    if (prev && TERMINAL.has(prev.status)) return;
    const text = prev?.assistant_message?.text ?? '';
    // Joined mid-reply, or a batch went missing: wait for the saved row.
    if ((!prev && m.o !== 0) || text.length !== m.o) return;
    if (!prev && m.u === undefined) return;
    const next: TurnRow = {
      ...(prev ?? {
        turn_id: m.t,
        conversation_id: m.c,
        seq: m.q ?? 0,
        retry_of: m.r ?? null,
        user_message: { text: m.u!, partial: false, blocks: [], created_at: this.now() },
        assistant_message: null,
        error: null,
      }),
      status: m.s,
      assistant_message: text + m.d ? { text: text + m.d, partial: true, blocks: [], created_at: this.now() } : null,
    };
    this.live.set(m.t, next);
    if (list) upsert(list, next);
    if (!this.conversations.has(m.c)) void this.sync(); // a chat started elsewhere: fetch its title
    this.emit({ type: 'turn', cid: m.c, prev, next });
  }

  // ── bookkeeping ────────────────────────────────────────────────────────

  private index(r: Row) {
    this.rows.set(r.id, r);
    if (r.kind === 'turn' && r.conversation_id) {
      let ids = this.turnIds.get(r.conversation_id);
      if (!ids) this.turnIds.set(r.conversation_id, (ids = new Set()));
      ids.add(r.id);
    }
  }

  private async applyMeta(r: Row) {
    try {
      this.stats.decrypted++;
      const body = await openRecord<unknown>(this.d.dek, r.kind, r.id, r.body!);
      if (r.kind === 'conv') this.setConversation(r, body as ConvBody);
      else this.applySet(r.id, body);
    } catch {
      /* skip what doesn't open */
    }
  }

  private applySet(id: string, body: unknown) {
    if (id === FILES_ID) this.files = ((body as { files?: FileMeta[] })?.files ?? []).filter((f) => f && typeof f.id === 'string');
    else if (id === SETTINGS_ID) this.settings = body as Record<string, unknown>;
    else if (isFolderRecord(id)) {
      const f = body as FolderRow;
      if (f && typeof f.id === 'string' && typeof f.name === 'string') this.folders.set(f.id, f);
    } else if (isMemoryRecord(id)) {
      const f = body as Fact;
      if (f && typeof f.id === 'string' && typeof f.text === 'string') this.memories.set(f.id, f);
    } else if (id === MARK_ID) this.memoryMark = { ...noMark(), ...(body as ReadMark) };
    else if (isArtifactRecord(id)) {
      const a = body as ArtifactRec;
      if (a && typeof a.id === 'string' && Array.isArray(a.versions) && a.versions.length) this.artifacts.set(a.id, a);
    }
  }

  private setConversation(r: Row, b: ConvBody) {
    const had = this.conversations.get(r.id);
    const row: ConversationRow = {
      id: r.id,
      title: b.title,
      created_at: b.created_at,
      updated_at: Math.max(had?.updated_at ?? 0, r.ts),
      pinned_at: b.pinned_at,
      archived_at: b.archived_at,
      folder_id: b.folder_id ?? null,
      incognito: false,
      memory_off: !!b.memory_off,
      turn_count: had?.turn_count ?? 0,
      // Put in also when it isn't said: whoever renamed it there knows nothing of this, and what was known here is over.
      named: b.named === 'words' || b.named === 'model' || b.named === 'person' ? b.named : undefined,
      looked_at: Number(b.looked_at) || 0,
    };
    // The interface may hold this object: update it in place.
    if (had) Object.assign(had, row);
    else this.conversations.set(r.id, row);
    this.refreshCounts(r.id);
  }

  /** Order and counts from row metadata: no decryption. */
  private refreshCounts(cid: string) {
    const c = this.conversations.get(cid);
    if (!c) return;
    const ids = this.turnIds.get(cid);
    c.turn_count = ids?.size ?? 0;
    let latest = this.rows.get(cid)?.ts ?? c.updated_at;
    for (const id of ids ?? []) latest = Math.max(latest, this.rows.get(id)?.ts ?? 0);
    c.updated_at = Math.max(c.updated_at, latest);
  }

  private dropConversation(cid: string) {
    this.conversations.delete(cid);
    this.turns.delete(cid);
    this.texts.delete(cid);
    for (const id of this.turnIds.get(cid) ?? []) {
      this.rows.delete(id);
      this.outbox.delete(id);
      this.live.delete(id);
      this.removed.add(id);
      this.dirty.delete(id);
    }
    this.turnIds.delete(cid);
  }

  private scheduleSave() {
    if (this.saveTimer) return;
    this.saveTimer = setTimeout(() => {
      this.saveTimer = null;
      void this.persist();
    }, 40);
  }

  /** Write what changed to this browser's cache. */
  async persist(): Promise<void> {
    const changed = [...this.dirty].map((id) => this.rows.get(id)).filter((r): r is Row => !!r);
    const removed = [...this.removed];
    this.dirty.clear();
    this.removed.clear();
    await this.d.cache.save(changed, removed, this.cursor, [...this.outbox.values()]).catch(() => {
      for (const r of changed) this.dirty.add(r.id);
      for (const id of removed) this.removed.add(id);
    });
  }

  /** For tests: let pending seals, sends and syncs finish. */
  async settle(): Promise<void> {
    for (let i = 0; i < 5; i++) {
      await this.sealing;
      if (this.flushTimer) {
        clearTimeout(this.flushTimer);
        this.flushTimer = null;
      }
      await this.flush();
      await this.syncing;
      await new Promise((r) => setTimeout(r, 0));
    }
    await this.persist();
  }
}

function byOrder(a: TurnRow, b: TurnRow) {
  return a.seq - b.seq || a.user_message.created_at - b.user_message.created_at;
}

function upsert(list: TurnRow[], t: TurnRow) {
  const i = list.findIndex((x) => x.turn_id === t.turn_id);
  if (i >= 0) list[i] = t;
  else {
    list.push(t);
    list.sort(byOrder);
  }
}
