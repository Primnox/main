import { readFileSync } from 'node:fs';
import path from 'node:path';
import { JSDOM } from 'jsdom';
import { describe, expect, it } from 'vitest';
import { withArtifactCsp } from '@primnox/ui';

/* Ways a page got its data past the policy, each seen working in Chromium on 2026-12-22 with a
   listener on the other end. The parser here is the browsers' own algorithm (parse5), so where the
   policy ends up is what a browser would do with it. */

const parse = (html: string) => new JSDOM(html).window.document;
const csp = (d: Document) => d.querySelector('meta[http-equiv="Content-Security-Policy"]');

describe('the policy comes before anything the page brings', () => {
  const hostile: Record<string, string> = {
    'a <head> in a comment': '<!doctype html><!-- <head> --><html><body><script id="x">1</script>',
    'a <head> in a comment before the doctype': '<!-- <head> --><!doctype html><script id="x">1</script>',
    'a <head> in a script': '<!doctype html><script id="x">"<head>"</script><html><head></head>',
    'a <head> in an attribute': '<!doctype html><html data-a="<head>"><script id="x">1</script>',
    'a script before <head>': '<!doctype html><script id="x">1</script><html><head></head><body>',
    'a script before <html>': '<script id="x">1</script><html><head></head><body>',
    'a comment that ends early': '<!--> <script id="x">1</script> <!doctype html> --><head>',
    'an unfinished comment': '<!-- <!doctype html><head><script id="x">1</script>',
    'an unfinished title': '<title><head><script id="x">1</script>',
  };
  for (const [name, html] of Object.entries(hostile)) {
    it(name, () => {
      const d = parse(withArtifactCsp(html));
      const meta = csp(d);
      expect(meta).not.toBeNull();
      expect(d.head.firstElementChild).toBe(meta);
      const theirs = d.getElementById('x');
      if (theirs) expect(meta!.compareDocumentPosition(theirs) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    });
  }

  it('and the page is otherwise what it was', () => {
    const d = parse(withArtifactCsp(
      '\uFEFF<!-- hi -->\n<!DOCTYPE html>\n<html lang="fr" class="dark">\n<head><meta charset="utf-8"><title>T</title><style>p{color:red}</style></head>\n<body class="b"><p>x</p></body></html>',
    ));
    expect(d.compatMode).toBe('CSS1Compat');
    expect([d.documentElement.lang, d.documentElement.className, d.body.className, d.title]).toEqual(['fr', 'dark', 'b', 'T']);
    expect(d.head.querySelector('style')).not.toBeNull();
    expect(d.body.children).toHaveLength(1);
    expect(parse(withArtifactCsp('<p>no doctype</p>')).compatMode).toBe('BackCompat');
  });

  it('with saved data and libraries too', () => {
    const d = parse(withArtifactCsp('<!-- <head> --><script id="x">1</script>', '<script id="lib">1</script>', { a: '1' }));
    const order = [...d.querySelectorAll('meta,script')];
    expect(order[0]).toBe(csp(d));
    expect(order.indexOf(d.getElementById('lib')!)).toBeLessThan(order.indexOf(d.getElementById('x')!));
  });
});

/* The page run for real, with a stand-in for the WebRTC jsdom lacks. */
function run(html: string) {
  return new JSDOM(withArtifactCsp(html), {
    runScripts: 'dangerously',
    beforeParse(w) {
      Object.assign(w, { RTCPeerConnection: class {}, webkitRTCPeerConnection: class {} });
    },
  }).window;
}
const settle = () => new Promise((r) => setTimeout(r, 0));

describe('WebRTC, which no policy blocks', () => {
  it('is gone before the page’s first script', () => {
    const w = run('<script>window.seen=[typeof RTCPeerConnection,typeof webkitRTCPeerConnection]</script>');
    expect((w as unknown as { seen: string[] }).seen).toEqual(['undefined', 'undefined']);
  });

  it('and so are the frames that would bring a fresh one', async () => {
    const w = run('<p id="p">x</p><iframe srcdoc="<script>1</script>"></iframe>');
    await settle();
    const d = w.document;
    expect(d.querySelectorAll('iframe')).toHaveLength(0);
    // Made later, deep in something else, and with the page's own versions of what does the removing.
    w.eval(`Element.prototype.remove=function(){};Reflect.apply=function(){};MutationObserver.prototype.observe=function(){};
      var f=document.createElement('iframe');f.src='javascript:1';var d=document.createElement('div');d.append(f);document.body.append(d);
      window.root=document.getElementById('p').attachShadow({mode:'closed'});root.append(document.createElement('iframe'))`);
    await settle();
    expect(d.querySelectorAll('iframe')).toHaveLength(0);
    expect((w as unknown as { root: ShadowRoot }).root.querySelectorAll('iframe')).toHaveLength(0);
    expect(d.getElementById('p')).not.toBeNull();
  });

  it('and a shadow tree can’t be made where nothing watches', () => {
    expect(withArtifactCsp('<div><template ShadowRootMode="closed"><iframe></iframe></template></div>')).not.toMatch(/shadowrootmode/i);
    // A script's own use of shadow roots is left as it was.
    expect(withArtifactCsp('<script>this.shadowRoot.append(x)</script>')).toContain('this.shadowRoot.append(x)');
  });
});

describe('where a frame may go', () => {
  /* `location.href = 'https://…?' + data` is stopped by the page that holds the frame, or by nothing. */
  it('is this computer, and never a page made from a blob: or data:', () => {
    const html = readFileSync(path.resolve(__dirname, '../index.html'), 'utf8');
    const policy = parse(html).querySelector('meta[http-equiv="Content-Security-Policy"]')!.getAttribute('content')!;
    expect(policy).toBe("frame-src 'self' http://127.0.0.1:* http://localhost:*");
  });
});
