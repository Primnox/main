/* Primnox Web's attachments: the files a person adds to a chat.
 *
 * The bytes are sealed in the browser (AES-256-GCM under the vault's data
 * key, bound to the file's id) and only the ciphertext is uploaded, to a
 * private Supabase Storage bucket where each person can reach only their own
 * folder (web/supabase/migrations/0007_storage.sql). Primnox never holds a
 * readable copy. With VITE_FILES=r2 the same sealed bytes go to
 * Cloudflare R2 instead (r2Blobs; web/deploy/r2.md).
 *
 * What a file is called, its type and size live in a sealed list synced like
 * the chats (ChatStore.files). Incognito chats keep nothing, so they can't
 * attach (backend.ts refuses).
 *
 * The models read pictures, PDFs and plain text. Word, Excel and PowerPoint
 * files are opened in this page too (office/): the viewer draws them, and the
 * model gets the words, tables and numbers in them. */
import { randomBytes } from '../../../web/client/src/crypto';

/** 'other' is one a reply made that no model reads: a ZIP, say. Nobody can attach one. */
export type FileKind = 'image' | 'pdf' | 'text' | 'docx' | 'xlsx' | 'pptx' | 'other';

export type FileMeta = {
  id: string;
  name: string;
  mime: string;
  kind: FileKind;
  bytes: number;
  created_at: number;
  conversation_id: string | null;
  /** Sent with a message: then it stays with that chat (deleting it from the Library is refused). */
  sent: boolean;
  /** A reply made it (python/index.ts). */
  made?: boolean;
  /** Where the bytes are, once it has been changed by hand: each version is sealed on its own. */
  blob?: string;
  /** The versions before this one, oldest first. */
  past?: { blob: string; version: number; bytes: number; at: number; summary: string }[];
  summary?: string;
  changed_at?: number;
};

/** Older versions than this are let go. */
export const KEEP_VERSIONS = 20;

/** Where the sealed bytes go. */
export interface FileBlobs {
  put(id: string, sealed: Uint8Array): Promise<void>;
  get(id: string): Promise<Uint8Array>;
  del(id: string): Promise<void>;
  /** Every file of this account's, listed or not: the account is being deleted. Throws when one is left. */
  empty(): Promise<void>;
}

/** 20 MB: a phone photo, a long PDF. Larger files are the desktop app's job. */
export const MAX_FILE_BYTES = 20 * 1024 * 1024;

const IMAGE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp', 'image/gif']);
const TEXT_EXT =
  /\.(txt|md|markdown|csv|tsv|json|jsonl|xml|yaml|yml|toml|ini|log|html?|css|js|jsx|ts|tsx|mjs|cjs|py|rb|go|rs|java|kt|c|h|cc|cpp|hpp|cs|php|swift|sh|ps1|bat|sql|r|lua|dart|scala|vue|svelte)$/i;

export const isOffice = (k: FileKind): k is 'docx' | 'xlsx' | 'pptx' => k === 'docx' || k === 'xlsx' || k === 'pptx';
/** Templates and files with macros are the same inside; the macros are never run. */
const OFFICE: [RegExp, 'docx' | 'xlsx' | 'pptx', string][] = [
  [/\.(docx|docm|dotx)$/i, 'docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'],
  [/\.(xlsx|xlsm|xltx)$/i, 'xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'],
  [/\.(pptx|pptm|potx|ppsx)$/i, 'pptx', 'application/vnd.openxmlformats-officedocument.presentationml.presentation'],
];

/** What a file is to a model, or null when Primnox Web can't read it. */
export function kindOf(name: string, mime: string): { kind: FileKind; mime: string } | null {
  const m = (mime || '').toLowerCase();
  const office = OFFICE.find(([ext, , type]) => ext.test(name) || m === type);
  if (office) return { kind: office[1], mime: office[2] };
  if (IMAGE_TYPES.has(m)) return { kind: 'image', mime: m };
  if (m === 'application/pdf' || /\.pdf$/i.test(name)) return { kind: 'pdf', mime: 'application/pdf' };
  if (m.startsWith('text/') || m === 'application/json' || m === 'application/xml' || TEXT_EXT.test(name))
    return { kind: 'text', mime: m.startsWith('text/') ? m : 'text/plain' };
  return null;
}

/** What a file a script made is (python/index.ts), by its name: there is nothing else to go by. */
export function madeKind(name: string): { kind: FileKind; mime: string } {
  const image = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif', webp: 'image/webp' }[name.split('.').pop()!.toLowerCase()];
  return kindOf(name, image ?? '') ?? { kind: 'other', mime: /\.zip$/i.test(name) ? 'application/zip' : 'application/octet-stream' };
}

const fileAad = (id: string) => new TextEncoder().encode(`pnx/file/v1|${id}`);
const view = (b: Uint8Array) => b as unknown as BufferSource;

/** iv (12 bytes) || ciphertext with its tag. */
export async function sealFile(dek: CryptoKey, id: string, plain: Uint8Array): Promise<Uint8Array> {
  const iv = randomBytes(12);
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: view(iv), additionalData: view(fileAad(id)) }, dek, view(plain)));
  const out = new Uint8Array(12 + ct.length);
  out.set(iv, 0);
  out.set(ct, 12);
  return out;
}

export async function openFile(dek: CryptoKey, id: string, sealed: Uint8Array): Promise<Uint8Array> {
  if (sealed.length < 28) throw new Error('not a sealed file');
  const iv = sealed.subarray(0, 12);
  const ct = sealed.subarray(12);
  return new Uint8Array(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: view(iv), additionalData: view(fileAad(id)) }, dek, view(ct)));
}

/** Tests and the local mock. */
export function memoryBlobs(): FileBlobs & { size(): number } {
  const m = new Map<string, Uint8Array>();
  return {
    async put(id, b) {
      m.set(id, b.slice());
    },
    async get(id) {
      const b = m.get(id);
      if (!b) throw new FileMissing();
      return b.slice();
    },
    async del(id) {
      m.delete(id);
    },
    async empty() {
      m.clear();
    },
    size: () => m.size,
  };
}

export class FileMissing extends Error {
  constructor() {
    super('That file is no longer stored.');
  }
}

/** The account keeps as many files as it may (web/server/src/r2.ts, migration 0013). */
export class FilesFull extends Error {
  constructor() {
    super('Your file storage is full. Delete files you don\u2019t need in the Library to make room.');
  }
}

/** Supabase Storage's REST API, as the signed-in person (their own folder only). */
export function supabaseBlobs(opts: {
  url: string;
  anonKey: string;
  bucket?: string;
  userId: () => string | null;
  accessToken: () => Promise<string>;
  fetchImpl?: typeof fetch;
}): FileBlobs & { empty(): Promise<void> } {
  const bucket = opts.bucket ?? 'attachments';
  const f = opts.fetchImpl ?? ((...a: Parameters<typeof fetch>) => fetch(...a));
  const path = (id: string) => {
    const uid = opts.userId();
    if (!uid) throw new Error('Sign in to keep files.');
    return `${encodeURIComponent(uid)}/${encodeURIComponent(id)}`;
  };
  const headers = async (extra: Record<string, string> = {}) => ({
    authorization: `Bearer ${await opts.accessToken()}`,
    apikey: opts.anonKey,
    ...extra,
  });
  const base = opts.url.replace(/\/+$/, '');
  return {
    async put(id, sealed) {
      const res = await f(`${base}/storage/v1/object/${bucket}/${path(id)}`, {
        method: 'POST',
        headers: await headers({ 'content-type': 'application/octet-stream', 'x-upsert': 'true' }),
        body: sealed as unknown as BodyInit,
      });
      // It is always this person's own folder, so the only rule that can refuse it is the one about room.
      if (!res.ok && /row-level security/i.test(await res.text().catch(() => ''))) throw new FilesFull();
      if (!res.ok) throw new Error(`storage put ${res.status}`);
    },
    async get(id) {
      const res = await f(`${base}/storage/v1/object/authenticated/${bucket}/${path(id)}`, { headers: await headers() });
      if (res.status === 400 || res.status === 404) throw new FileMissing();
      if (!res.ok) throw new Error(`storage get ${res.status}`);
      return new Uint8Array(await res.arrayBuffer());
    },
    async del(id) {
      const res = await f(`${base}/storage/v1/object/${bucket}/${path(id)}`, { method: 'DELETE', headers: await headers() });
      if (!res.ok && res.status !== 404 && res.status !== 400) throw new Error(`storage delete ${res.status}`);
    },
    /** Everything in this person's folder, for "start over" and for a deleted account. The server empties only R2: these it can't reach.
     *  Asked of the folder itself: a file whose upload was cut off is in no list of ours. */
    async empty() {
      const uid = opts.userId();
      if (!uid) throw new Error('Sign in to delete files.');
      const ask = async (what: string, method: string, at: string, body: unknown) => {
        const res = await f(`${base}/storage/v1/object/${at}`, { method, headers: await headers({ 'content-type': 'application/json' }), body: JSON.stringify(body) });
        if (!res.ok) throw new Error(`storage ${what} ${res.status}`);
        return (await res.json()) as { name: string }[];
      };
      // A folder holds 5,000 files at most (0013_room_for_direct_writes.sql) and a list a thousand. The rest is for one that grows meanwhile.
      for (let i = 0; i < 12; i++) {
        const some = await ask('list', 'POST', `list/${bucket}`, { prefix: uid, limit: 1000, offset: 0 });
        if (!some.length) return;
        // A file it may not delete is left out of the answer, not refused.
        if (!(await ask('delete', 'DELETE', bucket, { prefixes: some.map((o) => `${uid}/${o.name}`) })).length) throw new Error('storage kept files');
      }
      throw new Error('storage delete left some');
    },
  };
}

/** Cloudflare R2, through links the Render service signs for this person's own folder (web/server/src/r2.ts).
 *
 * `old` is where files were kept before. One that isn't in R2 is looked for there, so nothing has to be moved for
 * the switch, and deleting a file deletes it in both. */
export function r2Blobs(opts: { api: string; accessToken: () => Promise<string>; old?: FileBlobs; fetchImpl?: typeof fetch }): FileBlobs {
  const f = opts.fetchImpl ?? ((...a: Parameters<typeof fetch>) => fetch(...a));
  const base = opts.api.replace(/\/+$/, '');
  const link = async (id: string, action: 'put' | 'get' | 'delete', size?: number): Promise<string> => {
    const res = await f(`${base}/files/${encodeURIComponent(id)}/link`, {
      method: 'POST',
      headers: { authorization: `Bearer ${await opts.accessToken()}`, 'content-type': 'application/json' },
      body: JSON.stringify({ action, size }),
    });
    if (res.status === 507) throw new FilesFull();
    if (!res.ok) throw new Error(`storage link ${res.status}`);
    return ((await res.json()) as { url: string }).url;
  };
  return {
    async put(id, sealed) {
      // No sign-in header on the way to R2: the link is the permission, and the token is nobody else's business.
      const res = await f(await link(id, 'put', sealed.length), { method: 'PUT', body: sealed as unknown as BodyInit });
      if (!res.ok) throw new Error(`storage put ${res.status}`);
    },
    async get(id) {
      const url = await link(id, 'get');
      let res: Response;
      try {
        res = await f(url);
      } catch (e) {
        /* R2 leaves out the header that lets a page read its answer on some refusals (an expired link, by its
           own docs), and then a missing file looks like no connection. So the old place is asked too, and if
           it has nothing either, what went wrong here is what is said. */
        const kept = await opts.old?.get(id).catch(() => null);
        if (kept) return kept;
        throw e;
      }
      if (res.status === 404) {
        if (opts.old) return opts.old.get(id);
        throw new FileMissing();
      }
      if (!res.ok) throw new Error(`storage get ${res.status}`);
      return new Uint8Array(await res.arrayBuffer());
    },
    async del(id) {
      const res = await f(await link(id, 'delete'), { method: 'DELETE' });
      if (!res.ok && res.status !== 404) throw new Error(`storage delete ${res.status}`);
      await opts.old?.del(id);
    },
    // The server empties the folder in R2 itself, with the rest (web/server/src/erase.ts).
    async empty() {
      await opts.old?.empty();
    },
  };
}

/** Seals, stores and opens files; keeps a few recent ones open in memory. */
export class Files {
  private open = new Map<string, Uint8Array>();
  private static KEEP = 24;

  constructor(
    private blobs: FileBlobs,
    private dek: () => CryptoKey | null,
  ) {}

  async put(id: string, plain: Uint8Array): Promise<void> {
    const dek = this.dek();
    if (!dek) throw new Error('Sign in to keep files.');
    await this.blobs.put(id, await sealFile(dek, id, plain));
    this.remember(id, plain);
  }

  async get(id: string): Promise<Uint8Array> {
    const have = this.open.get(id);
    if (have) return have;
    const dek = this.dek();
    if (!dek) throw new Error('Sign in to open files.');
    const plain = await openFile(dek, id, await this.blobs.get(id));
    this.remember(id, plain);
    return plain;
  }

  async del(id: string): Promise<void> {
    this.open.delete(id);
    await this.blobs.del(id);
  }

  private remember(id: string, plain: Uint8Array) {
    this.open.delete(id);
    this.open.set(id, plain);
    while (this.open.size > Files.KEEP) this.open.delete(this.open.keys().next().value!);
  }
}

/** A chosen file's bytes. FileReader where Blob.arrayBuffer is missing (jsdom, very old browsers). */
export function readBytes(b: Blob): Promise<Uint8Array> {
  if (typeof b.arrayBuffer === 'function') return b.arrayBuffer().then((a) => new Uint8Array(a));
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(new Uint8Array(r.result as ArrayBuffer));
    r.onerror = () => reject(r.error);
    r.readAsArrayBuffer(b);
  });
}

/** Base64 without blowing the stack on a 20 MB file. */
export function toBase64(b: Uint8Array): string {
  let s = '';
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000));
  return btoa(s);
}
