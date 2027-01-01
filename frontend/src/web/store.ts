/* The browser backend's storage: one IndexedDB database, one key-value store.

   Phase 1 of running the desktop interface as Primnox Web (docs/WEB_CHAT_ARCHITECTURE.md):
   everything lives on this device. Phase 2 seals these rows with the vault key
   and syncs them through Render and Supabase, as web/client already does. The
   shapes here are the desktop backend's (chat/turns.py), so that step changes
   where rows are kept, not what the interface reads. */

import type { FileMeta } from './files';
import type { ArtifactRec } from './artifacts';
import { noMark, type Fact, type ReadMark } from './memory/store';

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
  /** Who gave the name (naming.ts), and how many replies there were when the model last looked at it. Neither: from before, or not said. */
  named?: 'words' | 'model' | 'person';
  looked_at?: number;
};

/** A project: a name, and what its chats should follow. A chat says which one it is in. */
/** `memory_off`: switched off for the whole project on the person's PC (desktop: chat/turns.py), which this holds to. */
export type FolderRow = { id: string; name: string; created_at: number; instructions: string; memory_off?: boolean };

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
  /** Files sent with the question (files.ts): what the desktop's history calls `assets`. */
  /** `sent: false` is one a reply on the person's PC made. */
  assets?: { id: string; name: string; kind: string; sent?: boolean }[];
  /** The scripts that made this reply's files (python/script.ts), so that "make it blue" has something to change. */
  scripts?: string[];
  /** Artifacts this reply made or changed (artifacts.ts), at the version it left. */
  artifacts?: { id: string; title: string; kind: string; language: string | null; version: number }[];
  /** The browser running it (backend.ts DEVICE), so a reply left behind by a closed page is recognised. 'pc': from the
      desktop app, whose own memory reads it (backend sync/shape.py). */
  origin?: string;
  feedback?: { rating: 1 | -1; reason: string | null } | null;
  /** What they said while the reply was being made, on their PC: answers on question cards, and notes (desktop: chat/told.py). */
  said?: { question: string | null; text: string; created_at: number }[];
  /** What the person wrote beside this reply (desktop: chat/margin.py). Sealed with the rest of the turn. */
  margin?: { id: string; at: number; size: number; of: number; text: string; created_at: number; updated_at: number }[];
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

/** A change that came from another tab or device, for the open interface. */
export type RemoteChange =
  | { type: 'list' }
  | { type: 'turn'; cid: string; prev: TurnRow | null; next: TurnRow }
  /** The open chat was deleted somewhere else. */
  | { type: 'gone'; cid: string }
  /** Stop was pressed on another tab or device. */
  | { type: 'stop'; tid: string };

/**
 * Where WebBackend keeps chats. WebStore: one browser, no account (phase 1).
 * Engine (engine/engine.ts): the encrypted account, synced. The routes are the
 * same either way; only these calls differ.
 */
export interface ChatStore {
  conversations: Map<string, ConversationRow>;
  profiles: ProfileRow[];
  activeProfile: string | null;
  settings: Record<string, unknown>;
  drafts: Record<string, string>;
  /** The person's attachments: names and types, never the bytes (files.ts). */
  files: FileMeta[];
  /** Pages, documents and diagrams the model made (artifacts.ts), by id. */
  artifacts: Map<string, ArtifactRec>;
  /** Projects, by id. Each is a record of its own, so two devices changing different ones keep both. */
  folders: Map<string, FolderRow>;
  /** What is remembered of the person (memory/), by id: forgotten and replaced ones too, until they are erased. */
  memories: Map<string, Fact>;
  memoryMark: ReadMark;
  load(): Promise<void>;
  turnsOf(cid: string): Promise<TurnRow[]>;
  peekTurns(cid: string): TurnRow[];
  /** One chat's own fields changed (or it's new). */
  saveConversation(c: ConversationRow): Promise<void>;
  /** One turn changed: started, finished, failed or stopped. */
  saveTurn(t: TurnRow): Promise<void>;
  deleteConversation(cid: string): Promise<void>;
  saveProfiles(): Promise<void>;
  saveSettings(): Promise<void>;
  saveDrafts(): Promise<void>;
  saveFiles(): Promise<void>;
  /** One artifact changed (or is new); null content deletes it. */
  saveArtifact(a: ArtifactRec): Promise<void>;
  deleteArtifact(id: string): Promise<void>;
  saveFolder(f: FolderRow): Promise<void>;
  deleteFolder(id: string): Promise<void>;
  saveMemory(f: Fact): Promise<void>;
  /** Erased: no word of it is left. */
  dropMemory(id: string): Promise<void>;
  saveMemoryMark(): Promise<void>;
  /** Streaming text to the person's other open tabs and devices. */
  liveTurn?(t: TurnRow, offset: number, delta: string): void;
  /** Ask whichever tab or device is running this reply to stop it. */
  stopTurn?(tid: string): void;
  /** Keep a reply's words so far in this browser while it streams: no request, only so a closed page loses little. */
  checkpointTurn?(t: TurnRow): Promise<void>;
  /** One chat's words, for search, without keeping the chat open in memory. */
  textOf?(cid: string): Promise<string>;
  onRemote?(fn: (e: RemoteChange) => void): () => void;
}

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
export class WebStore implements ChatStore {
  conversations = new Map<string, ConversationRow>();
  private turns = new Map<string, TurnRow[]>();
  profiles: ProfileRow[] = [];
  activeProfile: string | null = null;
  settings: Record<string, unknown> = {};
  drafts: Record<string, string> = {};
  files: FileMeta[] = [];
  artifacts = new Map<string, ArtifactRec>();
  folders = new Map<string, FolderRow>();
  memories = new Map<string, Fact>();
  memoryMark = noMark();

  constructor(private kv: KV) {}

  async load(): Promise<void> {
    const rows = (await this.kv.get<ConversationRow[]>('conversations')) ?? [];
    for (const r of rows) this.conversations.set(r.id, r);
    this.profiles = (await this.kv.get<ProfileRow[]>('profiles')) ?? [];
    this.activeProfile = (await this.kv.get<string | null>('active_profile')) ?? null;
    this.settings = (await this.kv.get<Record<string, unknown>>('settings')) ?? {};
    this.drafts = (await this.kv.get<Record<string, string>>('drafts')) ?? {};
    this.files = (await this.kv.get<FileMeta[]>('files')) ?? [];
    for (const a of (await this.kv.get<ArtifactRec[]>('artifacts')) ?? []) this.artifacts.set(a.id, a);
    for (const f of (await this.kv.get<FolderRow[]>('folders')) ?? []) this.folders.set(f.id, f);
    for (const f of (await this.kv.get<Fact[]>('memories')) ?? []) this.memories.set(f.id, f);
    this.memoryMark = { ...noMark(), ...(await this.kv.get<ReadMark>('memory_mark')) };
  }

  async turnsOf(cid: string): Promise<TurnRow[]> {
    let t = this.turns.get(cid);
    if (!t) {
      t = (await this.kv.get<TurnRow[]>(`turns:${cid}`)) ?? [];
      this.turns.set(cid, t);
    }
    return t;
  }

  /** Whatever is in memory for a chat, without reading storage. */
  peekTurns(cid: string): TurnRow[] {
    return this.turns.get(cid) ?? [];
  }

  saveConversation(): Promise<void> {
    return this.saveConversations();
  }

  saveTurn(t: TurnRow): Promise<void> {
    return this.saveTurns(t.conversation_id);
  }

  async saveConversations(): Promise<void> {
    await this.kv.set('conversations', [...this.conversations.values()].filter((c) => !c.incognito));
  }

  async saveTurns(cid: string): Promise<void> {
    if (this.conversations.get(cid)?.incognito) return;
    await this.kv.set(`turns:${cid}`, this.turns.get(cid) ?? []);
  }

  async deleteConversation(cid: string): Promise<void> {
    this.conversations.delete(cid);
    this.turns.delete(cid);
    await this.kv.del(`turns:${cid}`);
    await this.saveConversations();
  }

  async saveProfiles(): Promise<void> {
    await this.kv.set('profiles', this.profiles);
    await this.kv.set('active_profile', this.activeProfile);
  }

  async saveSettings(): Promise<void> {
    await this.kv.set('settings', this.settings);
  }

  async saveDrafts(): Promise<void> {
    await this.kv.set('drafts', this.drafts);
  }

  async saveFiles(): Promise<void> {
    await this.kv.set('files', this.files);
  }

  async saveArtifact(a: ArtifactRec): Promise<void> {
    this.artifacts.set(a.id, a);
    if (this.conversations.get(a.conversation_id)?.incognito) return;
    await this.kv.set('artifacts', [...this.artifacts.values()].filter((x) => !this.conversations.get(x.conversation_id)?.incognito));
  }

  async deleteArtifact(id: string): Promise<void> {
    this.artifacts.delete(id);
    await this.kv.set('artifacts', [...this.artifacts.values()].filter((x) => !this.conversations.get(x.conversation_id)?.incognito));
  }

  async saveFolder(f: FolderRow): Promise<void> {
    await this.kv.set('folders', [...this.folders.values()].filter((x) => x.id !== f.id).concat(f));
    this.folders.set(f.id, f);
  }

  async deleteFolder(id: string): Promise<void> {
    await this.kv.set('folders', [...this.folders.values()].filter((x) => x.id !== id));
    this.folders.delete(id);
  }

  async saveMemory(f: Fact): Promise<void> {
    this.memories.set(f.id, f);
    await this.kv.set('memories', [...this.memories.values()]);
  }

  async dropMemory(id: string): Promise<void> {
    this.memories.delete(id);
    await this.kv.set('memories', [...this.memories.values()]);
  }

  async saveMemoryMark(): Promise<void> {
    await this.kv.set('memory_mark', this.memoryMark);
  }
}
