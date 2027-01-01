/* Web pages for web chats: an address comes in, a picture of the page and its words go out. Nothing is kept and nothing is logged of it.
 *
 * It runs by itself, away from Primnox's server, because what opens the pages (Blood Browser, https://github.com/context-dot-dev/blood-browser) says of itself
 * that nobody has audited it and that it is no sandbox. So here there is nothing to find: no database, no keys but the one below, no names. Whoever asks
 * brings a slip that Primnox's server signed for exactly this request (web/server/src/pages.ts); who they are isn't in it.
 *
 * One page is one process, started for it and ended with it, so nobody's page meets another's. The browser's own control port is never opened. */
import { createHash, createHmac, timingSafeEqual } from 'node:crypto';
import { spawn } from 'node:child_process';
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

export const WIDTH = 1280;
export const HEIGHT = 1600;
const PAGE_MS = 25_000;
const MOST_WORDS = 400_000;
const MOST_OUT = 12 * 1024 * 1024;
/** Page time that passes after loading, without anybody waiting for it: an intro is over by then. Without it a picture of primnox.tech was of its
 *  opening, two words on black (2027-01-01). The same on the PC: backend/primnox2/integrations/blood.py. */
export const ADVANCE_MS = 6000;
const ABOUT = '({title: document.title, url: location.href, height: Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0)})';

/** Whether Primnox's server allowed this very request, lately. `slip`: "<until, in seconds>.<hex>". */
export function allowed(key, slip, body, now = Date.now()) {
  const m = /^(\d{10})\.([0-9a-f]{64})$/.exec(slip ?? '');
  if (!m || Number(m[1]) * 1000 < now || Number(m[1]) * 1000 > now + 10 * 60_000) return false;
  const want = createHmac('sha256', key).update(`${m[1]}.${createHash('sha256').update(body).digest('hex')}`).digest();
  return timingSafeEqual(want, Buffer.from(m[2], 'hex'));
}

/** The address to open, or null. Names that lead into a private network are refused by the browser itself, for it is what looks them up. */
export function address(raw) {
  let u;
  try {
    u = new URL(String(raw));
  } catch {
    return null;
  }
  return /^https?:$/.test(u.protocol) && u.hostname.includes('.') && !u.username && !u.password && u.href.length <= 2000 ? u.href : null;
}

const WHY = [['blocked', 'private'], ['dns_failed', 'no_site'], ['tls_failed', 'certificate'], ['connect_failed', 'no_answer'], ['http_status', 'site_error'], ['too_large', 'too_large'], ['timeout', 'too_long']];
export const why = (code, said) => WHY.find(([sign]) => String(said).toLowerCase().includes(sign))?.[1] ?? (code === 5 || code === null ? 'too_long' : 'failed');

function run(program, args, cwd, signal) {
  return new Promise((done) => {
    // Its own small surroundings: the key isn't in them.
    const child = spawn(program, args, { cwd, signal, killSignal: 'SIGKILL', stdio: ['ignore', 'ignore', 'pipe'], env: { PATH: '/usr/bin:/bin', HOME: cwd, TMPDIR: cwd, BLOOD_BROWSER_NO_UPDATE_NOTIFIER: '1', ...(process.env.PAGES_PROXY ? { HTTPS_PROXY: process.env.PAGES_PROXY, HTTP_PROXY: process.env.PAGES_PROXY, SSL_CERT_FILE: process.env.SSL_CERT_FILE ?? '' } : {}) } });
    let said = '';
    child.stderr.on('data', (d) => (said = (said + d).slice(-4000)));
    child.on('error', () => undefined);
    child.on('close', (code) => done({ code, said }));
  });
}

export async function look(program, url, part, signal) {
  const dir = await mkdtemp(join(tmpdir(), 'page-'));
  try {
    await mkdir(join(dir, 'tmp'));
    await writeFile(join(dir, 'url.txt'), `${url}\n`);
    await writeFile(join(dir, 'about.js'), ABOUT);
    const args = ['render', '--urls-file', 'url.txt', '--outputs', 'markdown,screenshot,data', '--script', '@about.js', '--no-links', '--no-images', '--format', 'jpeg', '--quality', '82',
      '--viewport', `${WIDTH}x${HEIGHT}`, '--timeout', String(PAGE_MS), '--advance-ms', String(ADVANCE_MS), '--block-private-networks', '-o', 'page.json'];
    if (part > 1) {
      await writeFile(join(dir, 'scroll.json'), JSON.stringify([{ evaluate: `window.scrollTo(0, ${(part - 1) * HEIGHT})` }, { delay_ms: 400 }]));
      args.push('--actions', '@scroll.json');
    }
    const { code, said } = await run(program, args, dir, signal);
    if (code !== 0) return { ok: false, why: why(code, said) };
    const raw = await readFile(join(dir, 'page.json'));
    if (raw.length > MOST_OUT) return { ok: false, why: 'too_large' };
    const page = JSON.parse(raw.toString('utf8'));
    return {
      ok: true, title: String(page.data?.title ?? '').slice(0, 300), url: String(page.data?.url ?? url).slice(0, 2000), words: String(page.markdown ?? '').slice(0, MOST_WORDS),
      picture: String(page.screenshot?.base64 ?? ''), part, parts: Math.max(1, Math.ceil(Number(page.data?.height ?? 0) / HEIGHT)),
    };
  } catch {
    return { ok: false, why: 'failed' };
  } finally {
    await rm(dir, { recursive: true, force: true }).catch(() => undefined);
  }
}

/** So many at once, and so many waiting: a page takes some 150 MB and a second or two. */
export function turns(atOnce, waiting) {
  let busy = 0;
  const queue = [];
  return async (work) => {
    if (busy >= atOnce) {
      if (queue.length >= waiting) return null;
      await new Promise((go) => queue.push(go));
    } else busy++;
    try {
      return await work();
    } finally {
      const next = queue.shift();
      if (next) next();
      else busy--;
    }
  };
}

export function service({ key, origins, program, atOnce = 2 }) {
  if (!key || key.length < 32) throw new Error('PAGES_KEY is missing, or shorter than 32 characters.');
  const inTurn = turns(atOnce, 12);
  const used = new Map();
  return createServer(async (req, res) => {
    const origin = req.headers.origin;
    const headers = { 'content-type': 'application/json', 'cache-control': 'no-store', 'x-content-type-options': 'nosniff', vary: 'origin', ...(origin && origins.includes(origin) ? { 'access-control-allow-origin': origin, 'access-control-allow-headers': 'content-type, x-slip', 'access-control-max-age': '600' } : {}) };
    const say = (status, body) => void res.writeHead(status, headers).end(body === undefined ? undefined : JSON.stringify(body));
    if (req.method === 'GET' && req.url === '/health') return say(200, { ok: true });
    if (req.method === 'OPTIONS') return say(204);
    if (req.method !== 'POST' || req.url !== '/look') return say(404, { ok: false });
    const pieces = [];
    let size = 0;
    for await (const p of req) {
      size += p.length;
      if (size > 4000) return say(413, { ok: false });
      pieces.push(p);
    }
    const body = Buffer.concat(pieces);
    const slip = String(req.headers['x-slip'] ?? '');
    if (!allowed(key, slip, body)) return say(403, { ok: false });
    // A slip is for one look.
    const now = Date.now();
    for (const [s, until] of used) if (until < now) used.delete(s);
    if (used.has(slip)) return say(403, { ok: false });
    used.set(slip, Number(slip.slice(0, 10)) * 1000);
    let asked = null;
    try {
      asked = JSON.parse(body.toString('utf8'));
    } catch {
      /* said below */
    }
    const url = address(asked?.url);
    if (!url) return say(200, { ok: false, why: 'address' });
    const part = Math.min(40, Math.max(1, Math.trunc(Number(asked.part)) || 1));
    const gone = new AbortController();
    res.on('close', () => gone.abort());
    const late = setTimeout(() => gone.abort(), PAGE_MS + 35_000);
    const seen = await inTurn(() => look(program, url, part, gone.signal)).catch(() => ({ ok: false, why: 'failed' }));
    clearTimeout(late);
    if (!res.destroyed) say(200, seen ?? { ok: false, why: 'busy' });
  });
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const port = Number(process.env.PORT ?? 8080);
  service({ key: process.env.PAGES_KEY, origins: (process.env.PAGES_ORIGINS ?? '').split(',').map((o) => o.trim()).filter(Boolean), program: process.env.BLOOD_BROWSER ?? '/opt/blood-browser' })
    .listen(port, '0.0.0.0', () => console.log(`pages on ${port}`));
}
