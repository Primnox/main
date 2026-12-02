/* Turning an artifact's files into one page that is safe to run.
 *
 * What a workspace holds is text the model wrote: untrusted code, however kind
 * the model. Showing it live means running it, so it runs where it can do
 * nothing: a sandboxed frame with no access to the app (no allow-same-origin, no
 * top navigation, no popups, no forms), and a Content-Security-Policy that
 * lets it use its own inline script and style and nothing from the network.
 * The policy is the second wall, not the first: the sandbox is.
 *
 * The page has to be one file, because a `srcdoc` frame has no address to load a
 * sibling from. So local `<script src>` and `<link rel=stylesheet>` are inlined
 * here, and anything that points outside (a CDN, an image URL) is left as written
 * and reported as blocked, which is what the policy will do to it.
 *
 * Pure: files in, a document and a list of what could not be loaded out. */

export type PreviewOk = {
  ok: true;
  /** The path of the page everything else was folded into. */
  entry: string;
  /** The finished document, for a frame's `srcDoc`. */
  doc: string;
  /** Outside addresses the page asks for: the frame blocks them. */
  blocked: string[];
  /** Local files the page names that the artifact does not have. */
  missing: string[];
};
export type PreviewResult =
  | PreviewOk
  | { ok: false; reason: 'none' | 'empty' | 'too-large' };

/* Past this a frame is slow to start and the page is probably carrying data
   it should not (Claude's own limit is 16 MiB; a local frame has less to gain). */
export const PREVIEW_MAX_CHARS = 4_000_000;
const REPORT_MAX = 8;

/* Inline script and style are what a self-contained page is made of, so they
   are allowed; everything that reaches outward is not. `form-action` and
   `base-uri` close the two ways a page could send its reader somewhere else
   without a script. */
export const PREVIEW_CSP = [
  "default-src 'none'",
  "script-src 'unsafe-inline'",
  "style-src 'unsafe-inline'",
  'img-src data: blob:',
  'font-src data:',
  'media-src data: blob:',
  "connect-src 'none'",
  "frame-src 'none'",
  "object-src 'none'",
  "form-action 'none'",
  "base-uri 'none'",
].join('; ');

/* Runs before the page's own code. It has three jobs.
   1. A frame with an opaque origin throws on `localStorage`, and a page that
      saves a score or a to-do list would die on its first line. They get an
      in-memory stand-in that lasts until the frame is reloaded.
   2. Errors and unhandled rejections are reported to the app, which shows them,
      so a blank frame is never a mystery.
   3. A link would navigate the frame itself to wherever it points. Clicks on
      links are stopped and reported, except in-page `#anchors`. */
export const PREVIEW_SHIM = `(function(){
var P='__primnoxPreview';
function send(o){try{o[P]=true;parent.postMessage(o,'*');}catch(e){}}
function mem(){var d={};return{
getItem:function(k){return Object.prototype.hasOwnProperty.call(d,k)?d[k]:null;},
setItem:function(k,v){d[k]=String(v);},
removeItem:function(k){delete d[k];},
clear:function(){d={};},
key:function(i){var k=Object.keys(d);return i<k.length?k[i]:null;},
get length(){return Object.keys(d).length;}};}
['localStorage','sessionStorage'].forEach(function(n){
try{window[n].getItem('x');}catch(e){try{Object.defineProperty(window,n,{value:mem(),configurable:true});}catch(e2){}}});
window.addEventListener('error',function(e){send({type:'error',message:String(e.message||'Error').slice(0,300),line:e.lineno||0});});
window.addEventListener('unhandledrejection',function(e){var r=e.reason;send({type:'error',message:String((r&&r.message)||r||'Unhandled promise rejection').slice(0,300),line:0});});
document.addEventListener('click',function(e){
var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;if(!a)return;
var h=a.getAttribute('href')||'';if(h.charAt(0)==='#')return;
e.preventDefault();send({type:'link',href:h.slice(0,200)});},true);
})();`.replace(/\n/g, '');
/* One line, on purpose: the page starts on the same line as this prelude, so an
   error "on line 7" is line 7 of what the model wrote, not of what was injected
   above it. (A script file folded into the page reports its line in the folded
   document, which is the most a single `srcdoc` can say.) */

const HTML_FILE = /\.html?$/i;
const EXTERNAL = /^(?:[a-z][a-z0-9+.-]*:|\/\/)/i;
const ATTR = /([^\s=/>"']+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>"']+)))?/g;

/* The page a preview starts from: `index.html` at the top, else any index.html,
   else the shallowest .html file; null when the artifact has none. */
export function previewEntry(files: Record<string, string>): string | null {
  const html = Object.keys(files).filter((n) => HTML_FILE.test(n));
  if (html.length === 0) return null;
  const top = html.find((n) => /^index\.html?$/i.test(n));
  if (top) return top;
  const nested = html.find((n) => /(^|\/)index\.html?$/i.test(n));
  if (nested) return nested;
  return [...html].sort((a, b) => a.split('/').length - b.split('/').length || a.localeCompare(b))[0];
}

function attributes(source: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const m of source.matchAll(ATTR)) {
    out[m[1].toLowerCase()] = m[2] ?? m[3] ?? m[4] ?? '';
  }
  return out;
}

/* A reference in the page to a file in the artifact: relative to the page's own
   folder, or from the top when it starts with a slash; `./`, `../`, a query or a
   fragment are tolerated, and a file differing only in case is still found. */
function resolve(from: string, ref: string, files: Record<string, string>): string | null {
  let r = ref.trim().split('#')[0].split('?')[0];
  if (!r || EXTERNAL.test(r)) return null;
  try { r = decodeURIComponent(r); } catch { /* keep it as written */ }
  const dir = from.includes('/') ? from.slice(0, from.lastIndexOf('/') + 1) : '';
  const parts = (r.startsWith('/') ? r.slice(1) : dir + r).split('/');
  const out: string[] = [];
  for (const p of parts) {
    if (p === '' || p === '.') continue;
    if (p === '..') out.pop();
    else out.push(p);
  }
  const path = out.join('/');
  if (path in files) return path;
  const lower = path.toLowerCase();
  return Object.keys(files).find((k) => k.toLowerCase() === lower) ?? null;
}

/* Code placed inside a <script> or <style> must not be able to close it early. */
const inScript = (code: string) => code.replace(/<\/(script)/gi, '<\\/$1').replace(/<!--/g, '<\\!--');
const inStyle = (code: string) => code.replace(/<\/(style)/gi, '<\\/$1');

const addUnique = (list: string[], value: string) => {
  if (value && !list.includes(value) && list.length < REPORT_MAX) list.push(value);
};

export function buildPreview(files: Record<string, string>, wanted?: string): PreviewResult {
  const entry = wanted && wanted in files ? wanted : previewEntry(files);
  if (!entry) return { ok: false, reason: 'none' };
  let html = files[entry] ?? '';
  if (!html.trim()) return { ok: false, reason: 'empty' };

  const blocked: string[] = [];
  const missing: string[] = [];

  // Things that would take the frame somewhere else, or change how every address in it resolves.
  html = html
    .replace(/<meta\b[^>]*http-equiv\s*=\s*["']?refresh["']?[^>]*>/gi, '')
    .replace(/<base\b[^>]*>/gi, '');

  // <script src="app.js"></script>, with whatever else the tag said (type=module) kept.
  html = html.replace(/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi, (whole, rawAttrs: string) => {
    const a = attributes(rawAttrs);
    if (!('src' in a)) return whole;
    if (EXTERNAL.test(a.src.trim())) {
      if (!/^data:/i.test(a.src.trim())) addUnique(blocked, a.src.trim());
      return whole;
    }
    const path = resolve(entry, a.src, files);
    if (path === null) {
      addUnique(missing, a.src.trim());
      return whole;
    }
    const type = a.type ? ` type="${a.type.replace(/"/g, '')}"` : '';
    return `<script${type}>${inScript(files[path])}</script>`;
  });

  // <link rel="stylesheet" href="style.css"> becomes a <style>.
  html = html.replace(/<link\b([^>]*)>/gi, (whole, rawAttrs: string) => {
    const a = attributes(rawAttrs);
    if (!/\bstylesheet\b/i.test(a.rel ?? '') || !a.href) return whole;
    if (EXTERNAL.test(a.href.trim())) {
      if (!/^data:/i.test(a.href.trim())) addUnique(blocked, a.href.trim());
      return whole;
    }
    const path = resolve(entry, a.href, files);
    if (path === null) {
      addUnique(missing, a.href.trim());
      return whole;
    }
    const media = a.media ? ` media="${a.media.replace(/"/g, '')}"` : '';
    return `<style${media}>${inStyle(files[path])}</style>`;
  });

  // What is still pointing outward: images, frames, media, and url() in CSS.
  for (const m of html.matchAll(/\b(?:src|poster|data)\s*=\s*["']?\s*((?:https?:)?\/\/[^\s"'>]+)/gi)) addUnique(blocked, m[1]);
  for (const m of html.matchAll(/url\(\s*["']?\s*((?:https?:)?\/\/[^)"'\s]+)/gi)) addUnique(blocked, m[1]);

  // The policy and the shim come first, so they are in force before any of the page's own code.
  const doc = `<!doctype html><meta http-equiv="Content-Security-Policy" content="${PREVIEW_CSP}"><script>${PREVIEW_SHIM}</script>${html}`;
  if (doc.length > PREVIEW_MAX_CHARS) return { ok: false, reason: 'too-large' };
  return { ok: true, entry, doc, blocked, missing };
}
