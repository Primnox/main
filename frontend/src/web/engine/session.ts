/* The signed-in person, before and after the vault opens: Supabase sign-in,
 * the passphrase-wrapped data key, provider keys (sealed in the vault row),
 * and the beta's capped OpenRouter key. Gate.tsx drives it; once it's
 * unlocked, start.ts builds the Engine from its data key.
 *
 * The crypto is web/client's (Argon2id → KEK wraps a random AES-256 DEK; 24
 * BIP-39 words wrap it too), and so is the vault row's wire format. */
import type { SessionStore } from '../../../../web/client/src/auth/session';
import {
  addRecovery,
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
import { claimTesterKey, fetchTesterStatus, TESTER_PROFILE_NAME } from '../../../../web/client/src/model/testerCredit';
import { fetchVault, putVault } from '../../../../web/client/src/vault/remote';
import { LocalStore } from '../../../../web/client/src/storage/idb';
import type { ProfileRow } from '../store';
import { rowFromProfile } from '../profiles';

export type VaultState = 'no-vault' | 'locked' | 'unlocked';
export type SessionSnapshot = { vault: VaultState; pendingRecovery: boolean };

export interface VaultApi {
  get(): Promise<{ blob: VaultBlob | null; keysCt: Sealed | null }>;
  put(blob: VaultBlob, keysCt: Sealed | null): Promise<void>;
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
  return { get: () => fetchVault(deps), put: (blob, keysCt) => putVault(deps, blob, keysCt) };
}

export function memoryVaultApi(): VaultApi {
  let blob: VaultBlob | null = null;
  let keysCt: Sealed | null = null;
  return {
    get: async () => ({ blob, keysCt }),
    put: async (b, k) => {
      blob = b;
      keysCt = k;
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
  private subs = new Set<() => void>();

  constructor(
    readonly auth: SessionStore,
    private vault: VaultApi,
    private opts: { renderApiBase: string; betaEscrow: boolean },
  ) {}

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

  /** First run: nothing is kept until the server has the vault. */
  async createVault(passphrase: string): Promise<{ mnemonic: string }> {
    const created = await createVault(passphrase);
    const withWords = await addRecovery(passphrase, created.blob);
    const keys: KeysV3 = { v: 3, profiles: [], active: null };
    const keysCt = await sealKeys(created.dek, keys);
    await this.vault.put(withWords.blob, keysCt);
    this.blob = withWords.blob;
    this.keysCt = keysCt;
    this.keys = keys;
    this.dek = created.dek;
    this.set({ vault: 'unlocked', pendingRecovery: true });
    return { mnemonic: withWords.mnemonic };
  }

  acknowledgeRecovery() {
    this.set({ pendingRecovery: false });
  }

  async unlock(passphrase: string) {
    if (!this.blob) throw new Error('no vault to unlock');
    await this.opened(await unlockVault(passphrase, this.blob));
  }

  async unlockWithMnemonic(words: string) {
    if (!this.blob) throw new Error('no vault to unlock');
    await this.opened(await unlockWithMnemonic(words, this.blob));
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

  /** A first-run tester with no model gets their capped key. Never throws. */
  async claimBetaCredit(): Promise<void> {
    if (this.keys.profiles.length || !this.opts.renderApiBase) return;
    try {
      const deps = { base: this.opts.renderApiBase, accessToken: this.auth.accessToken };
      const status = await fetchTesterStatus(deps);
      if (!status?.eligible) return;
      const input = await claimTesterKey(deps, { replace: status.issued });
      const row = rowFromProfile({ ...input, id: 'beta', createdAt: Date.now() });
      await this.saveKeys([...this.keys.profiles.filter((p) => p.name !== TESTER_PROFILE_NAME), row], row.name);
    } catch {
      // Settings, then Models still takes a key of their own.
    }
  }

  lock() {
    this.dek = null;
    this.keys = { v: 3, profiles: [], active: null };
    this.set({ vault: this.blob ? 'locked' : 'no-vault', pendingRecovery: false });
  }

  async signOut() {
    this.lock();
    await this.auth.signOut();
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
