/* PrimnoxClient — the single object the UI holds.

   Composes auth, the vault, provider keys, the event feed, the runtime store,
   the model router, and the turn driver into one API. Everything below the
   surface follows CRS/1.0-W: the browser owns all content, the server sees only
   ciphertext + envelopes. */

import {
  addRecovery,
  changePassphrase,
  createVault,
  hasRecovery,
  unlockVault,
  unlockWithMnemonic,
  type Sealed,
  type VaultBlob,
} from './crypto';
import { newId } from './ids';
import { ModelRouter } from './model';
import { TESTER_PROFILE_NAME, claimTesterKey, fetchTesterStatus, type TesterStatus } from './model/testerCredit';
import { EventFeed } from './runtime/realtime';
import type { RealtimeSource } from './runtime/realtime';
import { RuntimeStore } from './runtime/store';
import { runTurn, type LocalTurnEvent, type RunTurnResult } from './runtime/turn';
import { sealEventPayload } from './runtime/eventcodec';
import type { ConversationMetaPatch } from './runtime/events';
import type { Transport } from './runtime/transport';
import { OfflineAwareTransport } from './runtime/offline';
import type { LocalStore } from './storage/idb';
import type { SessionStore } from './auth/session';
import { ProviderKeyStore, type Profile, type ProfileInput, type ProfilePatch } from './vault/keys';
import { deleteVault, fetchVault, putVault, type VaultRemoteDeps } from './vault/remote';
import type { TurnRecord } from './context/bundle';

export type VaultState = 'no-vault' | 'locked' | 'unlocked';

export interface PrimnoxSnapshot {
  vault: VaultState;
  /** true between createVault() and acknowledgeRecovery() — the mnemonic must
      be shown and confirmed once before the app proceeds (resolved Q9) */
  pendingRecovery: boolean;
  online: boolean;
  deviceId: string;
}

export interface PrimnoxConfig {
  renderApiBase: string;
  githubAppSlug: string;
  /** GitHub App OAuth client id (not secret). Empty disables GitHub connect. */
  githubClientId?: string;
  /** BETA ONLY — escrow the passphrase with the server on vault creation. */
  betaEscrow?: boolean;
  systemPrompt: string;
}

export interface PrimnoxDeps {
  config: PrimnoxConfig;
  auth: SessionStore;
  transport: Transport;
  realtime: RealtimeSource;
  store: LocalStore;
}

const DEFAULT_SYSTEM_PROMPT =
  'You are Primnox, a personal AI environment running on the user\'s own machine. ' +
  'Be plain, specific, and non-euphemistic. When something fails, say what happened.';

export class PrimnoxClient {
  readonly runtime = new RuntimeStore();

  private readonly deps: PrimnoxDeps;
  private readonly router = new ModelRouter();
  private readonly offline: OfflineAwareTransport | null;

  private dek: CryptoKey | null = null;
  private vaultBlob: VaultBlob | null = null;
  private keysCt: Sealed | null = null;
  private keys = new ProviderKeyStore();
  private feed: EventFeed | null = null;
  private deviceId = '';

  private readonly aborts = new Map<string, AbortController>();
  private readonly listeners = new Set<() => void>();
  private snapshot: PrimnoxSnapshot = {
    vault: 'no-vault',
    pendingRecovery: false,
    online: true,
    deviceId: '',
  };

  constructor(deps: PrimnoxDeps) {
    this.deps = deps;
    this.offline = deps.transport instanceof OfflineAwareTransport ? deps.transport : null;
  }

  get auth(): SessionStore {
    return this.deps.auth;
  }
  get githubAppSlug(): string {
    return this.deps.config.githubAppSlug;
  }
  get githubClientId(): string {
    return this.deps.config.githubClientId ?? '';
  }
  get betaEscrow(): boolean {
    return this.deps.config.betaEscrow ?? false;
  }
  get renderApiBase(): string {
    return this.deps.config.renderApiBase;
  }

  // ── observable ───────────────────────────────────────────────────────

  subscribe = (fn: () => void): (() => void) => {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  };
  getSnapshot = (): PrimnoxSnapshot => this.snapshot;

  private emit(patch: Partial<PrimnoxSnapshot>): void {
    this.snapshot = { ...this.snapshot, ...patch };
    for (const l of this.listeners) l();
  }

  // ── lifecycle ────────────────────────────────────────────────────────

  async init(): Promise<void> {
    this.deviceId =
      (await this.deps.store.get<string>('deviceId')) ??
      (typeof crypto.randomUUID === 'function' ? `dev_${crypto.randomUUID()}` : newId('job'));
    await this.deps.store.set('deviceId', this.deviceId);
    this.emit({ deviceId: this.deviceId, online: typeof navigator === 'undefined' || navigator.onLine });

    if (typeof window !== 'undefined') {
      window.addEventListener('online', () => this.onOnline());
      window.addEventListener('offline', () => this.emit({ online: false }));
    }

    await this.deps.auth.init();
    if (this.deps.auth.getSnapshot().status === 'authenticated') await this.refreshVault();
  }

  private async onOnline(): Promise<void> {
    this.emit({ online: true });
    await this.offline?.drain().catch(() => undefined);
  }

  private vaultRemote(): VaultRemoteDeps {
    return {
      base: this.deps.config.renderApiBase,
      accessToken: this.deps.auth.accessToken,
      store: this.deps.store,
    };
  }

  /** Load the sealed vault + keys blobs after sign-in. */
  async refreshVault(): Promise<void> {
    const { blob, keysCt } = await fetchVault(this.vaultRemote());
    this.vaultBlob = blob;
    this.keysCt = keysCt;
    this.emit({ vault: blob ? 'locked' : 'no-vault' });
  }

  // ── vault ────────────────────────────────────────────────────────────

  /* First run. Forces recovery-mnemonic capture (resolved Q9).

     Nothing is adopted until the server has the blob. A half-applied create —
     in-memory DEK kept after a failed save — is what turns one bad network
     moment into "wrong passphrase or corrupt vault" on the next visit: the
     retry mints a different DEK, and whichever attempt eventually reached the
     server is the only passphrase that still works. */
  async createVault(passphrase: string): Promise<{ mnemonic: string }> {
    const created = await createVault(passphrase);
    const withRecovery = await addRecovery(passphrase, created.blob);
    const keys = new ProviderKeyStore();
    const keysCt = await keys.seal(created.dek);

    await putVault(this.vaultRemote(), withRecovery.blob, keysCt);

    this.vaultBlob = withRecovery.blob;
    this.dek = created.dek;
    this.keys = keys;
    this.keysCt = keysCt;
    await this.startFeed();
    this.emit({ vault: 'unlocked', pendingRecovery: true });
    return { mnemonic: withRecovery.mnemonic };
  }

  /** The user confirmed they saved the recovery phrase. */
  acknowledgeRecovery(): void {
    this.emit({ pendingRecovery: false });
  }

  async unlock(passphrase: string): Promise<void> {
    if (!this.vaultBlob) throw new Error('no vault to unlock');
    await this.afterUnlock(await unlockVault(passphrase, this.vaultBlob));
  }

  async unlockWithMnemonic(mnemonic: string): Promise<void> {
    if (!this.vaultBlob) throw new Error('no vault to unlock');
    await this.afterUnlock(await unlockWithMnemonic(mnemonic, this.vaultBlob));
  }

  hasRecovery(): boolean {
    return !!this.vaultBlob && hasRecovery(this.vaultBlob);
  }

  /** BETA ONLY — send the plaintext passphrase to the server's escrow so a
      locked-out tester can be recovered (config.betaEscrow gates it; the
      endpoint 404s when the server flag is off). Best-effort: never blocks
      vault creation. */
  async betaEscrowPassphrase(passphrase: string): Promise<void> {
    if (!this.deps.config.betaEscrow || !this.deps.config.renderApiBase) return;
    try {
      await fetch(`${this.deps.config.renderApiBase}/beta/escrow`, {
        method: 'POST',
        headers: {
          'content-type': 'application/json',
          authorization: `Bearer ${await this.deps.auth.accessToken()}`,
        },
        body: JSON.stringify({ passphrase }),
      });
    } catch {
      /* escrow is a convenience, not a gate */
    }
  }

  /** Issue a fresh recovery mnemonic, invalidating the previous one. Returns
      the new phrase to show once. */
  async regenerateRecovery(passphrase: string): Promise<{ mnemonic: string }> {
    if (!this.vaultBlob) throw new Error('no vault');
    const { blob, mnemonic } = await addRecovery(passphrase, this.vaultBlob);
    this.vaultBlob = blob;
    await putVault(this.vaultRemote(), this.vaultBlob, this.keysCt);
    return { mnemonic };
  }

  async changePassphrase(oldPass: string, newPass: string): Promise<void> {
    if (!this.vaultBlob) throw new Error('no vault');
    this.vaultBlob = await changePassphrase(oldPass, newPass, this.vaultBlob);
    await putVault(this.vaultRemote(), this.vaultBlob, this.keysCt);
  }

  lock(): void {
    this.dek = null;
    this.feed?.stop();
    this.feed = null;
    this.keys = new ProviderKeyStore();
    this.emit({ vault: this.vaultBlob ? 'locked' : 'no-vault' });
  }

  /** Give up on the current vault: delete it server-side and locally and drop
      back to first-run. For a lost passphrase with no recovery phrase — the
      data is gone by design; this makes "start over" possible without the
      console. The GitHub connection is left intact. */
  async forgetVault(): Promise<void> {
    await deleteVault(this.vaultRemote());
    this.dek = null;
    this.vaultBlob = null;
    this.keysCt = null;
    this.keys = new ProviderKeyStore();
    this.feed?.stop();
    this.feed = null;
    await this.deps.store.set('cursor', 0);
    this.emit({ vault: 'no-vault', pendingRecovery: false });
  }

  private async afterUnlock(dek: CryptoKey): Promise<void> {
    this.dek = dek;
    this.keys = this.keysCt
      ? await ProviderKeyStore.unseal(dek, this.keysCt).catch(() => new ProviderKeyStore())
      : new ProviderKeyStore();
    await this.startFeed();
    this.emit({ vault: 'unlocked' });
  }

  private async startFeed(): Promise<void> {
    if (!this.dek || this.feed) return;
    /* Always from the start. The chats themselves live only in memory, so
       resuming from a saved cursor replayed into an empty store and every
       earlier chat vanished on reload. Replaying the whole (batched) log is
       cheap at beta sizes; a sealed local snapshot can shorten it later. */
    const from = 0;
    this.feed = new EventFeed({
      store: this.runtime,
      transport: this.deps.transport,
      realtime: this.deps.realtime,
      dek: this.dek,
      onDecryptError: (row, err) =>
        console.warn(`[feed] dropped event ${row.event_id} (${row.kind}):`, err),
    });
    this.runtime.subscribe(() => {
      void this.deps.store.set('cursor', this.runtime.getState().cursor);
    });
    await this.feed.start(from);
  }

  // ── model profiles ──────────────────────────────────────────────────

  listProfiles(): Profile[] {
    return this.keys.list();
  }

  /** Whether this account gets Primnox beta credit (null: not offered). */
  async testerCreditStatus(): Promise<TesterStatus | null> {
    return fetchTesterStatus({ base: this.deps.config.renderApiBase, accessToken: this.deps.auth.accessToken });
  }

  /** Fetch this tester's own capped key, save it in the vault and use it. A
      replaced key drops the old profile, whose key the server switched off. */
  async claimTesterCredit(replace = false): Promise<Profile> {
    this.requireDek();
    const input = await claimTesterKey(
      { base: this.deps.config.renderApiBase, accessToken: this.deps.auth.accessToken },
      { replace },
    );
    for (const old of this.keys.list()) {
      if (old.provider === 'openrouter' && old.name === TESTER_PROFILE_NAME) this.keys.remove(old.id);
    }
    const p = this.keys.save(input);
    this.keys.setActive(p.id);
    await this.persistKeys();
    return p;
  }

  async saveProfile(input: ProfileInput): Promise<Profile> {
    this.requireDek();
    const p = this.keys.save(input);
    await this.persistKeys();
    return p;
  }

  async deleteProfile(id: string): Promise<void> {
    this.requireDek();
    this.keys.remove(id);
    await this.persistKeys();
  }

  activeProfileId(): string | null {
    return this.keys.activeId() ?? null;
  }

  async activateProfile(id: string): Promise<void> {
    this.requireDek();
    this.keys.setActive(id);
    await this.persistKeys();
  }

  async patchProfile(id: string, fields: ProfilePatch): Promise<void> {
    this.requireDek();
    this.keys.patch(id, fields);
    await this.persistKeys();
  }

  exportProfiles(): Array<Omit<Profile, 'apiKey'>> {
    return this.keys.exportProfiles();
  }

  async importProfiles(rows: Array<Partial<Profile>>): Promise<number> {
    this.requireDek();
    const n = this.keys.importProfiles(rows);
    await this.persistKeys();
    return n;
  }

  /** Replace every saved profile, and which is in use, in one vault write. The
      desktop interface edits its provider list as a whole; matching by name
      keeps each profile's id. */
  async replaceProfiles(inputs: ProfileInput[], activeName: string | null): Promise<Profile[]> {
    this.requireDek();
    const prev = new Map(this.keys.list().map((p) => [p.name, p]));
    for (const p of this.keys.list()) this.keys.remove(p.id);
    const saved = inputs.map((i) => this.keys.save({ ...i, id: prev.get(i.name)?.id }));
    const active = saved.find((p) => p.name === activeName) ?? saved[0];
    if (active) this.keys.setActive(active.id);
    await this.persistKeys();
    return saved;
  }

  private async persistKeys(): Promise<void> {
    this.keysCt = await this.keys.seal(this.requireDek());
    if (this.vaultBlob) await putVault(this.vaultRemote(), this.vaultBlob, this.keysCt);
  }

  // ── chat ─────────────────────────────────────────────────────────────

  async send(
    conversationId: string,
    userText: string,
    opts: {
      profileId?: string;
      history?: TurnRecord[];
      onEvent?: (e: LocalTurnEvent) => void;
      /** the id the interface already shows for this turn */
      turnId?: string;
      retryOf?: string | null;
      /** overrides the configured system prompt for this turn */
      systemPrompt?: string;
    } = {},
  ): Promise<RunTurnResult> {
    const dek = this.requireDek();
    const profile = this.keys.runnable(opts.profileId);
    if (!profile) {
      return { ok: false, turnId: '', error: { code: 'provider_auth', message: 'add a model profile first', retryable: false } };
    }

    const ac = new AbortController();
    const result = await runTurn(
      {
        router: this.router,
        transport: this.deps.transport,
        dek,
        profile,
        originDeviceId: this.deviceId,
        onEvent: opts.onEvent,
      },
      {
        conversationId,
        userText,
        context: {
          systemPrompt: opts.systemPrompt || this.deps.config.systemPrompt || DEFAULT_SYSTEM_PROMPT,
          history: opts.history ?? [],
        },
        signal: ac.signal,
        turnId: opts.turnId,
        retryOf: opts.retryOf,
        onStart: (turnId) => this.aborts.set(turnId, ac),
      },
    );
    if (result.turnId) this.aborts.delete(result.turnId);
    // let the feed fold the turn's events into the runtime store before we return
    await this.feed?.whenIdle().catch(() => undefined);
    return result;
  }

  /** Rename, pin, archive or delete a chat on every device: one sealed event. */
  async setConversationMeta(conversationId: string, patch: ConversationMetaPatch): Promise<void> {
    const dek = this.requireDek();
    const eventId = newId('evt');
    const payload = await sealEventPayload(dek, eventId, 'conversation.meta', patch);
    // The log files every event under a turn; a chat's own settings use the
    // chat's id there (the server checks only its shape).
    await this.deps.transport.postEvent({ eventId, turnId: conversationId, conversationId, kind: 'conversation.meta', payload });
  }

  cancel(turnId: string): void {
    this.aborts.get(turnId)?.abort();
  }

  newConversationId(): string {
    return newId('conv');
  }

  private requireDek(): CryptoKey {
    if (!this.dek) throw new Error('vault is locked');
    return this.dek;
  }
}
