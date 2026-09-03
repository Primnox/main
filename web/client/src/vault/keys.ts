/* Saved model profiles (CRS/1.0-W §D3, §5) — the web analogue of the
   desktop's `settings/models.py`.

   A profile is provider + base URL + model + key, named and saved. Where the
   desktop keeps the key in the OS keyring, the web keeps the whole bundle
   sealed under the DEK: written to `vault/keys.enc` in the user's repo and
   mirrored to Supabase, decrypted in the browser per session, never persisted
   in the clear. One profile is active at a time. */

import { type Sealed, fromUtf8, open, seal, utf8 } from '../crypto';
import { aadFor } from '../crypto/aad';
import { newId } from '../ids';
import type { ModelProfile as RunnableProfile, ProviderId } from '../model';

export interface Profile {
  id: string;
  name: string;
  provider: ProviderId;
  model: string;
  apiKey: string;
  baseUrl?: string;
  note?: string;
  favourite?: boolean;
  /** last discovered model list — cached so the picker isn't empty offline */
  models?: string[];
  createdAt: number;
}

export type ProfileInput = Omit<Profile, 'id' | 'createdAt'> & { id?: string };
export type ProfilePatch = Partial<
  Pick<Profile, 'name' | 'model' | 'models' | 'note' | 'favourite' | 'baseUrl' | 'apiKey'>
>;

const PROVIDER_LABEL: Record<ProviderId, string> = {
  openrouter: 'OpenRouter',
  anthropic: 'Anthropic',
  gemini: 'Google Gemini',
  groq: 'Groq',
};
export const labelFor = (p: ProviderId): string => PROVIDER_LABEL[p] ?? p;

interface BundleV2 {
  v: 2;
  profiles: Profile[];
  activeId?: string;
}

// v1: one entry per provider, a `defaultProvider`. Migrated forward on load.
interface EntryV1 {
  provider: ProviderId;
  model: string;
  apiKey: string;
  baseUrl?: string;
  label?: string;
  addedAt?: number;
}

interface AnyBundle {
  v?: number;
  profiles?: Profile[];
  activeId?: string;
  entries?: Record<string, EntryV1 | undefined>;
  defaultProvider?: ProviderId;
}

function migrate(raw: unknown): BundleV2 {
  const b = (raw ?? {}) as AnyBundle;
  if (b.v === 2 && Array.isArray(b.profiles)) {
    return { v: 2, profiles: b.profiles, activeId: b.activeId };
  }
  if (b.v === 1 && b.entries) {
    const profiles: Profile[] = [];
    let activeId: string | undefined;
    for (const e of Object.values(b.entries)) {
      if (!e) continue;
      const id = newId('prof');
      profiles.push({
        id,
        name: e.label || labelFor(e.provider),
        provider: e.provider,
        model: e.model,
        apiKey: e.apiKey,
        ...(e.baseUrl ? { baseUrl: e.baseUrl } : {}),
        createdAt: e.addedAt ?? Date.now(),
      });
      if (b.defaultProvider === e.provider) activeId = id;
    }
    return { v: 2, profiles, activeId: activeId ?? profiles[0]?.id };
  }
  return { v: 2, profiles: [] };
}

export class ProviderKeyStore {
  private bundle: BundleV2;

  constructor(bundle?: unknown) {
    this.bundle = migrate(bundle);
  }

  static async unseal(dek: CryptoKey, sealed: Sealed): Promise<ProviderKeyStore> {
    const pt = await open(dek, sealed, utf8(aadFor.providerKeys()));
    return new ProviderKeyStore(JSON.parse(fromUtf8(pt)) as unknown);
  }

  seal(dek: CryptoKey): Promise<Sealed> {
    return seal(dek, utf8(JSON.stringify(this.bundle)), utf8(aadFor.providerKeys()));
  }

  list(): Profile[] {
    return [...this.bundle.profiles];
  }

  get(id: string): Profile | undefined {
    return this.bundle.profiles.find((p) => p.id === id);
  }

  /** Upsert. With an `id` that exists, merges fields; otherwise creates. */
  save(input: ProfileInput): Profile {
    if (input.id) {
      const existing = this.get(input.id);
      if (existing) {
        Object.assign(existing, input);
        return existing;
      }
    }
    const created: Profile = {
      ...input,
      id: input.id ?? newId('prof'),
      createdAt: Date.now(),
    };
    this.bundle.profiles.push(created);
    if (!this.bundle.activeId) this.bundle.activeId = created.id;
    return created;
  }

  remove(id: string): void {
    this.bundle.profiles = this.bundle.profiles.filter((p) => p.id !== id);
    if (this.bundle.activeId === id) this.bundle.activeId = this.bundle.profiles[0]?.id;
  }

  setActive(id: string): void {
    if (this.get(id)) this.bundle.activeId = id;
  }

  activeId(): string | undefined {
    const id = this.bundle.activeId;
    if (id && this.get(id)) return id;
    return this.bundle.profiles[0]?.id;
  }

  active(): Profile | undefined {
    const id = this.activeId();
    return id ? this.get(id) : undefined;
  }

  patch(id: string, fields: ProfilePatch): void {
    const p = this.get(id);
    if (p) Object.assign(p, fields);
  }

  /** The runtime profile the turn driver needs, for `id` or the active one. */
  runnable(id?: string): RunnableProfile | undefined {
    const p = id ? this.get(id) : this.active();
    if (!p) return undefined;
    return {
      provider: p.provider,
      model: p.model,
      apiKey: p.apiKey,
      ...(p.baseUrl ? { baseUrl: p.baseUrl } : {}),
    };
  }

  /** Keyless snapshot — an export is a file that gets mailed by accident. */
  exportProfiles(): Array<Omit<Profile, 'apiKey'>> {
    return this.bundle.profiles.map((p) => {
      const { apiKey: _drop, ...rest } = p;
      return rest;
    });
  }

  importProfiles(rows: Array<Partial<Profile>>): number {
    let n = 0;
    for (const r of rows) {
      if (!r.provider || !r.model) continue;
      this.save({
        name: r.name || labelFor(r.provider),
        provider: r.provider,
        model: r.model,
        apiKey: r.apiKey ?? '',
        ...(r.baseUrl ? { baseUrl: r.baseUrl } : {}),
        ...(r.note ? { note: r.note } : {}),
        ...(r.favourite ? { favourite: true } : {}),
        ...(r.models ? { models: r.models } : {}),
      });
      n++;
    }
    return n;
  }
}
