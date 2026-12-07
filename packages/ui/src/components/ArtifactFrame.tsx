import { useMemo } from 'react';
import { PREVIEW_SANDBOX } from './WebPreview';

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

/** The page with the CSP as the very first thing in it. A meta policy only
 *  governs what comes after it, so it goes straight after `<head>` (or
 *  `<html>`, or the doctype) and before anything the model wrote. Existing
 *  `<base>` tags are dropped: a base could point relative URLs anywhere, and
 *  `base-uri 'none'` only stops a base the CSP can see being SET. */
export function withArtifactCsp(html: string): string {
  const source = html.replace(/<base\b[^>]*>/gi, '');
  const head = /<head\b[^>]*>/i.exec(source);
  if (head) return source.slice(0, head.index + head[0].length) + META + source.slice(head.index + head[0].length);
  const root = /<html\b[^>]*>/i.exec(source);
  if (root) return source.slice(0, root.index + root[0].length) + `<head>${META}</head>` + source.slice(root.index + root[0].length);
  const doctype = /^\s*<!doctype[^>]*>/i.exec(source);
  if (doctype) return doctype[0] + `<head>${META}</head>` + source.slice(doctype[0].length);
  return `<head>${META}</head>` + source;
}

/** An SVG as an image URL. Shown through <img>, a browser runs no script in it
 *  and fetches nothing it references, which is safer than sanitising markup
 *  and then injecting it into the page. */
export function svgDataUrl(svg: string): string {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

export function ArtifactFrame({ html, title, className }: { html: string; title: string; className?: string }) {
  const doc = useMemo(() => withArtifactCsp(html), [html]);
  return (
    <iframe
      title={title}
      srcDoc={doc}
      sandbox={PREVIEW_SANDBOX}
      referrerPolicy="no-referrer"
      className={className}
      // A white page, as in a browser: a page that sets no background must
      // not inherit the app's dark theme and turn its own black text invisible.
      style={{ width: '100%', flex: 1, minHeight: 320, border: 0, background: '#fff' }}
    />
  );
}
