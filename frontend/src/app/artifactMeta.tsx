import { PnxBoard, PnxBranch, PnxCode, PnxDocument, PnxGlobe, PnxImage, PnxMusic, PnxPalette, PnxSlides, PnxTable, PnxVideo, withOwnKits } from '@primnox/ui';
import type { ArtifactKind } from '../lib/crs';
import { COLOURS } from './desk/colours';
import { stamp } from './stamp';

/* What each kind is called, drawn as, and saved as. One place, so the card in
   the transcript, the panel and the Library list never disagree. */

export const KIND_LABEL: Record<ArtifactKind, string> = {
  html: 'Web page',
  markdown: 'Document',
  svg: 'Image',
  mermaid: 'Diagram',
  code: 'Code',
  sheet: 'Sheet',
  board: 'Whiteboard',
  slides: 'Slides',
  design: 'Design',
};

/* The lilac accent every artifact surface borrows. */
export const ACCENT = 'var(--pnx-main, #8e95e1)';

/* A web page that is really an animation (the motion-graphics skill) or a
   song (the music skill), told apart by the player each one carries, so the
   card says what it is rather than "Web page". */
export type Flavor = 'animation' | 'music' | null;
export function htmlFlavor(content: string | null | undefined): Flavor {
  if (!content) return null;
  if (content.includes('const SONG') && content.includes('musicEvents')) return 'music';
  if (content.includes('const SCENES') && content.includes('captureStream')) return 'animation';
  return null;
}

export function kindIcon(kind: string, flavor: Flavor = null) {
  if (flavor === 'music') return <PnxMusic />;
  if (flavor === 'animation') return <PnxVideo />;
  switch (kind) {
    case 'html':
      return <PnxGlobe />;
    case 'markdown':
      return <PnxDocument />;
    case 'svg':
      return <PnxImage />;
    case 'mermaid':
      return <PnxBranch />;
    case 'sheet':
      return <PnxTable />;
    case 'board':
      return <PnxBoard />;
    case 'slides':
      return <PnxSlides />;
    case 'design':
      return <PnxPalette />;
    default:
      return <PnxCode />;
  }
}

/* Each kind's own colour, so a row of tabs is told apart at a glance. */
const KIND_COLOR: Record<string, string> = {
  markdown: '#5b9bf0', slides: '#e8804d', design: '#9a8cf0', sheet: '#43a860', data: '#e5646a', html: '#e5646a', board: '#e070a8', svg: '#3fa9a5', mermaid: '#c79a3a', code: '#8a93a6',
};
export const kindColor = (kind: string): string => KIND_COLOR[kind] ?? ACCENT;

/* The same, as a solid tile with ink on it. The desk's five colours: each is at least 6:1 under the ink. */
const [TEAL, PERI, BONE, AMBER, CLAY] = COLOURS;
const KIND_TILE: Record<string, string> = { markdown: PERI, slides: AMBER, design: CLAY, sheet: TEAL, html: CLAY, board: AMBER, svg: TEAL, mermaid: PERI, code: BONE };
export const kindTile = (kind: string, flavor: Flavor = null): string => (flavor === 'music' ? AMBER : flavor === 'animation' ? PERI : KIND_TILE[kind] ?? BONE);

/* Languages as people write them, not as a model tags a code fence. */
const LANGUAGE_LABEL: Record<string, string> = {
  python: 'Python', py: 'Python', javascript: 'JavaScript', js: 'JavaScript', typescript: 'TypeScript',
  ts: 'TypeScript', tsx: 'TSX', jsx: 'JSX', csharp: 'C#', 'c#': 'C#', cpp: 'C++', 'c++': 'C++', c: 'C',
  html: 'HTML', css: 'CSS', json: 'JSON', yaml: 'YAML', yml: 'YAML', toml: 'TOML', sql: 'SQL', xml: 'XML',
  bash: 'Bash', sh: 'Shell', shell: 'Shell', powershell: 'PowerShell', php: 'PHP', go: 'Go', rust: 'Rust',
  ruby: 'Ruby', swift: 'Swift', kotlin: 'Kotlin', java: 'Java', lua: 'Lua', r: 'R',
};

export function languageLabel(language: string): string {
  const key = language.trim().toLowerCase();
  return LANGUAGE_LABEL[key] ?? (key ? key[0].toUpperCase() + key.slice(1) : 'Code');
}

export function kindLabel(kind: string, language?: string | null, flavor: Flavor = null): string {
  if (flavor === 'music') return 'Music';
  if (flavor === 'animation') return 'Animation';
  if (kind === 'code' && language) return languageLabel(language);
  return KIND_LABEL[kind as ArtifactKind] ?? kind;
}

const CODE_EXT: Record<string, string> = {
  python: 'py', py: 'py', javascript: 'js', js: 'js', typescript: 'ts', ts: 'ts', tsx: 'tsx', jsx: 'jsx',
  rust: 'rs', go: 'go', java: 'java', c: 'c', cpp: 'cpp', 'c++': 'cpp', csharp: 'cs', 'c#': 'cs',
  ruby: 'rb', php: 'php', swift: 'swift', kotlin: 'kt', bash: 'sh', shell: 'sh', sh: 'sh', sql: 'sql',
  css: 'css', json: 'json', yaml: 'yml', toml: 'toml', html: 'html', xml: 'xml', r: 'r', lua: 'lua',
};

/** Edited as they look, kept as JSON. */
export const KIND_IS_JSON = new Set(['sheet', 'board', 'slides', 'design']);

/** A file name for saving: the title made safe, plus the kind's extension. */
export function downloadName(title: string, kind: string, language?: string | null): string {
  const ext =
    kind === 'html' ? 'html'
      : kind === 'markdown' ? 'md'
        : kind === 'svg' ? 'svg'
          : kind === 'mermaid' ? 'mmd'
          : KIND_IS_JSON.has(kind) ? 'json'
            : CODE_EXT[(language ?? '').toLowerCase()] ?? 'txt';
  // eslint-disable-next-line no-control-regex
  const base = title.replace(/[\\/:*?"<>|\u0000-\u001f]+/g, ' ').replace(/\s+/g, ' ').trim().replace(/^\.+/, '') || 'artifact';
  return `${base.slice(0, 80)}.${ext}`;
}

const MIME: Record<string, string> = {
  html: 'text/html', markdown: 'text/markdown', svg: 'image/svg+xml', mermaid: 'text/plain', code: 'text/plain',
};

/** Save `content` in the browser — the text is already here, so no round trip. A page with one of Primnox's own kits gets it written in
 *  first: outside Primnox there is nowhere to fetch it from, and the saved page would draw nothing. */
export function saveArtifact(title: string, kind: string, language: string | null | undefined, content: string) {
  if (kind === 'html' && /primnox\.tech\/kit\/|\bLooks\./.test(content)) void withOwnKits(content).then((page) => saveText(title, kind, language, page));
  else saveText(title, kind, language, content);
}

function saveText(title: string, kind: string, language: string | null | undefined, content: string) {
  const url = URL.createObjectURL(new Blob([content], { type: `${MIME[kind] ?? 'text/plain'};charset=utf-8` }));
  const a = document.createElement('a');
  a.href = url;
  a.download = downloadName(title, kind, language);
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  stamp('Exported', `${a.download} exported.`);
}

/** A file made here, to the downloads. */
export function saveBlob(file: Blob, name: string) {
  const url = URL.createObjectURL(file);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  stamp('Exported', `${name} exported.`);
}

const escapeHtml = (t: string) => t.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] as string);

/** A rendered document as a page of its own: the HTML the panel shows, with a
 *  quiet, readable style and nothing that reaches the network. */
export function docAsPage(title: string, bodyHtml: string): string {
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${escapeHtml(title || 'Document')}</title>
<style>
body{margin:0;background:#fff;color:#1b1b1f;font:16px/1.6 "Segoe UI Variable Text","Segoe UI",system-ui,sans-serif}
main{max-width:720px;margin:0 auto;padding:56px 24px}
h1,h2,h3{line-height:1.25;letter-spacing:-.01em}
pre,code{font-family:"Cascadia Code",Consolas,ui-monospace,monospace;font-size:.92em}
pre{background:#f4f4f6;padding:12px 14px;border-radius:8px;overflow:auto}
blockquote{margin:0;padding-left:14px;border-left:3px solid #d6d6de;color:#55555f}
table{border-collapse:collapse}td,th{border:1px solid #e0e0e6;padding:6px 10px}
img,svg{max-width:100%}
button{display:none}
@media (prefers-color-scheme:dark){body{background:#0b0b0d;color:#ececf1}pre{background:#18181c}blockquote{border-color:#33333a;color:#a8a8b3}td,th{border-color:#2a2a30}}
</style></head><body><main>${bodyHtml}</main></body></html>
`;
}

export function saveDocAsPage(title: string, bodyHtml: string) {
  saveArtifact(title, 'html', null, docAsPage(title, bodyHtml));
}

/** What the Download item says, as in Claude: the format by name. */
export function downloadLabel(kind: string, language?: string | null): string {
  if (kind === 'html') return 'Download as HTML';
  if (kind === 'markdown') return 'Download as Markdown';
  if (kind === 'svg') return 'Download as SVG';
  if (kind === 'mermaid') return 'Download as Mermaid';
  const ext = downloadName('x', kind, language).split('.').pop();
  return `Download as .${ext}`;
}

/** Code as a printable page: monospace, wrapped, nothing that runs. */
export function codeAsPage(title: string, code: string): string {
  return docAsPage(title, `<h1>${escapeHtml(title || 'Code')}</h1><pre style="white-space:pre-wrap">${escapeHtml(code)}</pre>`);
}

/** Print a page through the system dialog (where "Save as PDF" lives), from a
 *  hidden frame that runs no script, so the app itself is not printed. */
export function printPage(html: string) {
  const frame = document.createElement('iframe');
  frame.setAttribute('aria-hidden', 'true');
  frame.setAttribute('sandbox', 'allow-same-origin allow-modals');
  frame.style.cssText = 'position:fixed;width:0;height:0;border:0;right:0;bottom:0;visibility:hidden';
  frame.srcdoc = html.replace('@media (prefers-color-scheme:dark)', '@media not all');
  frame.onload = () => {
    try {
      frame.contentWindow?.focus();
      frame.contentWindow?.print();
    } finally {
      window.setTimeout(() => frame.remove(), 60_000);
    }
  };
  document.body.appendChild(frame);
}
