/* Sealing one record: AES-256-GCM under the vault's data key (web/client's
 * crypto, unchanged), bound to the record's kind and id so a body can't be
 * moved onto another row. Long text is deflated first: "2." marks a body
 * that was, "1." one that wasn't. Replies compress roughly 3x, which is
 * storage, sync and cache all at once. */
import { fromUtf8, open, seal, utf8 } from '../../../../web/client/src/crypto';

export type Kind = 'conv' | 'turn' | 'set';

/** Below this, deflate's header costs more than it saves. */
const COMPRESS_FROM = 512;

const recordAad = (kind: string, id: string) => utf8(`pnx/rec/v1|${kind}|${id}`);
const LIVE_AAD = utf8('pnx/live/v1');

const canCompress = typeof CompressionStream !== 'undefined';

async function pipe(bytes: Uint8Array, stream: CompressionStream | DecompressionStream): Promise<Uint8Array> {
  const out = new Response(new Response(bytes as BodyInit).body!.pipeThrough(stream));
  return new Uint8Array(await out.arrayBuffer());
}

async function sealBytes(dek: CryptoKey, json: string, aad: Uint8Array): Promise<string> {
  let bytes = utf8(json);
  let v = '1';
  if (canCompress && bytes.length >= COMPRESS_FROM) {
    const packed = await pipe(bytes, new CompressionStream('deflate-raw'));
    if (packed.length < bytes.length) {
      bytes = packed;
      v = '2';
    }
  }
  const s = await seal(dek, bytes, aad);
  return `${v}.${s.iv}.${s.ct}`;
}

async function openBytes<T>(dek: CryptoKey, body: string, aad: Uint8Array): Promise<T> {
  const [v, iv, ct] = body.split('.');
  if ((v !== '1' && v !== '2') || !iv || !ct) throw new Error('not a sealed record');
  let bytes = await open(dek, { v: 1, alg: 'A256GCM', iv, ct }, aad);
  if (v === '2') bytes = await pipe(bytes, new DecompressionStream('deflate-raw'));
  return JSON.parse(fromUtf8(bytes)) as T;
}

export const sealRecord = (dek: CryptoKey, kind: Kind, id: string, value: unknown) =>
  sealBytes(dek, JSON.stringify(value), recordAad(kind, id));

export const openRecord = <T>(dek: CryptoKey, kind: Kind, id: string, body: string) =>
  openBytes<T>(dek, body, recordAad(kind, id));

export const sealLive = (dek: CryptoKey, value: unknown) => sealBytes(dek, JSON.stringify(value), LIVE_AAD);
export const openLive = <T>(dek: CryptoKey, body: string) => openBytes<T>(dek, body, LIVE_AAD);
