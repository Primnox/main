/* Word, Excel and PowerPoint files are zips of XML. The browser can inflate and parse
 * both itself, so reading one takes no library and the file never leaves the page. */

/** A part may unpack to at most this: a small zip can hold gigabytes of zeros. */
const MAX_UNPACKED = 120 * 1024 * 1024;

/** Why a file will not open, in words the viewer shows as they are. */
export class Unreadable extends Error {}

export type Entry = { method: number; packed: number; at: number; crc: number; size: number; flags: number };

/** A file open for editing: its parts stay parsed, so a change is made to the file's own XML and
 *  everything the viewer doesn't know about is kept. `mark` names a paragraph or a cell so the
 *  page can say which one was changed (edit.ts). */
export class Live {
  readonly roots = new Map<string, Element>();
  readonly changed = new Set<string>();
  private ids = new Map<Element, string>();
  private els = new Map<string, Element>();
  mark(el: Element): string {
    let id = this.ids.get(el);
    if (!id) {
      id = `e${this.ids.size + 1}`;
      this.ids.set(el, id);
      this.els.set(id, el);
    }
    return id;
  }
  find(id: string): Element | null {
    return this.els.get(id) ?? null;
  }
  /** The part of the file this element is written in. */
  partOf(el: Element): string | null {
    for (const [part, root] of this.roots) if (root === el.ownerDocument.documentElement) return part;
    return null;
  }
}

export class Zip {
  readonly entries = new Map<string, Entry>();
  live: Live | null = null;
  private view: DataView;

  constructor(readonly bytes: Uint8Array) {
    this.view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    // Password-protected Office files, and the formats before 2007, are another container altogether.
    if (bytes.length > 8 && bytes[0] === 0xd0 && bytes[1] === 0xcf) throw new Unreadable('It is password-protected or in an older Office format. Save it without a password as .docx, .xlsx or .pptx, then add it again.');
    let end = -1;
    for (let i = bytes.length - 22; i >= Math.max(0, bytes.length - 65_557); i--)
      if (this.view.getUint32(i, true) === 0x06054b50) {
        end = i;
        break;
      }
    if (end < 0) throw new Unreadable('It is damaged or isn’t a real Office file.');
    const count = this.view.getUint16(end + 10, true);
    let p = this.view.getUint32(end + 16, true);
    const words = new TextDecoder();
    for (let n = 0; n < count && p + 46 <= bytes.length && this.view.getUint32(p, true) === 0x02014b50; n++) {
      const name = this.view.getUint16(p + 28, true);
      const more = this.view.getUint16(p + 30, true) + this.view.getUint16(p + 32, true);
      this.entries.set(words.decode(bytes.subarray(p + 46, p + 46 + name)).replace(/^\//, ''), {
        method: this.view.getUint16(p + 10, true),
        packed: this.view.getUint32(p + 20, true),
        at: this.view.getUint32(p + 42, true),
        crc: this.view.getUint32(p + 16, true),
        size: this.view.getUint32(p + 24, true),
        flags: this.view.getUint16(p + 8, true),
      });
      p += 46 + name + more;
    }
  }

  has(name: string): boolean {
    return this.entries.has(name);
  }

  /** A part as it is stored, still packed. */
  raw(name: string): Uint8Array | null {
    const e = this.entries.get(name);
    if (!e || e.at + 30 > this.bytes.length) return null;
    const from = e.at + 30 + this.view.getUint16(e.at + 26, true) + this.view.getUint16(e.at + 28, true);
    return this.bytes.subarray(from, from + e.packed);
  }

  async read(name: string): Promise<Uint8Array | null> {
    const e = this.entries.get(name);
    const raw = this.raw(name);
    if (!e || !raw) return null;
    if (e.method === 0) return raw;
    if (e.method !== 8) return null;
    if (typeof DecompressionStream === 'undefined') throw new Unreadable('This browser is too old to open Office files. Update it, or download the file.');
    const pipe = new DecompressionStream('deflate-raw');
    const w = pipe.writable.getWriter();
    // A damaged entry fails here and at the read below; the read is the one that is told.
    void w.write(raw as unknown as BufferSource).catch(() => undefined);
    void w.close().catch(() => undefined);
    const r = pipe.readable.getReader();
    const parts: Uint8Array[] = [];
    let size = 0;
    for (;;) {
      const { done, value } = await r.read();
      if (done) break;
      parts.push(value);
      size += value.length;
      if (size > MAX_UNPACKED) {
        void r.cancel().catch(() => undefined);
        throw new Unreadable('It is too large to show here. Download it to open it.');
      }
    }
    const out = new Uint8Array(size);
    let at = 0;
    for (const x of parts) {
      out.set(x, at);
      at += x.length;
    }
    return out;
  }

  async text(name: string): Promise<string | null> {
    const b = await this.read(name);
    return b ? new TextDecoder().decode(b) : null;
  }

  async xml(name: string): Promise<Element | null> {
    const open = this.live?.roots.get(name);
    if (open) return open;
    const t = await this.text(name);
    const root = t === null ? null : parse(t);
    if (root) this.live?.roots.set(name, root);
    return root;
  }

  /** What a part points at: relationship id → its type's last word and the part or address. */
  async rels(part: string): Promise<Map<string, Rel>> {
    const cut = part.lastIndexOf('/') + 1;
    const root = await this.xml(`${part.slice(0, cut)}_rels/${part.slice(cut)}.rels`);
    const out = new Map<string, Rel>();
    for (const r of root ? kids(root, 'Relationship') : []) {
      const to = r.getAttribute('Target') ?? '';
      const outside = r.getAttribute('TargetMode') === 'External';
      out.set(r.getAttribute('Id') ?? '', { kind: (r.getAttribute('Type') ?? '').split('/').pop()!, to: outside ? to : resolve(part.slice(0, cut), to), outside });
    }
    return out;
  }
}

export type Rel = { kind: string; to: string; outside: boolean };

function resolve(base: string, to: string): string {
  if (to.startsWith('/')) return to.slice(1);
  const out = base.split('/').filter(Boolean);
  for (const s of to.split('/')) {
    if (s === '..') out.pop();
    else if (s && s !== '.') out.push(s);
  }
  return out.join('/');
}

export function parse(text: string): Element | null {
  // No Office file declares a document type; one that does is trying to grow when it is read.
  if (text.slice(0, 2000).includes('<!DOCTYPE')) return null;
  const doc = new DOMParser().parseFromString(text, 'application/xml');
  return doc.getElementsByTagName('parsererror').length ? null : doc.documentElement;
}

/* Names are matched without their namespace: the same file saved as "Strict" uses other
   addresses for every one of them, and nothing here is ambiguous without it. */
type Maybe = Element | null | undefined;
export const kids = (el: Maybe, name?: string): Element[] => (el ? Array.from(el.children).filter((c) => !name || c.localName === name) : []);
export function kid(el: Maybe, path: string): Element | null {
  let at: Maybe = el;
  for (const name of path.split('/')) at = at ? Array.from(at.children).find((c) => c.localName === name) : null;
  return at ?? null;
}
export const all = (el: Maybe, name: string): Element[] => (el ? Array.from(el.getElementsByTagNameNS('*', name)) : []);
export function att(el: Maybe, name: string): string | null {
  if (!el) return null;
  const plain = el.getAttribute(name);
  if (plain !== null) return plain;
  for (const a of Array.from(el.attributes)) if (a.localName === name && !a.namespaceURI?.includes('relationships')) return a.value;
  return null;
}
/** r:id, r:embed, r:link: a pointer into the part's relationships. */
export function rid(el: Maybe, name = 'id'): string | null {
  for (const a of Array.from(el?.attributes ?? [])) if (a.localName === name && a.namespaceURI?.includes('relationships')) return a.value;
  return null;
}
export const num = (v: string | null | undefined, or = 0): number => {
  const n = v === null || v === undefined || v === '' ? NaN : Number(v);
  return Number.isFinite(n) ? n : or;
};
/** On unless it says otherwise: <w:b/>, b="1". */
export const yes = (v: string | null): boolean => v !== null && !['0', 'false', 'none', 'off'].includes(v);

const MIME: Record<string, string> = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif', bmp: 'image/bmp', webp: 'image/webp', svg: 'image/svg+xml', tif: 'image/tiff', tiff: 'image/tiff', emf: 'image/emf', wmf: 'image/wmf' };
export type Picture = { part: string; mime: string };
export const pictureAt = (part: string): Picture => ({ part, mime: MIME[part.split('.').pop()!.toLowerCase()] ?? 'application/octet-stream' });
