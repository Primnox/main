/* Writing an Office file back. Parts nobody changed are copied as they were stored, byte for
 * byte, so a chart, a macro or a feature Primnox has never heard of comes through untouched. */
import type { Zip } from './zip';

const TABLE = Uint32Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});
export function crc32(b: Uint8Array): number {
  let c = 0xffffffff;
  for (let i = 0; i < b.length; i++) c = TABLE[(c ^ b[i]!) & 255]! ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

async function squeeze(b: Uint8Array): Promise<Uint8Array | null> {
  if (typeof CompressionStream === 'undefined') return null;
  try {
    const pipe = new CompressionStream('deflate-raw');
    const w = pipe.writable.getWriter();
    void w.write(b as unknown as BufferSource).catch(() => undefined);
    void w.close().catch(() => undefined);
    const r = pipe.readable.getReader();
    const parts: Uint8Array[] = [];
    let size = 0;
    for (;;) {
      const { done, value } = await r.read();
      if (done) break;
      parts.push(value);
      size += value.length;
    }
    const out = new Uint8Array(size);
    let at = 0;
    for (const x of parts) {
      out.set(x, at);
      at += x.length;
    }
    return out;
  } catch {
    return null; // Kept unpacked: larger, and just as readable.
  }
}

/** The file again, with `changed` parts in place of the old ones (null takes one out). */
export async function pack(zip: Zip, changed: Map<string, string | Uint8Array | null>): Promise<Uint8Array> {
  const names = new TextEncoder();
  const body: Uint8Array[] = [];
  const index: Uint8Array[] = [];
  let at = 0;
  for (const [name, e] of zip.entries) {
    const text = changed.get(name);
    if (text === null) continue;
    let { method, crc, size } = e;
    let data = zip.raw(name)!;
    if (text !== undefined) {
      const plain = typeof text === 'string' ? names.encode(text) : text;
      const small = await squeeze(plain);
      [method, crc, size, data] = [small ? 8 : 0, crc32(plain), plain.length, small ?? plain];
    }
    const called = names.encode(name);
    // Sizes go in front of the data, so the mark that says "they follow it" comes off.
    const flags = (e.flags & ~8) | (called.length !== name.length ? 0x800 : 0);
    const head = new DataView(new ArrayBuffer(30));
    head.setUint32(0, 0x04034b50, true);
    const same = (v: DataView, p: number) => {
      v.setUint16(p, 20, true);
      v.setUint16(p + 2, flags, true);
      v.setUint16(p + 4, method, true);
      v.setUint16(p + 6, 0, true);
      v.setUint16(p + 8, 0x21, true); // 1 January 1980, the earliest a zip can say
      v.setUint32(p + 10, crc, true);
      v.setUint32(p + 14, data.length, true);
      v.setUint32(p + 18, size, true);
      v.setUint16(p + 22, called.length, true);
    };
    same(head, 4);
    const row = new DataView(new ArrayBuffer(46));
    row.setUint32(0, 0x02014b50, true);
    row.setUint16(4, 20, true);
    same(row, 6);
    row.setUint32(42, at, true);
    body.push(new Uint8Array(head.buffer), called, data);
    index.push(new Uint8Array(row.buffer), called);
    at += 30 + called.length + data.length;
  }
  const listed = index.reduce((n, x) => n + x.length, 0);
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true);
  end.setUint16(8, index.length / 2, true);
  end.setUint16(10, index.length / 2, true);
  end.setUint32(12, listed, true);
  end.setUint32(16, at, true);
  const out = new Uint8Array(at + listed + 22);
  let p = 0;
  for (const x of [...body, ...index, new Uint8Array(end.buffer)]) {
    out.set(x, p);
    p += x.length;
  }
  return out;
}
