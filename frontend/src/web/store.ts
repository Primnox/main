/* The browser backend's storage: one IndexedDB database, one key-value store.

   Phase 1 of running the desktop interface as Primnox Web (docs/WEB_CHAT_ARCHITECTURE.md):
   everything lives on this device. Phase 2 seals these rows with the vault key
   and syncs them through Render and Supabase, as web/client already does. The
   shapes here are the desktop backend's (chat/turns.py), so that step changes
   where rows are kept, not what the interface reads. */

const DB_NAME = 'primnox-web';
const STORE = 'kv';

export type ConversationRow = {
  id: string;
  title: string;
  created_at: number;
  updated_at: number;
  pinned_at: number | null;
  archived_at: number | null;
  folder_id: string | null;
  incognito: boolean;
  memory_off: boolean;
  turn_count: number;
};

export type MessageRow = { text: string; partial: boolean; blocks: unknown[]; created_at: number };

export type TurnRow = {
  turn_id: string;
  conversation_id: string;
  seq: number;
  status: string;
  retry_of: string | null;
  user_message: MessageRow;
  assistant_message: MessageRow | null;
  error: { code: string; message: string; retryable: boolean } | null;
  model?: string | null;
};

export type ProfileRow = {
  name: string;
  base_url: string;
  api_type: 'anthropic' | 'openai';
  model: string;
  kind: string;
  api_key: string;
  /** What the provider listed last time it was asked (Find models). */
  models?: string[];
};

export interface KV {
  get<T>(key: string): Promise<T | undefined>;
  set(key: string, value: unknown): Promise<void>;
  del(key: string): Promise<void>;
}

/** Tests and browsers without IndexedDB (private windows in some browsers). */
export function memoryKV(): KV {
  const m = new Map<string, unknown>();
  return {
    async get<T>(k: string) {
      return structuredClone(m.get(k)) as T | undefined;
    },
    async set(k, v) {
      m.set(k, structuredClone(v));
    },
    async del(k) {
      m.delete(k);
    },
  };
}

export function indexedDbKV(): KV {
  let opened: Promise<IDBDatabase> | null = null;
  const db = () =>
    (opened ??= new Promise<IDBDatabase>((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = () => req.result.createObjectStore(STORE);
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    }));
  const run = <T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest): Promise<T> =>
    db().then(
      (d) =>
        new Promise<T>((resolve, reject) => {
          const req = fn(d.transaction(STORE, mode).objectStore(STORE));
          req.onsuccess = () => resolve(req.result as T);
          req.onerror = () => reject(req.error);
        }),
    );
  return {
    get: <T>(k: string) => run<T | undefined>('readonly', (s) => s.get(k)),
    set: (k, v) => run<void>('readwrite', (s) => s.put(v, k)).then(() => undefined),
    del: (k) => run<void>('readwrite', (s) => s.delete(k)).then(() => undefined),
  };
}

/** The in-memory view, written through to the KV. Conversations and profiles
 *  are small and kept whole; each chat's turns are their own key, so opening
 *  one chat never reads every other. Incognito chats are never written. */
export class WebStore {
  conversations = new Map<string, ConversationRow>();
  private turns = new Map<string, TurnRow[]>();
  profiles: ProfileRow[] = [];
  activeProfile: string | null = null;
  settings: Record<string, unknown> = {};
  drafts: Record<string, string> = {};

  /**
   * `synced`: chats and provider keys live in the encrypted account (sync.ts),
   * so this browser keeps only its settings and drafts. Nothing readable about
   * a signed-in person's chats or keys is written here.
   */
  constructor(
    private kv: KV,
    private synced = false,
  ) {}

  async load(): Promise<void> {
    if (!this.synced) {
      const rows = (await this.kv.get<ConversationRow[]>('conversations')) ?? [];
      for (const r of rows) this.conversations.set(r.id, r);
      this.profiles = (await this.kv.get<ProfileRow[]>('profiles')) ?? [];
      this.activeProfile = (await this.kv.get<string | null>('active_profile')) ?? null;
    }
    this.settings = (await this.kv.get<Record<string, unknown>>('settings')) ?? {};
    this.drafts = (await this.kv.get<Record<string, string>>('drafts')) ?? {};
  }

  async turnsOf(cid: string): Promise<TurnRow[]> {
    let t = this.turns.get(cid);
    if (!t) {
      t = (this.synced ? undefined : await this.kv.get<TurnRow[]>(`turns:${cid}`)) ?? [];
      this.turns.set(cid, t);
    }
    return t;
  }

  /** Whatever is in memory for a chat, without reading storage. */
  peekTurns(cid: string): TurnRow[] {
    return this.turns.get(cid) ?? [];
  }

  /** The synced projection replaces a chat's turns wholesale. */
  setTurns(cid: string, list: TurnRow[]): void {
    this.turns.set(cid, list);
  }

  async saveConversations(): Promise<void> {
    if (this.synced) return;
    await this.kv.set('conversations', [...this.conversations.values()].filter((c) => !c.incognito));
  }

  async saveTurns(cid: string): Promise<void> {
    if (this.synced || this.conversations.get(cid)?.incognito) return;
    await this.kv.set(`turns:${cid}`, this.turns.get(cid) ?? []);
  }

  async deleteConversation(cid: string): Promise<void> {
    this.conversations.delete(cid);
    this.turns.delete(cid);
    if (this.synced) return;
    await this.kv.del(`turns:${cid}`);
    await this.saveConversations();
  }

  async saveProfiles(): Promise<void> {
    if (this.synced) return;
    await this.kv.set('profiles', this.profiles);
    await this.kv.set('active_profile', this.activeProfile);
  }

  async saveSettings(): Promise<void> {
    await this.kv.set('settings', this.settings);
  }

  async saveDrafts(): Promise<void> {
    await this.kv.set('drafts', this.drafts);
  }
}
