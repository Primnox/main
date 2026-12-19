/* The browser's half of remote control's seal (the PC's half is
 * backend/primnox2/remote/crypto.py; read its docstring for the design: a
 * fresh P-256 key exchange per link, then AES-256-GCM with counters).
 *
 * Every constant here must match that file: a frame sealed on one side has to
 * open on the other, byte for byte. tests/remote-seal.test.ts checks one frame
 * the Python side produced, so a change to either half shows up at once.
 *
 * WebCrypto is asynchronous, the counters are not: a frame's counter is taken
 * the moment seal() is called, and the caller sends frames in that order
 * (link.ts chains them). Opening is chained the same way. */

const VERSION = 'primnox-remote/1';
export const HELLO = 'h1.';
export const SEALED = 's1.';
export const NONCE_BYTES = 16;

export class SealError extends Error {}

const enc = new TextEncoder();
const dec = new TextDecoder();

export function b64(bytes: Uint8Array): string {
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

export function unb64(text: string): Uint8Array {
  const s = atob(text);
  const out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

async function hkdf(ikm: Uint8Array, salt: Uint8Array, info: string, bytes: number): Promise<Uint8Array> {
  const key = await crypto.subtle.importKey('raw', ikm as BufferSource, 'HKDF', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits(
    { name: 'HKDF', hash: 'SHA-256', salt: salt as BufferSource, info: enc.encode(info) as BufferSource },
    key,
    bytes * 8,
  );
  return new Uint8Array(bits);
}

/** A key pair for one link: the private half, and the public half as it goes in a hello. */
export async function newKey(): Promise<{ privateKey: CryptoKey; publicRaw: Uint8Array }> {
  const pair = (await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, false, ['deriveBits'])) as CryptoKeyPair;
  return { privateKey: pair.privateKey, publicRaw: new Uint8Array(await crypto.subtle.exportKey('raw', pair.publicKey)) };
}

/** The secret both ends of a link reach: this end's private key, the other end's public one. */
export async function shared(privateKey: CryptoKey, peerRaw: Uint8Array): Promise<Uint8Array> {
  let peer: CryptoKey;
  try {
    peer = await crypto.subtle.importKey('raw', peerRaw as BufferSource, { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  } catch {
    throw new SealError('not a public key');
  }
  return new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: peer }, privateKey, 256));
}

export const hello = (obj: object): string => HELLO + b64(enc.encode(JSON.stringify(obj)));

export function readHello(frame: string): Record<string, unknown> | null {
  if (!frame.startsWith(HELLO)) return null;
  try {
    const v = JSON.parse(dec.decode(unb64(frame.slice(HELLO.length))));
    return v && typeof v === 'object' && !Array.isArray(v) ? v : null;
  } catch {
    return null;
  }
}

function iv(n: number): Uint8Array {
  const out = new Uint8Array(12);
  new DataView(out.buffer).setBigUint64(4, BigInt(n));
  return out;
}

const sameBytes = (a: Uint8Array, b: Uint8Array) => a.length === b.length && a.every((x, i) => x === b[i]);

export class Session {
  private sent = 0;
  private next = 0;
  private constructor(private out: CryptoKey, private inKey: CryptoKey) {}

  static async make(secret: Uint8Array, webNonce: Uint8Array, deskNonce: Uint8Array): Promise<Session> {
    if (webNonce.length !== NONCE_BYTES || deskNonce.length !== NONCE_BYTES) throw new SealError('bad nonce');
    const salt = new Uint8Array([...webNonce, ...deskNonce]);
    const key = async (info: string) =>
      crypto.subtle.importKey('raw', (await hkdf(secret, salt, `${VERSION} ${info}`, 32)) as BufferSource, 'AES-GCM', false, [
        'encrypt',
        'decrypt',
      ]);
    return new Session(await key('web->desk'), await key('desk->web'));
  }

  async seal(obj: unknown): Promise<string> {
    const n = this.sent++;
    const nonce = iv(n);
    const ct = new Uint8Array(
      await crypto.subtle.encrypt({ name: 'AES-GCM', iv: nonce as BufferSource }, this.out, enc.encode(JSON.stringify(obj)) as BufferSource),
    );
    return SEALED + b64(new Uint8Array([...nonce, ...ct]));
  }

  async open(frame: string): Promise<Record<string, unknown>> {
    if (!frame.startsWith(SEALED)) throw new SealError('not sealed');
    let raw: Uint8Array;
    try {
      raw = unb64(frame.slice(SEALED.length));
    } catch {
      throw new SealError('not base64');
    }
    const nonce = raw.subarray(0, 12);
    // In order, exactly: anything else was replayed, dropped or moved from another link.
    if (!sameBytes(nonce, iv(this.next))) throw new SealError('out of order');
    let body: ArrayBuffer;
    try {
      body = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: nonce as BufferSource }, this.inKey, raw.subarray(12) as BufferSource);
    } catch {
      throw new SealError('doesn’t open');
    }
    this.next++;
    const v = JSON.parse(dec.decode(body));
    if (!v || typeof v !== 'object' || Array.isArray(v)) throw new SealError('not an object');
    return v;
  }
}
