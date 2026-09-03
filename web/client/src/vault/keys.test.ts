import { describe, expect, it } from 'vitest';
import { createVault } from '../crypto/vault';
import { ProviderKeyStore } from './keys';

const FAST = { alg: 'argon2id', m: 1024, t: 1, p: 1 } as const;

describe('ProviderKeyStore', () => {
  it('seals and unseals profiles under the DEK, bound by AAD', async () => {
    const { dek } = await createVault('p', FAST);
    const store = new ProviderKeyStore();
    const a = store.save({ name: 'OR', provider: 'openrouter', model: 'anthropic/claude-3.5-sonnet', apiKey: 'sk-or-123' });
    store.save({ name: 'fast', provider: 'groq', model: 'llama-3.1-70b', apiKey: 'gsk_456' });

    const sealed = await store.seal(dek);
    const reopened = await ProviderKeyStore.unseal(dek, sealed);

    expect(reopened.list()).toHaveLength(2);
    expect(reopened.get(a.id)?.apiKey).toBe('sk-or-123');
    expect(reopened.runnable(a.id)).toEqual({
      provider: 'openrouter',
      model: 'anthropic/claude-3.5-sonnet',
      apiKey: 'sk-or-123',
    });
  });

  it('a wrong DEK cannot unseal the bundle', async () => {
    const { dek } = await createVault('p', FAST);
    const { dek: other } = await createVault('other', FAST);
    const store = new ProviderKeyStore();
    store.save({ name: 'A', provider: 'anthropic', model: 'claude', apiKey: 'sk-ant' });
    const sealed = await store.seal(dek);
    await expect(ProviderKeyStore.unseal(other, sealed)).rejects.toThrow();
  });

  it('activates, patches and removes profiles', () => {
    const store = new ProviderKeyStore();
    const g = store.save({ name: 'G', provider: 'gemini', model: 'gemini-1.5-flash', apiKey: 'a' });
    const o = store.save({ name: 'O', provider: 'openrouter', model: 'm', apiKey: 'b' });

    expect(store.activeId()).toBe(g.id); // first saved becomes active
    store.setActive(o.id);
    expect(store.active()?.id).toBe(o.id);

    store.patch(g.id, { model: 'gemini-1.5-pro', favourite: true });
    expect(store.get(g.id)?.model).toBe('gemini-1.5-pro');
    expect(store.get(g.id)?.favourite).toBe(true);

    store.remove(o.id);
    expect(store.list()).toHaveLength(1);
    expect(store.activeId()).toBe(g.id); // falls back to a surviving profile
  });

  it('upserts by id and exports without keys', () => {
    const store = new ProviderKeyStore();
    const p = store.save({ name: 'P', provider: 'openrouter', model: 'm1', apiKey: 'k' });
    store.save({ id: p.id, name: 'P', provider: 'openrouter', model: 'm2', apiKey: 'k' });
    expect(store.list()).toHaveLength(1);
    expect(store.get(p.id)?.model).toBe('m2');

    const dump = store.exportProfiles();
    expect(dump[0]).not.toHaveProperty('apiKey');
    expect(dump[0]?.model).toBe('m2');
  });

  it('migrates a v1 bundle', () => {
    const v1 = {
      v: 1,
      entries: { openrouter: { provider: 'openrouter', model: 'm', apiKey: 'sk', label: 'work' } },
      defaultProvider: 'openrouter',
    };
    const store = new ProviderKeyStore(v1);
    const list = store.list();
    expect(list).toHaveLength(1);
    expect(list[0]?.name).toBe('work');
    expect(store.active()?.apiKey).toBe('sk');
  });
});
