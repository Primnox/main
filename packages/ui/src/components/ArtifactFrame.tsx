import { useEffect, useMemo, useRef } from 'react';
import { PREVIEW_SANDBOX } from './WebPreview';
import { stripArtifactLibTags, useArtifactLibScripts } from './artifactLibs';

/* A model-written page, run with no way out.
 *
 * WebPreview shows a file Primnox already serves, from a URL, and leaves what
 * the page may DO to the browser. An artifact is stronger medicine: it is
 * written by a model, may be edited by the user's next sentence, and is meant
 * to work offline. So it is handed to the frame as srcDoc with a
 * Content-Security-Policy of its own, which means three independent locks:
 *
 *   1. sandbox="allow-scripts" and never allow-same-origin (see PREVIEW_SANDBOX):
 *      the page is an opaque origin, with no cookies, storage or parent DOM.
 *   2. The CSP below: no request of any kind leaves the frame. connect-src and
 *      every other fetch directive that could carry data out is 'none', so
 *      fetch, XHR, WebSocket, beacons, remote images, fonts, stylesheets,
 *      scripts, iframes and form posts all fail. Only data: and blob: URLs,
 *      and the page's own inline code, work. That is also what makes the
 *      artifact behave the same with the network unplugged.
 *   3. No allow-popups, allow-top-navigation, allow-forms or allow-modals, so
 *      the page cannot open a window, take over the tab or submit anywhere.
 */
export const ARTIFACT_CSP = [
  "default-src 'none'",
  "script-src 'unsafe-inline' 'unsafe-eval'",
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

const META = `<meta http-equiv="Content-Security-Policy" content="${ARTIFACT_CSP}">`;

/* An opaque origin has no storage, and merely touching `localStorage` throws.
 * Models save to it constantly, so the first line that did took the whole script
 * down and the page's buttons did nothing. Give it one that lasts as long as the
 * page: nothing reaches the app's own storage. */
const STORAGE_SHIM = `<script>['localStorage','sessionStorage'].forEach(function(n){try{window[n].length;return}catch(e){}
var m=new Map(),s={getItem:function(k){k=String(k);return m.has(k)?m.get(k):null},setItem:function(k,v){m.set(String(k),String(v))},
removeItem:function(k){m.delete(String(k))},clear:function(){m.clear()},key:function(i){var a=Array.from(m.keys());return i<a.length?a[i]:null},
get length(){return m.size}};Object.defineProperty(window,n,{value:s,configurable:true})});</script>`;
/* Downloads. The sandbox has no allow-downloads (a page must not drop files on
 * the person's disk by itself), so a page's own "Download CSV" or "Save image"
 * did nothing at all. This hands the file to the app instead, which saves it
 * and says so. Only right after the person clicked or typed in the page
 * (navigator.userActivation), so nothing downloads on its own. Covers both
 * ways pages do it: an <a download> clicked, or one made and .click()ed in a
 * script, with a blob: URL (made here, so its Blob is remembered) or a data: URL. */
const DOWNLOAD_SHIM = `<script>(function(){var blobs=new Map(),make=URL.createObjectURL;
URL.createObjectURL=function(o){var u=make.call(URL,o);if(o instanceof Blob)blobs.set(u,o);return u};
function active(){return !navigator.userActivation||navigator.userActivation.isActive}
function named(a){var n=a.getAttribute('download')||'';if(!n){try{n=decodeURIComponent((a.href.split('/').pop()||'').split('?')[0])}catch(e){}}return n||'download'}
function fromData(h){var i=h.indexOf(','),meta=h.slice(5,i),body=h.slice(i+1),bytes;
if(/;base64/i.test(meta)){var bin=atob(body);bytes=new Uint8Array(bin.length);for(var j=0;j<bin.length;j++)bytes[j]=bin.charCodeAt(j)}
else bytes=new TextEncoder().encode(decodeURIComponent(body));return new Blob([bytes],{type:meta.split(';')[0]||'application/octet-stream'})}
function send(a){if(!active())return false;var h=a.href||'',b=blobs.get(h);
try{if(!b&&/^data:/i.test(h))b=fromData(h)}catch(e){return false}
if(!b)return false;parent.postMessage({pnxDownload:b,name:named(a)},'*');return true}
document.addEventListener('click',function(e){var a=e.target&&e.target.closest&&e.target.closest('a[download]');if(a&&send(a))e.preventDefault()},true);
var click=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){if(this.hasAttribute('download')&&send(this))return;return click.call(this)};
})();</script>`;

/* Saved data. localStorage in a page the app can keep: `stored` is what the
 * page saved last time, put back before any of its code runs, and every change
 * is posted to the app to keep (ArtifactFrame's `storage`). Installed before
 * STORAGE_SHIM, which then leaves localStorage alone; sessionStorage stays
 * in-memory, as its name says. */
function persistentShim(stored: Record<string, string>): string {
  const json = JSON.stringify(stored).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
  return `<script>(function(){var m=new Map(Object.entries(${json}));
function tell(){parent.postMessage({pnxStorage:Object.fromEntries(m)},'*')}
var s={getItem:function(k){k=String(k);return m.has(k)?m.get(k):null},
setItem:function(k,v){m.set(String(k),String(v));tell()},removeItem:function(k){if(m.delete(String(k)))tell()},
clear:function(){if(m.size){m.clear();tell()}},key:function(i){var a=Array.from(m.keys());return i<a.length?a[i]:null},
get length(){return m.size}};Object.defineProperty(window,'localStorage',{value:s,configurable:true})})();</script>`;
}

/* A way back out by keyboard. Focus inside the page stays there: the app's own
 * Escape never sees the key, so a keyboard user was trapped (the report lists
 * this as a known limitation of Claude's older artifacts). On window, after the
 * page's own handlers: a page that uses Escape itself (closing its own dialog)
 * calls preventDefault, and the app leaves it alone. */
const ESCAPE_SHIM = `<script>window.addEventListener('keydown',function(e){if(e.key==='Escape'&&!e.defaultPrevented)parent.postMessage({pnxEscape:true},'*')});</script>`;
const MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024;
const FIRST = META + STORAGE_SHIM + DOWNLOAD_SHIM + ESCAPE_SHIM;

/* `allow-forms` on top of the preview sandbox. Without it the browser never
 * fires `submit`, so every "type and press Add" page was dead. Nothing can be
 * sent anywhere: the policy above says form-action 'none'. */
const ARTIFACT_SANDBOX = `${PREVIEW_SANDBOX} allow-forms`;

/** The page with the CSP as the very first thing in it. A meta policy only
 *  governs what comes after it, so it goes straight after `<head>` (or
 *  `<html>`, or the doctype) and before anything the model wrote. Existing
 *  `<base>` tags are dropped: a base could point relative URLs anywhere, and
 *  `base-uri 'none'` only stops a base the CSP can see being SET.
 *
 *  `libs` is the inline text of the bundled libraries the page asked for (see
 *  artifactLibs). It goes right after the policy and the storage shim, so it
 *  is still governed by the CSP and is ready before the page's own scripts. The
 *  CDN tags it replaces are removed from the page. */
export function withArtifactCsp(html: string, libs = '', stored?: Record<string, string> | null): string {
  const source = stripArtifactLibTags(html.replace(/<base\b[^>]*>/gi, ''));
  const first = (stored ? META + persistentShim(stored) + STORAGE_SHIM + DOWNLOAD_SHIM + ESCAPE_SHIM : FIRST) + libs;
  const head = /<head\b[^>]*>/i.exec(source);
  if (head) return source.slice(0, head.index + head[0].length) + first + source.slice(head.index + head[0].length);
  const root = /<html\b[^>]*>/i.exec(source);
  if (root) return source.slice(0, root.index + root[0].length) + `<head>${first}</head>` + source.slice(root.index + root[0].length);
  const doctype = /^\s*<!doctype[^>]*>/i.exec(source);
  if (doctype) return doctype[0] + `<head>${first}</head>` + source.slice(doctype[0].length);
  return `<head>${first}</head>` + source;
}

/** An SVG as an image URL. Shown through <img>, a browser runs no script in it
 *  and fetches nothing it references, which is safer than sanitising markup
 *  and then injecting it into the page. */
export function svgDataUrl(svg: string): string {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

/* Reports the page's own runtime errors to the app, so the panel can say what
 * broke and offer to fix it. It is the first script in the page, so it is
 * listening before the model's code runs. It only posts to the parent window,
 * which stays inside the machine: the CSP still blocks every request. */
const ERROR_PROBE = `<script>(function(){var n=0;function s(m){if(n++<5)try{parent.postMessage({pnxArtifactError:String(m).slice(0,600)},'*')}catch(e){}}
addEventListener('error',function(e){s(e.message+(e.lineno?' (line '+e.lineno+')':''))});
addEventListener('unhandledrejection',function(e){var r=e.reason;s('Unhandled promise rejection: '+(r&&r.message||r))});})();</script>`;

/** withArtifactCsp, plus the error probe straight after the policy. */
export function withErrorProbe(doc: string): string {
  const at = doc.indexOf(META);
  return at < 0 ? doc : doc.slice(0, at + META.length) + ERROR_PROBE + doc.slice(at + META.length);
}

/* Point and ask: while the app says so, the page outlines whatever is under
 * the pointer and a click reports that element instead of doing what it would
 * normally do. It only answers its own parent and only describes the element
 * (tag, a little text, a short path and the opening of its HTML), so nothing in
 * the page is changed and nothing leaves the machine. */
const PICKER = `<script>(function(){var on=false,last=null,old='';
function clear(){if(last){last.style.outline=old;last=null}}
function path(el){var p=[];while(el&&el.nodeType===1&&p.length<4){var s=el.tagName.toLowerCase();if(el.id){p.unshift(s+'#'+el.id);break}var c=(el.getAttribute('class')||'').trim().split(/\\s+/)[0];if(c)s+='.'+c;p.unshift(s);el=el.parentElement}return p.join(' > ')}
addEventListener('message',function(e){if(e.source!==parent)return;var d=e.data;if(d&&typeof d.pnxPick==='boolean'){on=d.pnxPick;if(!on)clear();document.documentElement.style.cursor=on?'crosshair':''}});
document.addEventListener('mouseover',function(e){if(!on)return;clear();last=e.target;if(last.style){old=last.style.outline;last.style.outline='2px solid #0f6cbd'}},true);
['mousedown','mouseup','submit','dblclick','contextmenu'].forEach(function(n){document.addEventListener(n,function(e){if(on){e.preventDefault();e.stopPropagation()}},true)});
document.addEventListener('click',function(e){if(!on)return;e.preventDefault();e.stopPropagation();var t=e.target;clear();
try{parent.postMessage({pnxPicked:{tag:t.tagName.toLowerCase(),text:String(t.innerText||t.alt||t.value||'').trim().slice(0,160),outer:t.outerHTML.slice(0,500),path:path(t)}},'*')}catch(x){}},true);
document.addEventListener('keydown',function(e){if(on&&e.key==='Escape'){on=false;clear();document.documentElement.style.cursor='';try{parent.postMessage({pnxPickCancel:true},'*')}catch(x){}}},true);
})();</script>`;

/** The picker straight after the policy (and the error probe, when there is one). */
export function withPicker(doc: string): string {
  const at = doc.indexOf(META);
  return at < 0 ? doc : doc.slice(0, at + META.length) + PICKER + doc.slice(at + META.length);
}

/* Tweaks: the app sends new text for the page's own numbered <style> blocks, and the page
 * changes without starting again. Only its own parent is heard, and only text goes into
 * styles that are there already (plus one of ours), under the same policy as the rest. */
const RESTYLE = `<script>addEventListener('message',function(e){if(e.source!==parent)return;var d=e.data&&e.data.pnxStyle;if(!d||!Array.isArray(d.texts))return;
d.texts.forEach(function(t,i){var s=document.querySelector('style[data-pnx-s="'+i+'"]');if(s&&typeof t==='string'&&s.textContent!==t)s.textContent=t});
var x=document.getElementById('pnx-live');if(!x){x=document.createElement('style');x.id='pnx-live';(document.head||document.documentElement).appendChild(x)}
x.textContent=String(d.extra||'')});</script>`;

/** The restyler straight after the policy. */
export function withRestyle(doc: string): string {
  const at = doc.indexOf(META);
  return at < 0 ? doc : doc.slice(0, at + META.length) + RESTYLE + doc.slice(at + META.length);
}

/** An element the person pointed at in a page. */
export interface PickedElement {
  tag: string;
  text: string;
  /** The opening of its HTML, enough to find it in the page's source. */
  outer: string;
  /** A short selector-like path, e.g. `main#app > section.hero > button`. */
  path: string;
}

/** The largest recording a page may hand over (about ten minutes at 1080p). */
export const MAX_VIDEO_BYTES = 600 * 1024 * 1024;
const SAVABLE = /^(video\/(mp4|webm)|audio\/(mp4|webm|ogg|wav|mpeg))$/;

export function ArtifactFrame({
  html,
  title,
  className,
  onRuntimeError,
  onSave,
  onDownload,
  storage,
  onEscape,
  restyle,
  picking = false,
  onPick,
  onPickCancel,
}: {
  html: string;
  title: string;
  className?: string;
  /** Called with each error the page throws while it runs. */
  onRuntimeError?: (message: string) => void;
  /** A page recorded itself (a motion-graphics piece's Save video, a music
   *  piece's Save audio): the file, for the app to save. The page cannot
   *  download anything itself. */
  onSave?: (file: Blob, name: string) => void;
  /** A file the page offered for download (its own Download button), for the
   *  app to save. Only sent right after the person used the page. */
  onDownload?: (file: Blob, name: string) => void;
  /** Keep the page's localStorage: `initial()` is read each time the page is
   *  (re)built, `onChange` gets every new state. Without it, storage lasts as
   *  long as the page. */
  storage?: { initial: () => Record<string, string>; onChange: (data: Record<string, string>) => void };
  /** New text for the page's `<style data-pnx-s>` blocks, and rules of our own after them.
   *  Applied while it runs; `null` when there is nothing to say, undefined for never. */
  restyle?: { texts: string[]; extra: string } | null;
  /** Escape pressed in the page and not used by it: give focus back. */
  onEscape?: () => void;
  /** Point-and-ask: while true, a click in the page picks an element. */
  picking?: boolean;
  onPick?: (el: PickedElement) => void;
  /** Escape inside the page while picking. */
  onPickCancel?: () => void;
}) {
  const libs = useArtifactLibScripts(html);
  const doc = useMemo(() => {
    // Wait for the libraries rather than run the page without them.
    if (libs === null) return '';
    let d = withArtifactCsp(html, libs, storage ? storage.initial() : null);
    if (onRuntimeError) d = withErrorProbe(d);
    if (onPick) d = withPicker(d);
    if (restyle !== undefined) d = withRestyle(d);
    return d;
    // `storage` is read, not watched: the page's own writes must not rebuild it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [html, libs, !!onRuntimeError, !!onPick, !!storage, restyle !== undefined]);
  const frame = useRef<HTMLIFrameElement>(null);
  const report = useRef(onRuntimeError);
  report.current = onRuntimeError;
  const save = useRef(onSave);
  save.current = onSave;
  const download = useRef(onDownload);
  download.current = onDownload;
  const keep = useRef(storage);
  keep.current = storage;
  const lastDownload = useRef(0);
  const escape = useRef(onEscape);
  escape.current = onEscape;
  const picked = useRef(onPick);
  picked.current = onPick;
  const cancelled = useRef(onPickCancel);
  cancelled.current = onPickCancel;
  const pickingRef = useRef(picking);
  pickingRef.current = picking;
  const tell = (on: boolean) => frame.current?.contentWindow?.postMessage({ pnxPick: on }, '*');
  const dress = () => { if (restyle) frame.current?.contentWindow?.postMessage({ pnxStyle: restyle }, '*'); };
  useEffect(dress, [restyle, doc]);
  // The page only listens once it has loaded, and again after each refresh.
  useEffect(() => { tell(picking); }, [picking, doc]);
  useEffect(() => {
    const onMessage = (e: MessageEvent) => {
      // Only this frame's page, and only the probe's message shape.
      if (e.source !== frame.current?.contentWindow) return;
      const data = e.data as { pnxArtifactError?: unknown; pnxVideo?: unknown; pnxAudio?: unknown; name?: unknown; pnxPicked?: unknown; pnxPickCancel?: unknown; pnxDownload?: unknown; pnxStorage?: unknown; pnxEscape?: unknown } | null;
      if (data?.pnxEscape === true && !pickingRef.current) escape.current?.();
      // A file the page offered: a sane size, at most one a second.
      const file = data?.pnxDownload;
      if (file instanceof Blob && file.size > 0 && file.size <= MAX_DOWNLOAD_BYTES && Date.now() - lastDownload.current > 1000) {
        lastDownload.current = Date.now();
        download.current?.(file, typeof data?.name === 'string' ? data.name.slice(0, 120) : 'download');
      }
      // The page's localStorage, whole: text keys and values only.
      const st = data?.pnxStorage;
      if (st && typeof st === 'object' && !Array.isArray(st)
          && Object.values(st as Record<string, unknown>).every((v) => typeof v === 'string')) {
        keep.current?.onChange(st as Record<string, string>);
      }
      const p = data?.pnxPicked as Partial<PickedElement> | undefined;
      if (p && typeof p.tag === 'string' && typeof p.path === 'string') {
        picked.current?.({
          tag: p.tag.slice(0, 20),
          text: typeof p.text === 'string' ? p.text.slice(0, 160) : '',
          outer: typeof p.outer === 'string' ? p.outer.slice(0, 500) : '',
          path: p.path.slice(0, 200),
        });
      }
      if (data?.pnxPickCancel === true) cancelled.current?.();
      const m = data?.pnxArtifactError;
      if (typeof m === 'string') report.current?.(m);
      // A recording it made of itself: a real video or audio file of sane
      // size, nothing else.
      const v = data?.pnxVideo ?? data?.pnxAudio;
      if (v instanceof Blob && SAVABLE.test(v.type) && v.size > 0 && v.size < MAX_VIDEO_BYTES) {
        save.current?.(v, typeof data?.name === 'string' ? data.name.slice(0, 80) : 'recording');
      }
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, []);
  return (
    <iframe
      ref={frame}
      title={title}
      srcDoc={doc}
      sandbox={ARTIFACT_SANDBOX}
      referrerPolicy="no-referrer"
      onLoad={() => { tell(picking); dress(); }}
      className={className}
      // A white page, as in a browser: a page that sets no background must
      // not inherit the app's dark theme and turn its own black text invisible.
      style={{ width: '100%', flex: 1, minHeight: 320, border: 0, background: '#fff' }}
    />
  );
}
