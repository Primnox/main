/* What a PC sealed opens in the browser (tests/pc-sync-seals.json; the other half is backend/tests/test_sync_seal.py). */
import { describe, expect, it } from 'vitest';
import { fromUtf8, open, unlockVault, utf8, type VaultBlob } from '../../web/client/src/crypto';
import { aadFor } from '../../web/client/src/crypto/aad';
import { toBlob, type WireVault } from '../../web/client/src/vault/remote';
import { openLive, openRecord } from '../src/web/engine/seal';
import { STANDARD_PASSPHRASE } from '../src/web/engine/session';
import seals from './pc-sync-seals.json';

describe('a PC’s chats in the browser', () => {
  const pc = seals.pc;
  const blob = (): VaultBlob => toBlob(pc.standard as unknown as WireVault);

  it('opens the vault that the PC made for an account that had none', async () => {
    const key = await unlockVault(STANDARD_PASSPHRASE, blob());
    const keys = JSON.parse(fromUtf8(await open(key, pc.standard.keys_ct as never, utf8(aadFor.providerKeys()))));
    expect(keys).toEqual({ v: 3, profiles: [], active: null });
  });

  it('opens what the PC sealed, short, long and live', async () => {
    const key = await unlockVault(STANDARD_PASSPHRASE, blob());
    expect(await openRecord(key, 'conv', 'conv_fixture-1', pc.short)).toEqual(seals.short);
    expect(await openRecord(key, 'turn', 'turn_fixture-1', pc.long)).toEqual(seals.long);
    expect(await openLive(key, pc.live)).toEqual({ p: 7 });
    await expect(openRecord(key, 'conv', 'conv_2', pc.short)).rejects.toThrow();
  });
});
