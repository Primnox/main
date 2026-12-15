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

export type ArtifactKind = 'html' | 'markdown' | 'svg' | 'mermaid' | 'code';
export const KINDS: readonly ArtifactKind[] = ['html', 'markdown', 'svg', 'mermaid', 'code'];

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
You can make ARTIFACTS: substantial, self-contained pieces the person will keep, reuse or run, shown in a panel beside the chat. Use one for a web page or small app (html), a document, report or essay (markdown), a diagram (mermaid), an image (svg) or a whole file of code (code). Do NOT use one for a short answer, an explanation, a list, a snippet of a few lines, or anything that only makes sense inside the conversation: answer in the reply.

To make one, write it in your reply like this, then say in a sentence what you made:
<artifact title="Budget tracker" kind="html">
...the whole content...
</artifact>
kind is html, markdown, svg, mermaid or code. For code add language="python" (or typescript, rust, ...). Write the content as it is: no Markdown code fence around it, and never paste it again outside the tags.

To change an artifact that already exists, write it again whole with its id, and a few words on what changed:
<artifact id="art_..." summary="dark mode added">
...the whole new content...
</artifact>

html must be one self-contained page (inline CSS and JavaScript) that needs no network: it runs offline and cannot load fonts, images or other scripts from the internet. The one exception is these libraries: add the usual <script src> tag and Primnox swaps in an offline copy. Tailwind: https://cdn.tailwindcss.com . Chart.js: https://cdn.jsdelivr.net/npm/chart.js . D3: https://cdn.jsdelivr.net/npm/d3@7 . React: https://unpkg.com/react@18/umd/react.production.min.js, https://unpkg.com/react-dom@18/umd/react-dom.production.min.js and https://unpkg.com/@babel/standalone/babel.min.js, then write JSX in <script type="text/babel">. localStorage is kept between visits, so trackers and tools can save their data there, and a download link (an <a download> with a blob: or data: URL) saves a file when clicked.`;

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
  return out;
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
export class ArtifactStream {
  private buf = '';
  private inside: { attrs: Record<string, string>; content: string } | null = null;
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
        if (at < 0) {
          const keep = partialTail(this.buf, OPEN);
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
        this.inside = { attrs: parseAttrs(this.buf.slice(at + OPEN.length, end)), content: '' };
        this.buf = this.buf.slice(end + 1);
        this.eatBreak = true;
        this.on.open?.(this.inside.attrs);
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
