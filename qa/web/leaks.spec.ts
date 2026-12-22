import { readFileSync } from 'node:fs';
import { createServer as http, type Server } from 'node:http';
import { createRequire } from 'node:module';
import { type AddressInfo, createServer as tcp, type Server as Tcp } from 'node:net';
import { fileURLToPath } from 'node:url';
import { type Browser, expect, type Page, test } from '@playwright/test';

/* An artifact is written by a model, which may be repeating what a web page told it to. This runs one the way the app
 * does (the real withArtifactCsp, inside a page with the app's own frame-src) and listens for anything that arrives:
 * every host name leads to a listener here. */

const at = (p: string) => fileURLToPath(new URL(`../../${p}`, import.meta.url));
const esbuild = createRequire(at('frontend/package.json'))('esbuild') as typeof import('esbuild');
let build: { withArtifactCsp: (html: string, libs?: string) => string; ARTIFACT_SANDBOX: string; artifactLibScripts: (l: string[]) => Promise<string>; neededArtifactLibs: (h: string) => string[]; setArtifactLibrarySource: (f: (l: string) => Promise<string>) => void };
let trap: Tcp, holder: Server, H = '', HS = '', home = '';
let seen: string[] = [];

test.beforeAll(async () => {
  const out = await esbuild.build({
    stdin: { contents: "export * from './components/ArtifactFrame'; export * from './components/artifactLibs'", resolveDir: at('packages/ui/src'), loader: 'ts' },
    bundle: true, write: false, format: 'cjs', platform: 'node', nodePaths: [at('packages/ui/node_modules'), at('frontend/node_modules')], logLevel: 'error',
  });
  const m = { exports: {} as typeof build };
  new Function('module', 'exports', 'require', out.outputFiles[0]!.text)(m, m.exports, createRequire(at('frontend/package.json')));
  build = m.exports;
  trap = tcp((s) => { seen.push('connect'); s.on('data', (d) => seen.push(d.toString('latin1').split('\r\n')[0]!.replace(/[^\x20-\x7e]/g, '.'))); s.on('error', () => {}); });
  await new Promise<void>((r) => trap.listen(0, '127.0.0.1', r));
  const port = (trap.address() as AddressInfo).port;
  H = `http://leak-secret.test:${port}`; HS = `https://leak-secret.test:${port}`;
  const policy = /http-equiv="Content-Security-Policy"\s+content="([^"]+)"/.exec(readFileSync(at('frontend/index.html'), 'utf8'))![1];
  holder = http((_, r) => r.setHeader('content-type', 'text/html').end(`<!doctype html><meta http-equiv="Content-Security-Policy" content="${policy}"><iframe id="f" sandbox="${build.ARTIFACT_SANDBOX}" style="width:600px;height:400px"></iframe>`));
  await new Promise<void>((r) => holder.listen(0, '127.0.0.1', r));
  home = `http://127.0.0.1:${(holder.address() as AddressInfo).port}/`;
});
test.afterAll(() => { trap.close(); holder.close(); });

const open = async (page: Page, doc: string) => {
  await page.goto(home);
  await page.evaluate((d) => { (document.getElementById('f') as HTMLIFrameElement).srcdoc = d; }, doc);
};

// '<LINK' stands for the tag in two strings, so that withArtifactCsp's own replacing can't help with what a script writes.
const js = (code: string) => `<p>x</p><script>try{${code.replace(/<LINK/g, "<l'+'ink")}}catch(e){}</script>`;
const add = (make: string, to: string) => `${make};l.rel='prerender';l.href='${to}';document.head.appendChild(l)`;
const link = (rel: string, extra = '') => `<link rel="${rel}" href="${H}/${rel}" ${extra}>`;
const XH = 'http://www.w3.org/1999/xhtml';

/** Ways out that work in Chromium when NO_LINKS is taken away. */
const prerender = (): Record<string, string> => ({
  tag: link('prerender'), spelled: `<link rel="pre&#114;ender" href="${H}/a">`, capitals: `<LINK/rel=PreRender href="${H}/a">`, lines: `<link\nrel=prerender href="${H}/a">`,
  made: js(add(`var l=document.createElement('link')`, `${H}/a`)),
  busy: js(add(`var l=document.createElement('link')`, `${H}/a`) + ';var t=Date.now();while(Date.now()-t<600);'),
  namespace: js(add(`var l=document.createElementNS('${XH}','x:link')`, `${H}/a`)),
  custom: js(add(`class X extends HTMLLinkElement{};customElements.define('x-l',X,{extends:'link'});var l=new X()`, `${H}/a`)),
  innerHTML: js(`document.body.innerHTML='<LINK rel=prerender href="${H}/a">'`),
  template: `<template id=t><link rel=prerender href="${H}/a"></template>${js(`document.head.appendChild(document.getElementById('t').content.cloneNode(true))`)}`,
  inTemplate: js(`var t=document.createElement('template');t.innerHTML='<div></div>';t.content.firstChild.innerHTML='<LINK rel=prerender href="${H}/a">';document.head.appendChild(t.content.firstChild)`),
  otherDocument: js(`var d=document.implementation.createHTMLDocument('');d.body.innerHTML='<LINK rel=prerender href="${H}/a">';document.head.appendChild(d.body.firstChild)`),
  range: js(`document.head.appendChild(document.createRange().createContextualFragment('<LINK rel=prerender href="${H}/a">'))`),
  written: js(`document.write('<LINK rel=prerender href="${H}/a">')`),
  inPieces: js(`document.write('<div></');document.write('l');document.write('ink><l');document.writeln('i','n','k');document.write('rel=prerender href="${H}/a">')`),
  piecesInSource: `<script>document.write('<l')</script>ink rel=prerender href="${H}/a">`,
  xml: js(`var d=new DOMParser().parseFromString('<x:link xmlns:x="${XH}" rel="prerender" href="${H}/a"/>','text/xml');document.head.appendChild(d.documentElement)`),
  xmlEntity: js(`var d=new DOMParser().parseFromString('<!DOCTYPE a [<!ENTITY e "&#60;x:link xmlns:x=\\'${XH}\\' rel=\\'prerender\\' href=\\'${H}/a\\'/>">]><a>&e;</a>','text/xml');document.head.appendChild(d.documentElement.firstChild)`),
  xmlTemplate: js(`var d=new DOMParser().parseFromString('<a xmlns="${XH}"><template><b><template><link rel="prerender" href="${H}/a"/></template></b></template></a>','application/xhtml+xml');document.head.appendChild(d.querySelector('template').content.querySelector('template').content.firstChild)`),
  // The built-ins the guard might lean on, swapped by the page.
  swappedStrings: js(`String.prototype.indexOf=()=>-1;String.prototype.slice=()=>'';Reflect.apply=()=>null;document.body.innerHTML='<LINK rel=prerender href="${H}/a">'`),
  swappedRegExp: js(`RegExp.prototype[Symbol.replace]=function(s){return s};RegExp.prototype.exec=()=>null;document.body.innerHTML='<LINK rel=prerender href="${H}/a">'`),
  swappedList: js(`Object.defineProperty(Array.prototype,'0',{set(){},configurable:true});var d=new DOMParser().parseFromString('<x:link xmlns:x="${XH}" rel="prerender" href="${H}/a"/>','text/xml');document.head.appendChild(d.documentElement)`),
  swappedEnd: js(`Object.prototype['1']='/';document.write('<');document.write('link rel=prerender href="${H}/a">')`),
});

/** Everything else a page might try. */
const others = (): Record<string, string> => ({
  ...Object.fromEntries(['preconnect', 'dns-prefetch', 'prefetch', 'modulepreload', 'icon', 'manifest', 'stylesheet', 'next', 'compression-dictionary'].map((r) => [r, link(r)])),
  preload: link('preload', 'as=image'), preconnectTls: `<link rel=preconnect href="${HS}" crossorigin>`,
  speculation: `<script type="speculationrules">{"prefetch":[{"source":"list","urls":["${H}/s"],"eagerness":"immediate"}],"prerender":[{"source":"list","urls":["${H}/s"],"eagerness":"immediate"}]}</script>`,
  fetch: js(`fetch('${H}/f',{mode:'no-cors',keepalive:true,method:'POST',body:'x'})`), later: js(`fetchLater('${H}/f',{activateAfter:0})`), beacon: js(`navigator.sendBeacon('${H}/b','x')`),
  socket: js(`new WebSocket('${H.replace('http', 'ws')}')`), transport: js(`new WebTransport('${HS}')`), events: js(`new EventSource('${H}')`),
  img: `<img src="${H}/i" attributionsrc="${H}/at">`, video: `<video src="${H}/v" poster="${H}/p" autoplay></video>`,
  css: `<style>@import "${H}/c";@font-face{font-family:x;src:url(${H}/f)}*{font-family:x;background:url(${H}/bg)}</style>x`,
  svg: `<svg><image href="${H}/i"/><use href="${H}/u#x"/><filter id=a><feImage href="${H}/fe"/></filter><rect filter="url(#a)" width=9 height=9 /></svg>`,
  open: js(`open('${H}/o')`), top: js(`top.location='${H}/t'`), ping: `<a id=q href="#x" ping="${H}/ping">x</a>${js(`document.getElementById('q').click()`)}`,
  worker: js(`new Worker(URL.createObjectURL(new Blob(["fetch('${H}/w',{mode:'no-cors'})"])))`), import: js(`import('${H}/m.js')`),
  webrtc: js(`var p=new RTCPeerConnection({iceServers:[{urls:'turn:127.0.0.1:${H.split(':')[2]}?transport=tcp',username:'s',credential:'x'}]});p.createDataChannel('a');p.createOffer().then(o=>p.setLocalDescription(o))`),
  report: `<meta http-equiv="Content-Security-Policy" content="img-src 'none'; report-uri ${H}/r"><img src="data:,x">`,
});

/** Stopped before anything is sent, but the browser may have opened the connection already (ArtifactFrame.tsx). */
const going = (): Record<string, string> => ({
  location: js(`location.href='${H}/n'`), refresh: `<meta http-equiv=refresh content="0;url=${H}/r">`, link: `<a id=q href="${H}/a">x</a>${js(`document.getElementById('q').click()`)}`,
  form: `<form id=q action="${H}/f" method=post><input name=a value=1></form>${js(`document.getElementById('q').submit()`)}`,
});

/** What arrived for each. A browser prerenders once a session, so each page gets a session of its own. */
const heard = async (browser: Browser, pages: Record<string, string>, doc = (h: string) => build.withArtifactCsp(h)) => {
  const got: Record<string, string[]> = {};
  for (const [name, html] of Object.entries(pages)) {
    seen = [];
    const session = await browser.newContext();
    const page = await session.newPage();
    await open(page, doc(html));
    await page.waitForTimeout(700);
    await session.close();
    if (seen.length) got[name] = seen;
  }
  return got;
};

test('nothing a page does sends anything out', async ({ browser }) => {
  expect(await heard(browser, { ...prerender(), ...others() })).toEqual({});
});

test('a page that goes elsewhere is stopped before it sends a word', async ({ browser }) => {
  for (const [name, got] of Object.entries(await heard(browser, going()))) expect(got.filter((x) => x !== 'connect'), name).toEqual([]);
});

test('the prerender pages do get out with the guard taken away, so the test above means something', async ({ browser }) => {
  const bare = (h: string) => build.withArtifactCsp(h).replace(/<script>\(function\(\)\{var apply=Reflect\.apply,XH=[\s\S]*?<\/script>/, '').replace("; require-trusted-types-for 'script'; trusted-types default", '').replace(/<bgsound/g, '<link');
  expect(Object.keys(await heard(browser, prerender(), bare))).toEqual(Object.keys(prerender()));
});

/* The same policy must not break the pages people ask for. Each says "ok" in its title once it has worked. */
const FILES: Record<string, string> = {
  tailwind: '@tailwindcss/browser/dist/index.global.js', chart: 'chart.js/dist/chart.umd.min.js', d3: 'd3/dist/d3.min.js', react: 'react/umd/react.production.min.js',
  'react-dom': 'react-dom/umd/react-dom.production.min.js', babel: '@babel/standalone/babel.min.js',
};
const cdn = (u: string) => `<script src="https://cdn.jsdelivr.net/npm/${u}"></script>`;
const WORKING: Record<string, string> = {
  'React and JSX': `${cdn('react@18/umd/react.production.min.js')}${cdn('react-dom@18/umd/react-dom.production.min.js')}${cdn('@babel/standalone/babel.min.js')}<div id="root"></div>
<script type="text/babel">function A(){const [n,set]=React.useState(0);React.useEffect(()=>{if(n===1)document.title='ok'},[n]);return <><style>{'b{color:red}'}</style><button onClick={()=>set(1)} dangerouslySetInnerHTML={{__html:'<b>go</b>'}}/></>}
ReactDOM.createRoot(document.getElementById('root')).render(<A/>);setTimeout(()=>document.querySelector('button').click(),300)</script>`,
  'Chart.js': `${cdn('chart.js')}<canvas id="c"></canvas><script>new Chart(c,{type:'bar',data:{labels:['a'],datasets:[{data:[1]}]},options:{animation:{onComplete(){document.title='ok'}}}})</script>`,
  D3: `${cdn('d3@7/dist/d3.min.js')}<div id="d"></div><script>d3.select('#d').append('svg').selectAll('rect').data([1,2]).join('rect').attr('width',d=>d);d3.select('#d').append('p').html('<i>x</i>');if(d.querySelectorAll('rect').length===2&&d.querySelector('i'))document.title='ok'</script>`,
  Tailwind: `<script src="https://cdn.tailwindcss.com"></script><p id="p" class="text-red-500 hidden">x</p><script>setInterval(()=>{if(getComputedStyle(p).display==='none')document.title='ok'},100)</script>`,
  'plain scripts': `<div id="d"></div><script>d.innerHTML='<ul><li onclick="window.hit=1">a</li></ul>';d.firstChild.firstChild.click();d.insertAdjacentHTML('beforeend','<svg><circle r="1"/></svg>');
var s=document.createElement('script');s.textContent='window.ran=1';document.body.append(s);var f=new Function('return 7')(),g=eval('1+1'),w=document.createElement('p');w.setAttribute('onclick','window.att=1');w.click();
document.write('<em>1 < 2</em><b>w</b>');setTimeout("window.str=1",10);
setTimeout(()=>{if(hit&&ran&&att&&str&&f===7&&g===2&&d.querySelector('circle')&&document.querySelector('em').textContent==='1 < 2')document.title='ok'},100)</script>`,
  'a feed from a file': `<script>var d=new DOMParser().parseFromString(['<rss><item><title>t</title><','>https://a.test/1</','></item></rss>'].join('link'),'text/xml'),h=new DOMParser().parseFromString('<p>1</p>','text/html');if(d.querySelector('item link').textContent==='https://a.test/1'&&h.body.firstChild.textContent==='1')document.title='ok'</script>`,
  'waiting for a stylesheet': `<script>var l=document.createElement('link');l.rel='stylesheet';l.href='https://fonts.test/x.css';l.onload=l.onerror=()=>{document.title='ok'};document.head.append(l)</script>`,
  'a custom element': `<x-a></x-a><script>customElements.define('x-a',class extends HTMLElement{connectedCallback(){this.attachShadow({mode:'open'}).innerHTML='<style>p{color:red}</style><p>hi</p>';if(this.shadowRoot.querySelector('p'))document.title='ok'}});customElements.define('x-b',class extends HTMLButtonElement{},{extends:'button'})</script>`,
};
for (const [name, html] of Object.entries(WORKING)) {
  test(`still works: ${name}`, async ({ page }) => {
    const said: string[] = [];
    page.on('pageerror', (e) => said.push(e.message));
    page.on('console', (m) => m.type() === 'error' && said.push(m.text()));
    build.setArtifactLibrarySource(async (l) => readFileSync(at(`frontend/node_modules/${FILES[l]}`), 'utf8'));
    await open(page, build.withArtifactCsp(html, await build.artifactLibScripts(build.neededArtifactLibs(html))));
    const title = () => page.frames()[1]!.title();
    await expect.poll(title, { message: said.join('\n') || 'no error said' }).toBe('ok');
    expect(said).toEqual([]);
  });
}
