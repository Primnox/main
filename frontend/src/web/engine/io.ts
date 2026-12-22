/* The engine's three outside connections, each with an in-memory twin for
 * tests and `npm run dev:web-mock`:
 *
 *   RecordsApi  Render's PUT /records and GET /sync (web/server/src/records.ts)
 *   Live        a sealed broadcast between one person's open tabs and devices
 *               (Supabase Realtime): streaming text and "something changed"
 *               pings. Nothing sent here is stored anywhere.
 *   Cache       this browser's copy of the sealed rows (IndexedDB), so the app
 *               opens from disk and asks the server only for what's new. */
import type { Kind } from './seal';

export type Row = {
  id: string;
  kind: Kind;
  conversation_id: string | null;
  /** the person's change counter when the server stored it; 0 until then */
  seq: number;
  ts: number;
  deleted: boolean;
  body: string | null;
  /** Kept in this browser only: a reply mid-stream, or a record the server won't take. */
  local?: boolean;
};

export type Page = { records: Row[]; head: number; more: boolean };

export interface RecordsApi {
  put(rows: Row[]): Promise<{ head: number }>;
  sync(after: number): Promise<Page>;
}

/** What the server answers when the account's storage is full (web/server/src/room.ts). */
export const ACCOUNT_FULL = 507;

/** The server answered, and said no. */
export class HttpFail extends Error {
  constructor(readonly status: number) {
    super(`HTTP ${status}`);
  }
}

export class HttpRecordsApi implements RecordsApi {
  constructor(
    private base: string,
    private token: () => Promise<string>,
  ) {}

  private async req<T>(path: string, init: RequestInit): Promise<T> {
    const res = await fetch(`${this.base}${path}`, {
      ...init,
      headers: { 'content-type': 'application/json', authorization: `Bearer ${await this.token()}` },
    });
    if (!res.ok) throw new HttpFail(res.status);
    return (await res.json()) as T;
  }

  put(rows: Row[]) {
    const records = rows.map(({ seq: _seq, local: _local, ...r }) => r);
    return this.req<{ head: number }>('/records', { method: 'PUT', body: JSON.stringify({ records }) });
  }

  sync(after: number) {
    return this.req<Page>(`/sync?after=${after}`, { method: 'GET' });
  }
}

/** Render and Postgres, in memory: one per account, shared by its "devices". */
export class MemoryRecordsApi implements RecordsApi {
  rows = new Map<string, Row>();
  head = 0;
  puts = 0;
  constructor(private page = 1000) {}

  async put(rows: Row[]) {
    this.puts++;
    for (const r of rows) {
      this.rows.set(r.id, { ...r, seq: ++this.head });
      if (r.kind === 'conv' && r.deleted)
        for (const [id, x] of this.rows) if (x.kind === 'turn' && x.conversation_id === r.id) this.rows.delete(id);
    }
    return { head: this.head };
  }

  async sync(after: number) {
    const all = [...this.rows.values()].filter((r) => r.seq > after).sort((a, b) => a.seq - b.seq);
    return { records: all.slice(0, this.page).map((r) => ({ ...r })), head: this.head, more: all.length > this.page };
  }
}

export interface Live {
  publish(body: string): void;
  subscribe(fn: (body: string) => void): () => void;
  close(): void;
}

/** One person's tabs and devices in memory: a message reaches every other one. */
export class MemoryLiveHub {
  private members = new Set<(body: string) => void>();
  channel(): Live {
    const own = new Set<(body: string) => void>();
    return {
      publish: (body) => {
        for (const m of this.members) if (!own.has(m)) queueMicrotask(() => m(body));
      },
      subscribe: (fn) => {
        own.add(fn);
        this.members.add(fn);
        return () => {
          own.delete(fn);
          this.members.delete(fn);
        };
      },
      close: () => {
        for (const m of own) this.members.delete(m);
        own.clear();
      },
    };
  }
}

/** Supabase Realtime broadcast: ephemeral, never written to the database.
    Bodies are sealed, so the channel carries nothing readable. */
export function supabaseLive(client: import('@supabase/supabase-js').SupabaseClient, userId: string): Live {
  const subs = new Set<(body: string) => void>();
  const channel = client.channel(`pnx-live-${userId}`, { config: { broadcast: { self: false, ack: false } } });
  channel.on('broadcast', { event: 'm' }, ({ payload }) => {
    const body = (payload as { b?: unknown })?.b;
    if (typeof body === 'string') for (const s of subs) s(body);
  });
  channel.subscribe();
  return {
    publish: (body) => void channel.send({ type: 'broadcast', event: 'm', payload: { b: body } }),
    subscribe: (fn) => {
      subs.add(fn);
      return () => subs.delete(fn);
    },
    close: () => {
      subs.clear();
      void client.removeChannel(channel);
    },
  };
}

export type CacheState = { rows: Row[]; cursor: number; outbox: Row[] };

export interface Cache {
  load(): Promise<CacheState>;
  /** Only what changed since the last save. */
  save(changed: Row[], removed: string[], cursor: number, outbox: Row[]): Promise<void>;
  /** Forget everything (signing out on this computer). */
  clear(): Promise<void>;
}

export function memoryCache(): Cache & { state: CacheState } {
  const rows = new Map<string, Row>();
  const c = {
    state: { rows: [] as Row[], cursor: 0, outbox: [] as Row[] },
    async load() {
      return { rows: [...rows.values()], cursor: c.state.cursor, outbox: [...c.state.outbox] };
    },
    async save(changed: Row[], removed: string[], cursor: number, outbox: Row[]) {
      for (const r of changed) rows.set(r.id, { ...r });
      for (const id of removed) rows.delete(id);
      c.state = { rows: [...rows.values()], cursor, outbox: [...outbox] };
    },
    async clear() {
      rows.clear();
      c.state = { rows: [], cursor: 0, outbox: [] };
    },
  };
  return c;
}

/** One database per account, so two people on one browser never share a cache. */
export function idbCache(userId: string): Cache {
  const name = `pnx-engine-${userId}`;
  let dbp: Promise<IDBDatabase> | null = null;
  const db = () =>
    (dbp ??= new Promise((resolve, reject) => {
      const req = indexedDB.open(name, 1);
      req.onupgradeneeded = () => {
        req.result.createObjectStore('rows', { keyPath: 'id' });
        req.result.createObjectStore('meta');
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    }));
  const done = (t: IDBTransaction) =>
    new Promise<void>((resolve, reject) => {
      t.oncomplete = () => resolve();
      t.onerror = () => reject(t.error);
      t.onabort = () => reject(t.error);
    });
  const get = <T>(r: IDBRequest<T>) =>
    new Promise<T>((resolve, reject) => {
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(r.error);
    });
  return {
    async load() {
      const t = (await db()).transaction(['rows', 'meta'], 'readonly');
      const [rows, cursor, outbox] = await Promise.all([
        get(t.objectStore('rows').getAll() as IDBRequest<Row[]>),
        get(t.objectStore('meta').get('cursor') as IDBRequest<number | undefined>),
        get(t.objectStore('meta').get('outbox') as IDBRequest<Row[] | undefined>),
      ]);
      return { rows, cursor: cursor ?? 0, outbox: outbox ?? [] };
    },
    async save(changed, removed, cursor, outbox) {
      const t = (await db()).transaction(['rows', 'meta'], 'readwrite');
      const rows = t.objectStore('rows');
      for (const r of changed) rows.put(r);
      for (const id of removed) rows.delete(id);
      t.objectStore('meta').put(cursor, 'cursor');
      t.objectStore('meta').put(outbox, 'outbox');
      await done(t);
    },
    async clear() {
      const t = (await db()).transaction(['rows', 'meta'], 'readwrite');
      t.objectStore('rows').clear();
      t.objectStore('meta').clear();
      await done(t);
    },
  };
}
