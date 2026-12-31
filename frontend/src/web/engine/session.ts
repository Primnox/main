/* Your own passphrase is optional. By default ("standard") the vault is
 * created and opened with a built-in passphrase, so signing in is all it
 * takes: chats are still sealed in the browser and stored as ciphertext, but
 * Primnox could open them, as with most chat apps. Turning on your own
 * passphrase (Settings, Privacy & Security) rewraps the same key under it and
 * adds 24 recovery words; from then on Primnox can't open new or old chats
 * unless it kept the old key (it doesn't, but it could have, so say so).
 *
 * The signed-in person, before and after the vault opens: Supabase sign-in,
 * the passphrase-wrapped data key, provider keys (sealed in the vault row),
 * and the beta's capped OpenRouter key. Gate.tsx drives it; once it's
 * unlocked, start.ts builds the Engine from its data key.
 *
 * The crypto is web/client's (Argon2id → KEK wraps a random AES-256 DEK; 24
 * BIP-39 words wrap it too), and so is the vault row's wire format. */
import type { SessionStore } from '../../../../web/client/src/auth/session';
import {
  addRecovery,
  changePassphrase,
  createVault,
  fromUtf8,
  open,
  seal,
  unlockVault,
  unlockWithMnemonic,
  utf8,
  type Sealed,
  type VaultBlob,
} from '../../../../web/client/src/crypto';
import { aadFor } from '../../../../web/client/src/crypto/aad';
import { claimTesterKey, DEFAULT_MODEL, EARLIER_MODELS, fetchTesterStatus, testerKeyError, TESTER_PROFILE_NAME } from '../../../../web/client/src/model/testerCredit';
import { deleteVault, fetchVault, putVault } from '../../../../web/client/src/vault/remote';
import { LocalStore } from '../../../../web/client/src/storage/idb';
import type { ProfileRow } from '../store';
import { rowFromProfile } from '../profiles';

export type VaultState = 'no-vault' | 'locked' | 'unlocked';
export type SessionSnapshot = { vault: VaultState; pendingRecovery: boolean };
/** standard: Primnox's built-in passphrase; passphrase: the person's own. */
export type EncryptionMode = 'standard' | 'passphrase';

/** The built-in passphrase. The same one the beta suggested, so a tester who
    kept it opens straight in. Not a secret: it only stands in for "no passphrase". */
export const STANDARD_PASSPHRASE = 'primnox-beta-vault';
/** Its key derivation can be cheap: the passphrase is public, and Argon2id at
    full cost is a second of CPU on a weak laptop at every sign-in. */
const STANDARD_COST = { alg: 'argon2id', m: 1024, t: 1, p: 1 } as const;

/** The opened key, kept in this browser for standard accounts only, so a
    reload needs no key derivation at all. Never for a personal passphrase. */
const keyCache = {
  db: null as Promise<IDBDatabase> | null,
  open() {
    if (typeof indexedDB === 'undefined') return null;
    return (this.db ??= new Promise((resolve, reject) => {
      const r = indexedDB.open('pnx-keys', 1);
      r.onupgradeneeded = () => r.result.createObjectStore('k');
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(r.error);
    }));
  },
  async get(uid: string): Promise<CryptoKey | null> {
    const db = await this.open()?.catch(() => null);
    if (!db) return null;
    return new Promise((resolve) => {
      const r = db.transaction('k').objectStore('k').get(uid);
      r.onsuccess = () => resolve((r.result as CryptoKey | undefined) ?? null);
      r.onerror = () => resolve(null);
    });
  },
  async set(uid: string, key: CryptoKey | null) {
    const db = await this.open()?.catch(() => null);
    if (!db) return;
    const t = db.transaction('k', 'readwrite');
    if (key) t.objectStore('k').put(key, uid);
    else t.objectStore('k').delete(uid);
    // Done means written: signing out reloads the page right after.
    await new Promise<void>((resolve) => {
      t.oncomplete = () => resolve();
      t.onabort = t.onerror = () => resolve();
    });
  },
};

export interface VaultApi {
  get(): Promise<{ blob: VaultBlob | null; keysCt: Sealed | null }>;
  /** This browser's last copy, without the network. */
  peek(): Promise<{ blob: VaultBlob | null; keysCt: Sealed | null }>;
  /** `create`: the account's first, refused when it has one. */
  put(blob: VaultBlob, keysCt: Sealed | null, create?: boolean): Promise<void>;
  /** Drop this browser's copy (signing out). */
  forget(): Promise<void>;
  /** Everything of this person's on the server, the vault last. */
  deleteAll(): Promise<void>;
}

/** Render's /vault, with web/client's offline copy kept per account. */
export function httpVaultApi(base: string, auth: SessionStore): VaultApi {
  const local = new LocalStore();
  const uid = () => auth.getSnapshot().session?.userId ?? 'anon';
  const store = {
    get: <T,>(k: string) => local.get<T>(`${uid()}:${k}`),
    set: (k: string, v: unknown) => local.set(`${uid()}:${k}`, v),
    del: (k: string) => local.del(`${uid()}:${k}`),
  } as unknown as LocalStore;
  const deps = { base, accessToken: auth.accessToken, store };
  return {
    get: () => fetchVault(deps),
    // web/client/src/vault/remote.ts keeps these two after every fetch and save.
    peek: async () => ({
      blob: (await store.get<VaultBlob>('vaultBlob')) ?? null,
      keysCt: (await store.get<Sealed>('keysBlob')) ?? null,
    }),
    put: (blob, keysCt, create) => putVault(deps, blob, keysCt, create),
    forget: async () => {
      await store.del('vaultBlob');
      await store.del('keysBlob');
    },
    deleteAll: () => deleteVault(deps),
  };
}

export function memoryVaultApi(): VaultApi {
  let blob: VaultBlob | null = null;
  let keysCt: Sealed | null = null;
  return {
    get: async () => ({ blob, keysCt }),
    peek: async () => ({ blob, keysCt }),
    put: async (b, k, create) => {
      if (create && blob) throw new Error('This account is set up already. Reload the page to open it.');
      blob = b;
      keysCt = k;
    },
    forget: async () => undefined,
    deleteAll: async () => {
      blob = null;
      keysCt = null;
    },
  };
}

type KeysV3 = { v: 3; profiles: ProfileRow[]; active: string | null };

export class Session {
  private dek: CryptoKey | null = null;
  private blob: VaultBlob | null = null;
  private keysCt: Sealed | null = null;
  private keys: KeysV3 = { v: 3, profiles: [], active: null };
  private snap: SessionSnapshot = { vault: 'no-vault', pendingRecovery: false };
  private modeNow: EncryptionMode = 'standard';
  private subs = new Set<() => void>();

  constructor(
    readonly auth: SessionStore,
    private vault: VaultApi,
    private opts: {
      renderApiBase: string;
      betaEscrow: boolean;
      /** Starting over: the files that the server can't reach, and what this browser keeps of the account. */
      emptyFiles?: () => Promise<void>;
      forgetHere?: (uid: string) => Promise<void>;
    },
  ) {}

  get mode(): EncryptionMode {
    return this.modeNow;
  }
  get betaEscrow() {
    return this.opts.betaEscrow;
  }
  get key(): CryptoKey {
    if (!this.dek) throw new Error('vault is locked');
    return this.dek;
  }
  get userId(): string | null {
    return this.auth.getSnapshot().session?.userId ?? null;
  }

  subscribe = (fn: () => void) => {
    this.subs.add(fn);
    return () => this.subs.delete(fn);
  };
  getSnapshot = () => this.snap;
  private set(patch: Partial<SessionSnapshot>) {
    this.snap = { ...this.snap, ...patch };
    for (const s of this.subs) s();
  }

  async init(): Promise<void> {
    await this.auth.init();
  }

  async refreshVault(): Promise<void> {
    const { blob, keysCt } = await this.vault.get();
    this.blob = blob;
    this.keysCt = keysCt;
    if (!this.dek) this.set({ vault: blob ? 'locked' : 'no-vault' });
  }

  /** First run, no passphrase: the account opens straight away. */
  async createStandard(): Promise<void> {
    const created = await createVault(STANDARD_PASSPHRASE, STANDARD_COST);
    const keys: KeysV3 = { v: 3, profiles: [], active: null };
    const keysCt = await sealKeys(created.dek, keys);
    await this.vault.put(created.blob, keysCt, true);
    this.blob = created.blob;
    this.keysCt = keysCt;
    this.keys = keys;
    this.modeNow = 'standard';
    await this.remember(created.dek);
    this.dek = created.dek;
    this.set({ vault: 'unlocked', pendingRecovery: false });
  }

  /** A returning standard account, opened from this browser alone: the kept
      key and the cached vault, no network. The real vault is fetched behind
      it (refreshVault). False whenever anything is missing. */
  async quickUnlock(): Promise<boolean> {
    const uid = this.userId;
    if (!uid || this.dek) return !!this.dek;
    const kept = await keyCache.get(uid).catch(() => null);
    if (!kept) return false;
    const { blob, keysCt } = await this.vault.peek().catch(() => ({ blob: null, keysCt: null }));
    if (!blob || !keysCt) return false;
    try {
      this.keys = await openKeys(kept, keysCt);
    } catch {
      return false;
    }
    this.blob = blob;
    this.keysCt = keysCt;
    this.modeNow = 'standard';
    this.dek = kept;
    this.set({ vault: 'unlocked' });
    return true;
  }

  /** Open without asking: the key kept in this browser, or the built-in
      passphrase. False when the person set their own. */
  async autoUnlock(): Promise<boolean> {
    if (!this.blob) return false;
    const uid = this.userId;
    const kept = uid ? await keyCache.get(uid) : null;
    if (kept && this.keysCt) {
      try {
        await openKeys(kept, this.keysCt);
        this.modeNow = 'standard';
        await this.opened(kept);
        return true;
      } catch {
        await keyCache.set(uid!, null); // stale: the passphrase changed elsewhere
      }
    }
    try {
      const dek = await unlockVault(STANDARD_PASSPHRASE, this.blob);
      this.modeNow = 'standard';
      await this.remember(dek);
      await this.opened(dek);
      return true;
    } catch {
      return false;
    }
  }

  private async remember(dek: CryptoKey) {
    const uid = this.userId;
    if (uid) await keyCache.set(uid, dek).catch(() => undefined);
  }

  /** Turn on a personal passphrase: same key, rewrapped, plus recovery words. */
  async setPassphrase(passphrase: string): Promise<{ mnemonic: string }> {
    if (!this.blob || !this.dek) throw new Error('vault is locked');
    if (this.modeNow !== 'standard') throw new Error('a passphrase is already set');
    const rewrapped = await changePassphrase(STANDARD_PASSPHRASE, passphrase, this.blob);
    const withWords = await addRecovery(passphrase, rewrapped);
    await this.vault.put(withWords.blob, this.keysCt);
    this.blob = withWords.blob;
    this.modeNow = 'passphrase';
    const uid = this.userId;
    if (uid) await keyCache.set(uid, null);
    await this.betaEscrowPassphrase(passphrase);
    return { mnemonic: withWords.mnemonic };
  }

  /** First run with a personal passphrase from the start (kept for tests and API use). */
  async createVault(passphrase: string): Promise<{ mnemonic: string }> {
    const created = await createVault(passphrase);
    const withWords = await addRecovery(passphrase, created.blob);
    const keys: KeysV3 = { v: 3, profiles: [], active: null };
    const keysCt = await sealKeys(created.dek, keys);
    await this.vault.put(withWords.blob, keysCt, true);
    this.blob = withWords.blob;
    this.keysCt = keysCt;
    this.keys = keys;
    this.dek = created.dek;
    this.modeNow = 'passphrase';
    this.set({ vault: 'unlocked', pendingRecovery: true });
    return { mnemonic: withWords.mnemonic };
  }

  acknowledgeRecovery() {
    this.set({ pendingRecovery: false });
  }

  async unlock(passphrase: string) {
    if (!this.blob) throw new Error('no vault to unlock');
    const dek = await unlockVault(passphrase, this.blob);
    this.modeNow = 'passphrase';
    await this.opened(dek);
  }

  async unlockWithMnemonic(words: string) {
    if (!this.blob) throw new Error('no vault to unlock');
    const dek = await unlockWithMnemonic(words, this.blob);
    this.modeNow = 'passphrase';
    await this.opened(dek);
  }

  /** The passphrase and the recovery words are both lost: delete everything of theirs in Primnox Web. The account stays, and
   *  Gate.tsx sets it up again like a new one, without a passphrase. The files go first and the vault last, so that one that
   *  fails on the way can be asked for again. */
  async startOver(): Promise<void> {
    const uid = this.userId;
    if (!uid) throw new Error('not authenticated');
    await this.opts.emptyFiles?.();
    await this.vault.deleteAll();
    // What is kept here is sealed with a key nobody has, and its place in the server's count is of a count that began again.
    await this.opts.forgetHere?.(uid).catch(() => undefined);
    await keyCache.set(uid, null).catch(() => undefined);
    this.blob = null;
    this.keysCt = null;
    this.lock();
  }

  /** Was this account started over in another browser, so that the key here opens nothing of it any more? The keys of the
   *  person's own models are sealed with it, and are in every vault a browser or a PC makes. Offline: no. */
  async startedOver(): Promise<boolean> {
    if (!this.dek) return false;
    const { blob, keysCt } = await this.vault.get();
    if (!blob) return true;
    if (!keysCt) return false;
    return openKeys(this.dek, keysCt).then(
      () => false,
      () => true,
    );
  }

  private async opened(dek: CryptoKey) {
    this.keys = this.keysCt ? await openKeys(dek, this.keysCt).catch(() => this.keys) : this.keys;
    this.dek = dek;
    this.set({ vault: 'unlocked' });
  }

  /** BETA ONLY: the server keeps the passphrase so a locked-out tester can be helped. */
  async betaEscrowPassphrase(passphrase: string) {
    if (!this.opts.betaEscrow || !this.opts.renderApiBase) return;
    await fetch(`${this.opts.renderApiBase}/beta/escrow`, {
      method: 'POST',
      headers: { 'content-type': 'application/json', authorization: `Bearer ${await this.auth.accessToken()}` },
      body: JSON.stringify({ passphrase }),
    }).catch(() => undefined);
  }

  // ── provider keys, sealed in the vault row ─────────────────────────────

  loadKeys() {
    return { profiles: this.keys.profiles.map((p) => ({ ...p })), active: this.keys.active };
  }

  async saveKeys(profiles: ProfileRow[], active: string | null) {
    const keys: KeysV3 = { v: 3, profiles: profiles.map((p) => ({ ...p })), active };
    const keysCt = await sealKeys(this.key, keys);
    if (!this.blob) throw new Error('no vault');
    await this.vault.put(this.blob, keysCt);
    this.keys = keys;
    this.keysCt = keysCt;
  }

  /** A first-run tester with no model gets their capped key; so does someone
   *  whose saved beta key was switched off (their role was removed, then given
   *  back), who would otherwise be left with a key that only says no. Never throws. */
  /** Sets up the beta credit model when this person has a role. Returns why it
   *  couldn't, in words for them, or null (done, already there, or not a tester).
   *  `refused`: the key that was just turned down. Another tab or browser may have the new one already. */
  async claimBetaCredit(refused?: string): Promise<string | null> {
    if (refused) {
      const kept = (await this.vault.get().catch(() => null))?.keysCt;
      const keys = kept ? await openKeys(this.key, kept).catch(() => null) : null;
      const theirs = keys?.profiles.find((p) => p.name === TESTER_PROFILE_NAME)?.api_key;
      if (keys && theirs && theirs !== refused) {
        this.keys = keys;
        this.keysCt = kept!;
        return null;
      }
    }
    // Saved on an earlier default (the first fixed model, OpenRouter's Auto Router, or Jev): move it onto
    // today's one. A model the person chose stays.
    const earlier = (p: { name: string; model: string }) => p.name === TESTER_PROFILE_NAME && EARLIER_MODELS.includes(p.model);
    if (this.keys.profiles.some(earlier))
      await this.saveKeys(
        this.keys.profiles.map((p) => (earlier(p) ? { ...p, model: DEFAULT_MODEL } : p)),
        this.keys.active,
      ).catch(() => undefined);
    const saved = this.keys.profiles.find((p) => p.name === TESTER_PROFILE_NAME);
    if ((this.keys.profiles.length && !saved) || !this.opts.renderApiBase) return null;
    try {
      const deps = { base: this.opts.renderApiBase, accessToken: this.auth.accessToken };
      const status = await fetchTesterStatus(deps);
      if (!status?.eligible) return null;
      // Saved and still live on the server: nothing to do.
      if (saved && status.issued) return null;
      const input = await claimTesterKey(deps, { replace: !saved && status.issued });
      const row = rowFromProfile({ ...input, id: 'beta', createdAt: Date.now() });
      // Keep whichever model they had picked; a fresh account starts on the credit.
      const active = this.keys.active && this.keys.active !== TESTER_PROFILE_NAME ? this.keys.active : row.name;
      await this.saveKeys([...this.keys.profiles.filter((p) => p.name !== TESTER_PROFILE_NAME), row], active);
      return null;
    } catch (e) {
      // Another tab was quicker, and hasn't saved it yet: the next try finds it there.
      if (refused && e instanceof Error && e.message === testerKeyError('already_issued')) return null;
      // Said when they send a message (backend.ts); Settings, then Models still takes a key of their own.
      return e instanceof Error && e.message ? e.message : 'Your AI credits couldn’t be set up just now. Try again later.';
    }
  }

  lock() {
    this.dek = null;
    this.keys = { v: 3, profiles: [], active: null };
    this.set({ vault: this.blob ? 'locked' : 'no-vault', pendingRecovery: false });
  }

  async signOut() {
    const uid = this.userId;
    await this.vault.forget().catch(() => undefined); // kept per account, so before the account goes
    // Signed out first: locking while still signed in opened the account again
    // by itself (the sign-in screen's auto-unlock) and put the key back.
    await this.auth.signOut();
    if (uid) await keyCache.set(uid, null).catch(() => undefined);
    this.lock();
  }
}

/* Same AAD as web/client's ProviderKeyStore, so a v2 bundle still opens. */
async function sealKeys(dek: CryptoKey, keys: KeysV3): Promise<Sealed> {
  return seal(dek, utf8(JSON.stringify(keys)), utf8(aadFor.providerKeys()));
}

async function openKeys(dek: CryptoKey, ct: Sealed): Promise<KeysV3> {
  const raw = JSON.parse(fromUtf8(await open(dek, ct, utf8(aadFor.providerKeys())))) as Record<string, unknown>;
  if (raw.v === 3) return raw as KeysV3;
  // A bundle saved by the v1 web client: its profiles in web/client's shape.
  const old = (raw.profiles as Parameters<typeof rowFromProfile>[0][] | undefined) ?? [];
  const active = old.find((p) => p.id === raw.activeId)?.name ?? old[0]?.name ?? null;
  return { v: 3, profiles: old.map(rowFromProfile), active };
}
