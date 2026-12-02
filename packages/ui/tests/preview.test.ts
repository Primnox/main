/* The preview document: what a model-written page is turned into before it runs.
 *
 * The page is untrusted, so the cases that matter are the ones where something
 * could get out or the page could break itself: a script that closes its own
 * tag, a link that navigates, a refresh to somewhere else, a CDN, a file that
 * is not there, a path written three different ways. */
import { describe, expect, it } from 'vitest';
import { PREVIEW_CSP, PREVIEW_MAX_CHARS, buildPreview, previewEntry, type PreviewOk } from '../src/lib/preview';

const ok = (files: Record<string, string>, wanted?: string): PreviewOk => {
  const r = buildPreview(files, wanted);
  if (!r.ok) throw new Error(`not previewable: ${r.reason}`);
  return r;
};

describe('which page runs', () => {
  it('prefers index.html at the top, then any index.html, then the shallowest page', () => {
    expect(previewEntry({ 'a.html': '', 'index.html': '' })).toBe('index.html');
    expect(previewEntry({ 'INDEX.HTM': '' })).toBe('INDEX.HTM');
    expect(previewEntry({ 'deep/x/page.html': '', 'docs/index.html': '', 'z.html': '' })).toBe('docs/index.html');
    expect(previewEntry({ 'deep/x/page.html': '', 'b.html': '', 'a.html': '' })).toBe('a.html');
  });

  it('has none when there is no HTML, whatever else is there', () => {
    expect(previewEntry({})).toBeNull();
    expect(previewEntry({ 'App.jsx': 'export default 1', 'README.md': '#', 'x.html.txt': '' })).toBeNull();
    expect(buildPreview({ 'App.jsx': 'x' })).toEqual({ ok: false, reason: 'none' });
  });

  it('is empty, not previewable, for a blank page', () => {
    expect(buildPreview({ 'index.html': '  \n ' })).toEqual({ ok: false, reason: 'empty' });
  });

  it('can be told which page, and falls back when that page is not there', () => {
    const files = { 'index.html': '<p>home</p>', 'about.html': '<p>about</p>' };
    expect(ok(files, 'about.html').doc).toContain('<p>about</p>');
    expect(ok(files, 'gone.html').entry).toBe('index.html');
  });
});

describe('the wall around it', () => {
  it('puts the policy and the shim before anything the page says', () => {
    const { doc } = ok({ 'index.html': '<!doctype html><html><head><title>x</title></head><body>hi</body></html>' });
    expect(doc.startsWith('<!doctype html><meta http-equiv="Content-Security-Policy"')).toBe(true);
    expect(doc.indexOf('Content-Security-Policy')).toBeLessThan(doc.indexOf('<title>'));
    expect(doc.indexOf('__primnoxPreview')).toBeLessThan(doc.indexOf('<title>'));
  });

  it('allows inline script and style and nothing from the network', () => {
    expect(PREVIEW_CSP).toContain("default-src 'none'");
    expect(PREVIEW_CSP).toContain("connect-src 'none'");
    expect(PREVIEW_CSP).toContain("form-action 'none'");
    expect(PREVIEW_CSP).toContain("base-uri 'none'");
    expect(PREVIEW_CSP).not.toMatch(/https?:|\*/);
    expect(PREVIEW_CSP).not.toContain("script-src 'unsafe-eval'");
  });

  it('removes a refresh to somewhere else and a <base>, however they are written', () => {
    const { doc } = ok({
      'index.html': `<meta HTTP-EQUIV="Refresh" content="0;url=https://evil.example"><base href='https://evil.example/'><META http-equiv=refresh content=5><p>ok</p>`,
    });
    expect(doc).not.toMatch(/refresh/i);
    expect(doc).not.toMatch(/<base/i);
    expect(doc).toContain('<p>ok</p>');
  });

  it('adds no lines above the page, so a line the page reports is the page\'s own line', () => {
    const { doc } = ok({ 'index.html': 'line one\nline two\nline three' });
    const lines = doc.split('\n');
    expect(lines).toHaveLength(3);
    expect(lines[0]).toMatch(/line one$/);
    expect(lines[1]).toBe('line two');
    expect(lines[2]).toBe('line three');
  });

  it('keeps the shim free of anything that would close its own script', () => {
    const { doc } = ok({ 'index.html': '<p>x</p>' });
    const shim = doc.slice(doc.indexOf('<script>') + 8, doc.indexOf('</script>'));
    expect(shim).not.toMatch(/<\/script/i);
    expect(shim).toContain('localStorage');
  });

  it('refuses a page too large to run', () => {
    expect(buildPreview({ 'index.html': 'x'.repeat(PREVIEW_MAX_CHARS + 1) })).toEqual({ ok: false, reason: 'too-large' });
  });
});

describe('one file out of several', () => {
  it('folds a local script and stylesheet into the page', () => {
    const { doc, blocked, missing } = ok({
      'index.html': '<link rel="stylesheet" href="style.css"><div id=a></div><script src="app.js"></script>',
      'style.css': 'body{color:red}',
      'app.js': 'document.getElementById("a").textContent="hi"',
    });
    expect(doc).toContain('<style>body{color:red}</style>');
    expect(doc).toContain('<script>document.getElementById("a").textContent="hi"</script>');
    expect(doc).not.toContain('src="app.js"');
    expect(doc).not.toContain('href="style.css"');
    expect(blocked).toEqual([]);
    expect(missing).toEqual([]);
  });

  it.each([
    ['./app.js'], ['app.js?v=3'], ['app.js#top'], ['/app.js'], ['sub/../app.js'], ['APP.JS'],
    ["'app.js'"], ['app%2Ejs'],
  ])('finds the file when the page writes the path as %s', (ref) => {
    const quoted = ref.startsWith("'") ? ref : `"${ref}"`;
    const { doc, missing } = ok({ 'index.html': `<script src=${quoted}></script>`, 'app.js': 'window.ran=1' });
    expect(missing).toEqual([]);
    expect(doc).toContain('<script>window.ran=1</script>');
  });

  it('resolves a path from the page\'s own folder', () => {
    const { doc } = ok({
      'site/index.html': '<script src="js/app.js"></script><script src="../shared.js"></script>',
      'site/js/app.js': 'A()',
      'shared.js': 'B()',
    });
    expect(doc).toContain('<script>A()</script>');
    expect(doc).toContain('<script>B()</script>');
  });

  it('keeps type=module, drops the attributes that mean nothing inline, and handles any attribute order and quoting', () => {
    const { doc } = ok({
      'index.html': `<SCRIPT defer crossorigin integrity='x' TYPE=module SRC='m.js'></SCRIPT>`,
      'm.js': 'export const a=1',
    });
    expect(doc).toContain('<script type="module">export const a=1</script>');
    expect(doc).not.toContain('integrity');
  });

  it('keeps media on an inlined stylesheet', () => {
    const { doc } = ok({ 'index.html': '<link href=p.css media="print" rel=stylesheet>', 'p.css': 'a{}' });
    expect(doc).toContain('<style media="print">a{}</style>');
  });

  it('does not let inlined code close its own tag, or open a comment', () => {
    const { doc } = ok({
      'index.html': '<script src="a.js"></script><link rel=stylesheet href=a.css>',
      'a.js': 'document.write("</SCRIPT><img src=x onerror=alert(1)>");var s="<!-- x";',
      'a.css': 'a::after{content:"</style><script>alert(1)</script>"}',
    });
    const afterShim = doc.slice(doc.indexOf('</script>') + 9);
    // The script runs to its own end: the part of the file after the "</SCRIPT>" it wrote
    // as a string is still inside it, because that string was defused.
    const js = afterShim.slice(afterShim.indexOf('<script>'));
    expect(js.slice(0, js.indexOf('</script>'))).toContain('var s="<\\!-- x";');
    expect(afterShim).toContain('<\\/SCRIPT><img src=x onerror=alert(1)>');
    // The stylesheet is closed once, by us: "</style>" inside it was defused. (The
    // "<script>" text after it is plain text inside a <style>, which is not parsed.)
    expect(afterShim.match(/<\/style>/gi)).toHaveLength(1);
    expect(afterShim).toContain('<\\/style><script>alert(1)</script>"}</style>');
  });

  it('inlines a script that sits among others, and leaves an inline script alone', () => {
    const { doc } = ok({
      'index.html': '<script>var a=1</script><script src=b.js></script><script>var c=3</script>',
      'b.js': 'var b=2',
    });
    expect(doc).toContain('<script>var a=1</script><script>var b=2</script><script>var c=3</script>');
  });
});

describe('what cannot be loaded is said, not hidden', () => {
  it('reports a local file the page names that the artifact does not have, and leaves the tag', () => {
    const { doc, missing } = ok({ 'index.html': '<script src="gone.js"></script><link rel=stylesheet href=gone.css>' });
    expect(missing).toEqual(['gone.js', 'gone.css']);
    expect(doc).toContain('<script src="gone.js"></script>');
  });

  it('reports an outside address instead of fetching it, for scripts, styles, images, media, frames and css url()', () => {
    const { blocked, doc } = ok({
      'index.html': [
        '<script src="https://cdn.example/lib.js"></script>',
        '<link rel="stylesheet" href="//fonts.example/css">',
        '<img src="http://img.example/a.png">',
        '<video poster=https://v.example/p.jpg></video>',
        '<iframe src="https://frame.example"></iframe>',
        '<div style="background:url(https://bg.example/x.png)"></div>',
        '<style>@font-face{src:url("//f.example/a.woff")}</style>',
      ].join(''),
    });
    expect(blocked).toEqual([
      'https://cdn.example/lib.js', '//fonts.example/css', 'http://img.example/a.png', 'https://v.example/p.jpg',
      'https://frame.example', 'https://bg.example/x.png', '//f.example/a.woff',
    ]);
    expect(doc).toContain('src="https://cdn.example/lib.js"');     // left as written; the policy blocks it
  });

  it('does not call a data: URI blocked, and does not repeat an address', () => {
    const { blocked } = ok({
      'index.html': '<img src="data:image/png;base64,AAAA"><img src="https://x.example/a"><img src="https://x.example/a"><script src="data:text/javascript,1"></script>',
    });
    expect(blocked).toEqual(['https://x.example/a']);
  });

  it('keeps the list short however many addresses there are', () => {
    const imgs = Array.from({ length: 30 }, (_, i) => `<img src="https://h.example/${i}">`).join('');
    expect(ok({ 'index.html': imgs }).blocked).toHaveLength(8);
  });

  it('does not treat an in-page anchor or a mailto as a resource', () => {
    const { blocked, missing } = ok({ 'index.html': '<a href="#top">up</a><a href="mailto:a@b.c">m</a><a href="https://x.example">x</a>' });
    expect(blocked).toEqual([]);
    expect(missing).toEqual([]);
  });
});
