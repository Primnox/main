/* Artifacts on the web: a page, document, diagram or file the model makes,
 * shown in the same card and panel as the desktop app (ArtifactCard,
 * ArtifactPanel, ArtifactFrame).
 *
 * The desktop model makes one with a tool call (backend tools/builtins.py
 * artifact_create). Here the model writes it in its reply between
 * <artifact> tags and the reply is converted as it streams: the tagged part
 * becomes the artifact and the rest stays the reply. No tool calling is
 * needed, so every model can do it, free ones included, through every
 * provider format (OpenAI-compatible, Anthropic, Gemini).
 *
 * Each artifact is one sealed 'set' record (engine.ts), so the server needs
 * no new kind and never sees the content. A record holds at most 512 KB once
 * sealed, so the content is capped and old versions are dropped, oldest
 * first, when the history would not fit. */

export type ArtifactKind = 'html' | 'markdown' | 'svg' | 'mermaid' | 'code' | 'sheet' | 'board' | 'slides' | 'design';
export const KINDS: readonly ArtifactKind[] = ['html', 'markdown', 'svg', 'mermaid', 'code', 'sheet', 'board', 'slides', 'design'];
/** Versions made by hand: one sitting is one version (the desktop's artifacts/service.py save_live). */
export const BY_HAND: readonly string[] = ['edited by you', 'started by you'];
export const SITTING_MS = 10 * 60_000;

export type ArtifactVersion = {
  version: number;
  content: string;
  summary: string | null;
  turn_id: string | null;
  created_at: number;
};

export type ArtifactRec = {
  id: string;
  conversation_id: string;
  title: string;
  kind: ArtifactKind;
  language: string | null;
  created_at: number;
  updated_at: number;
  /** Oldest first; the last is the current version. */
  versions: ArtifactVersion[];
  /** When it was pinned to the sidebar. */
  pinned_at?: number | null;
  /** What the page saved in localStorage (ArtifactFrame's storage shim). */
  data?: Record<string, string>;
};

/** One version's content, in UTF-8 bytes. Sealed and base64'd, a record of this
 *  plus its history stays under the server's 512 KB (records.ts MAX_BODY). */
export const MAX_CONTENT_BYTES = 200_000;
/** The whole record, before sealing: 512 KB of base64 is 384 KB of bytes. */
export const MAX_RECORD_BYTES = 360_000;
/** A page's saved localStorage. */
export const MAX_DATA_BYTES = 100_000;

const enc = new TextEncoder();
export const bytesOf = (s: string) => enc.encode(s).length;

export const current = (a: ArtifactRec): ArtifactVersion => a.versions[a.versions.length - 1]!;

export function newArtifactId(): string {
  const b = crypto.getRandomValues(new Uint8Array(9));
  return `art_${Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('')}`;
}

/** Drops the oldest versions until the record fits; the current one always stays. */
export function fit(a: ArtifactRec): ArtifactRec {
  const out = { ...a, versions: [...a.versions] };
  while (out.versions.length > 1 && bytesOf(JSON.stringify(out)) > MAX_RECORD_BYTES) out.versions.shift();
  return out;
}

/** GET /artifacts row (crs.ts ArtifactRow): no content. */
export function rowOf(a: ArtifactRec, conversationTitle?: string) {
  const v = current(a);
  return {
    id: a.id,
    conversation_id: a.conversation_id,
    conversation_title: conversationTitle,
    title: a.title,
    kind: a.kind,
    language: a.language,
    current_version: v.version,
    bytes: bytesOf(v.content),
    created_at: a.created_at,
    updated_at: a.updated_at,
    pinned_at: a.pinned_at ?? null,
  };
}

/** GET /artifacts/{id} (crs.ts ArtifactFull). An old version no longer kept reads as the oldest kept. */
export function fullOf(a: ArtifactRec, version?: number) {
  const v = (version ? a.versions.find((x) => x.version === version) : null) ?? current(a);
  const { bytes: _b, ...row } = rowOf(a);
  return {
    ...row,
    version: v.version,
    content: v.content,
    summary: v.summary,
    turn_id: v.turn_id,
    versions: a.versions.map((x) => ({
      version: x.version,
      summary: x.summary,
      turn_id: x.turn_id,
      created_at: x.created_at,
      bytes: bytesOf(x.content),
    })),
  };
}

/** The card's fields, kept on the turn so it comes back after a reload. */
export const cardOf = (a: ArtifactRec) => ({ id: a.id, title: a.title, kind: a.kind, language: a.language, version: current(a).version });

// ── What the model is told ────────────────────────────────────────────────

/** Added to the system prompt. Mirrors the desktop tool's description (tools/builtins.py). */
export const ARTIFACT_PROMPT = `
You can make ARTIFACTS: substantial, self-contained pieces the person will keep, reuse or run, shown in a panel beside the chat. Use one for a web page or small app (html), a document, report or essay (markdown), a diagram (mermaid), an image (svg), a spreadsheet (sheet), slides (slides), a whiteboard (board) or a design (design) the person can work in, or a whole file of code (code). Do NOT use one for a short answer, an explanation, a list, a snippet of a few lines, or anything that only makes sense inside the conversation: answer in the reply.

To make one, write it in your reply like this, then say in a sentence what you made:
<artifact title="Budget tracker" kind="html">
...the whole content...
</artifact>
kind is html, markdown, svg, mermaid, sheet, slides, board, design or code. For code add language="python" (or typescript, rust, ...). Write the content as it is: no Markdown code fence around it, and never paste it again outside the tags.

To change an artifact that already exists, write it again whole with its id, and a few words on what changed:
<artifact id="art_..." summary="dark mode added">
...the whole new content...
</artifact>

For a change to part of one, send only what changes, not the whole thing. It is faster and leaves the rest exactly as it was:
<artifact id="art_..." summary="button made green">
<edit>
<old>text copied exactly from it as it is now, long enough to be found only once</old>
<new>what goes there instead</new>
</edit>
</artifact>
Use as many <edit> blocks as it takes. Write it whole again only when most of it changes.

A spreadsheet is kind="sheet": a JSON object, {"sheets":[{"name":"Budget","rows":[["Item","Cost"],["Bus","₹1,200"],["Total","=SUM(B2:B2)"]]}]}. Use Excel formulas for anything worked out, never the answer typed in. A cell may be an object to style it: {"t":"Total","s":{"b":1,"bg":"#d9dbf7","f":"#,##0.00"}}; {"t":"FALSE","k":"check"} is a box to tick, {"t":"Doing","k":"list","o":["To do","Doing"]} a dropdown. "freeze":1 keeps the first row in view; "charts":[{"kind":"column","range":"A1:B9","title":"Cost"}] draws one (column, bar, line, area, pie), placed clear of the table.

slides, board (a whiteboard) and design (screens, posters) are JSON too: {"theme":"Paper","pages":[{"name":"Title","notes":"what to say","items":[{"k":"text","x":92,"y":72,"w":1090,"t":"Key points","fs":48,"b":1}]}]}. A slide is 1280 by 720: keep everything inside it with about 90 to spare at the sides, and nothing over anything else. Themes: Paper, Night, Sand, Forest, Ocean, Ink. k is text, rect, ellipse, diamond, tri, note (a sticky note), frame (a section of a board or an artboard of a design, its name in t; what is placed over it is on it), line (an arrow; "from" and "to" the ids of two things join them) or stamp (one emoji in t). Each has x, y, w, h, and if wanted t words, fs their size, b bold, a l|c|r, c fill, s outline, ink word colour, rd corners, id. Colours: #hex, yellow, orange, red, pink, purple, blue, teal, green, grey, white, black, none, and in slides and designs ink, soft, accent, accent2, bg, which follow the theme. Start a line with "• " for a bullet. Change one with edits to the lines of the things that change.

html must be one self-contained page (inline CSS and JavaScript) that needs no network: it runs offline and cannot load fonts, images or other scripts from the internet. The one exception is these libraries: add the usual <script src> tag and Primnox swaps in an offline copy. Tailwind: https://cdn.tailwindcss.com . Chart.js: https://cdn.jsdelivr.net/npm/chart.js . D3: https://cdn.jsdelivr.net/npm/d3@7 . React: https://unpkg.com/react@18/umd/react.production.min.js, https://unpkg.com/react-dom@18/umd/react-dom.production.min.js and https://unpkg.com/@babel/standalone/babel.min.js, then write JSX in <script type="text/babel">. Primnox's looks kit (skies, glass, pixel art, drawn lines): https://primnox.tech/kit/looks.js , only with instructions that show its calls. localStorage is kept between visits, so trackers and tools can save their data there, and a download link (an <a download> with a blob: or data: URL) saves a file when clicked.`;

/** The chat's artifacts as they are now, newest first, for the system prompt:
 *  the model rewrites an artifact whole, so it needs the current text. */
export function artifactContext(list: ArtifactRec[], budgetChars = 60_000): string {
  if (!list.length) return '';
  let used = 0;
  const parts: string[] = [];
  for (const a of [...list].sort((x, y) => y.updated_at - x.updated_at)) {
    const v = current(a);
    const head = `<artifact id="${a.id}" title="${a.title.replace(/"/g, "'")}" kind="${a.kind}"${a.language ? ` language="${a.language}"` : ''} version="${v.version}">`;
    const body = used + v.content.length > budgetChars ? '(too long to repeat here; rewrite it only if asked)' : v.content;
    used += body.length;
    parts.push(`${head}\n${body}\n</artifact>`);
  }
  return `\n\nThe artifacts in this chat, as they are now:\n${parts.join('\n\n')}`;
}

// ── Reading the reply as it streams ───────────────────────────────────────

export type ArtifactBlock = {
  attrs: Record<string, string>;
  content: string;
  /** False when the reply ended (or was stopped) before </artifact>. */
  closed: boolean;
};

const OPEN = '<artifact';
const CLOSE = '</artifact>';

function parseAttrs(tag: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const m of tag.matchAll(/([a-z_]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/gi)) out[m[1]!.toLowerCase()] = m[2] ?? m[3] ?? '';
  if (out.title) out.title = plainTitle(out.title);
  return out;
}

/** A name as words: a model writing HTML writes its title as HTML too ("Kettle &amp; Leaf"). */
export function plainTitle(title: string): string {
  const names: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', mdash: '\u2014', ndash: '\u2013', rsquo: '\u2019', lsquo: '\u2018' };
  return title.replace(/&(?:#(\d{1,6})|#x([\da-f]{1,5})|([a-z]{2,6}));/gi, (all, d?: string, x?: string, n?: string) =>
    n ? names[n.toLowerCase()] ?? all : String.fromCodePoint(Math.min(0x10ffff, d ? Number(d) : parseInt(x!, 16))));
}

/** The longest end of `s` that could be the start of `token` (or all of it:
 *  "<artifact" is only a tag once the next character says so). */
function partialTail(s: string, token: string): number {
  const low = s.toLowerCase();
  for (let n = Math.min(token.length, s.length); n > 0; n--) if (token.startsWith(low.slice(-n))) return n;
  return 0;
}

/** Splits a streaming reply into what the person reads and the artifacts in it.
 *  push() returns the text that is safe to show now; anything that may be the
 *  start of a tag is held back until the next chunk says. */
/* Small models often forget the tags and paste the whole page in a code block; that
 * showed as a wall of code and nothing opened. A fenced block that starts as a whole
 * page or picture is taken as an artifact once it is long enough to be one. */
const FENCE = /(^|\n)([ \t]*```(?:html|svg|xml)?[ \t]*\r?\n\s*)(?=<!doctype html|<html[\s>]|<svg[\s>])/i;
/** The end of the text might be the start of one: wait for more before showing it. */
const FENCE_TAIL = /(?:^|\n)([ \t]*`{1,3}(?:[a-z]{0,4})?[ \t]*(?:\r?\n\s*(?:<[!a-z ]{0,13})?)?)$/i;
const FENCE_END = /\r?\n[ \t]*```[ \t]*(?=\r?\n|$)/;
const FENCED_MIN = 600;

export class ArtifactStream {
  private buf = '';
  private inside: { attrs: Record<string, string>; content: string; fence?: string; opened: boolean } | null = null;
  /** A tag's own line break goes with it, even when it arrives in the next chunk. */
  private eatBreak = false;
  readonly blocks: ArtifactBlock[] = [];

  constructor(
    private on: {
      open?: (attrs: Record<string, string>) => void;
      close?: (b: ArtifactBlock) => void;
    } = {},
  ) {}

  get writing(): boolean {
    return this.inside !== null;
  }

  push(chunk: string): string {
    this.buf += chunk;
    let shown = '';
    for (;;) {
      if (this.eatBreak && this.buf) {
        if (this.buf === '\r') return shown;
        this.buf = this.buf.replace(/^\r?\n/, '');
        this.eatBreak = false;
      }
      if (!this.inside) {
        const at = this.buf.search(/<artifact[\s>]/i);
        const fence = FENCE.exec(this.buf);
        if (fence && (at < 0 || fence.index < at)) {
          const start = fence.index + fence[1]!.length;
          shown += this.buf.slice(0, start);
          this.buf = this.buf.slice(start + fence[2]!.length);
          this.inside = { attrs: { kind: /^<svg/i.test(this.buf) ? 'svg' : 'html' }, content: '', fence: fence[2]!, opened: false };
          continue;
        }
        if (at < 0) {
          const keep = Math.max(partialTail(this.buf, OPEN), FENCE_TAIL.exec(this.buf)?.[1]?.length ?? 0);
          shown += this.buf.slice(0, this.buf.length - keep);
          this.buf = this.buf.slice(this.buf.length - keep);
          return shown;
        }
        const end = this.buf.indexOf('>', at);
        if (end < 0) {
          shown += this.buf.slice(0, at);
          this.buf = this.buf.slice(at);
          return shown;
        }
        shown += this.buf.slice(0, at);
        this.inside = { attrs: parseAttrs(this.buf.slice(at + OPEN.length, end)), content: '', opened: true };
        this.buf = this.buf.slice(end + 1);
        this.eatBreak = true;
        this.on.open?.(this.inside.attrs);
      } else if (this.inside.fence !== undefined) {
        const end = FENCE_END.exec(this.buf);
        const take = end ? end.index : this.buf.length - (/\r?\n?[ \t]*`{0,3}$/.exec(this.buf)?.[0].length ?? 0);
        this.inside.content += this.buf.slice(0, take);
        this.buf = this.buf.slice(take);
        if (!this.inside.opened && this.inside.content.length >= FENCED_MIN) {
          this.inside.opened = true;
          this.inside.attrs.title = titleOf(this.inside.content);
          this.on.open?.(this.inside.attrs);
        }
        if (!end) return shown;
        const { attrs, content, fence: head, opened } = this.inside;
        this.inside = null;
        if (!opened) {
          // A few lines of example: part of the answer, shown as it was written.
          shown += head + content + this.buf.slice(0, end[0].length);
          this.buf = this.buf.slice(end[0].length);
          continue;
        }
        this.buf = this.buf.slice(end[0].length);
        this.eatBreak = true;
        const b = { attrs, content, closed: true };
        this.blocks.push(b);
        this.on.close?.(b);
      } else {
        const at = this.buf.toLowerCase().indexOf(CLOSE);
        if (at < 0) {
          const keep = partialTail(this.buf, CLOSE);
          this.inside.content += this.buf.slice(0, this.buf.length - keep);
          this.buf = this.buf.slice(this.buf.length - keep);
          return shown;
        }
        this.inside.content += this.buf.slice(0, at);
        this.buf = this.buf.slice(at + CLOSE.length);
        this.eatBreak = true;
        const b = { attrs: this.inside.attrs, content: tidy(this.inside.content), closed: true };
        this.inside = null;
        this.blocks.push(b);
        this.on.close?.(b);
      }
    }
  }

  /** The reply ended: what was held back is shown, and an artifact cut off
   *  mid-way is still kept (the person can ask to finish it). */
  end(): string {
    if (this.inside && !this.inside.opened) {
      const rest = `${this.inside.fence ?? ''}${this.inside.content}${this.buf}`;
      this.inside = null;
      this.buf = '';
      return rest;
    }
    if (this.inside) {
      const b = { attrs: this.inside.attrs, content: tidy(this.inside.content + this.buf), closed: false };
      this.inside = null;
      this.buf = '';
      this.blocks.push(b);
      this.on.close?.(b);
      return '';
    }
    const rest = this.buf;
    this.buf = '';
    return rest;
  }
}

/** A name from the thing itself, for when the model gave none. */
export function titleOf(content: string): string {
  const m = /<title[^>]*>([^<]{1,200})<\/title>/i.exec(content) ?? /<h1[^>]*>([^<]{1,200})<\/h1>/i.exec(content) ?? /^#{1,2} +(.{1,200})$/m.exec(content);
  return m ? plainTitle(m[1]!.trim()) : '';
}

/** A model that fenced the content anyway: the fence is not part of it. */
function tidy(content: string): string {
  const t = content.replace(/\s+$/, '');
  const m = /^\s*```[\w+-]*[ \t]*\r?\n([\s\S]*?)\r?\n```\s*$/.exec(t);
  return m ? m[1]! : t;
}

/** The kind the model named, or one guessed from the content. */
export function kindOf(attrs: Record<string, string>, content: string): ArtifactKind {
  const k = (attrs.kind ?? attrs.type ?? '').toLowerCase().trim();
  if ((KINDS as readonly string[]).includes(k)) return k as ArtifactKind;
  if (k === 'md' || k === 'document' || k === 'text') return 'markdown';
  if (k === 'react' || k === 'page' || k === 'web') return 'html';
  const c = content.trimStart().toLowerCase();
  if (c.startsWith('<svg')) return 'svg';
  if (c.startsWith('<!doctype') || c.startsWith('<html')) return 'html';
  if (/^(graph|flowchart|sequencediagram|classdiagram|statediagram|erdiagram|gantt|pie|mindmap)\b/.test(c)) return 'mermaid';
  return attrs.language ? 'code' : 'markdown';
}
