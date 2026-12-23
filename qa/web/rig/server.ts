/* The rig: in-memory stand-ins for everything Primnox Web talks to, so the
 * real production bundle can be driven, and broken on purpose, with no real
 * account, no cost and no traffic to anyone's servers.
 *
 *   /            the built app (qa/web/.app)
 *   /sb          Supabase: password sign-in, Realtime broadcast, Storage
 *   /api         Render: /vault, /records, /sync, /model-key, /beta/notice …
 *   /or          OpenRouter: streaming chat completions, steered by [[marks]]
 *                in the message (see model() below)
 *   /ctl         the tests' own controls: faults, logs, counters
 *
 * /records runs the real server's own checks (web/server/src/records.ts), so a
 * batch Render would refuse is refused here too. */
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { WebSocketServer, type WebSocket } from 'ws';
import { BadBatch, validateBatch, type RecordIn } from '../../../web/server/src/records';

const here = path.dirname(fileURLToPath(import.meta.url));
const APP = path.join(here, '../.app');
const PORT = Number(process.env.RIG_PORT ?? 5480);

type Fault = { status?: number; delayMs?: number; drop?: boolean; times?: number };
type User = {
  id: string;
  email: string;
  password: string;
  tester: boolean;
  noticed: boolean;
  vault: unknown | null;
  rows: Map<string, RecordIn & { seq: number }>;
  head: number;
  files: Map<string, Buffer>;
  /** route name → fault */
  faults: Map<string, Fault>;
  completions: { model: string; messages: { role: string; content: unknown }[]; provider?: unknown; at: number; aborted: boolean }[];
  hits: Record<string, number>;
  telemetry: unknown[];
  signedOut?: string[];
  tokensRevoked: boolean;
  usage: Record<string, unknown> | null;
  /** What the model should be told instead of exactly this message, so a picture shows plain words. */
  script: Record<string, string>;
};
const users = new Map<string, User>();
const byId = new Map<string, User>();

function user(email: string, password = 'correct horse'): User {
  let u = users.get(email);
  if (!u) {
    u = {
      id: crypto.randomUUID(), email, password, tester: true, noticed: true, vault: null, rows: new Map(), head: 0,
      files: new Map(), faults: new Map(), completions: [], hits: {}, telemetry: [], tokensRevoked: false, usage: null, script: {},
    };
    users.set(email, u);
    byId.set(u.id, u);
  }
  return u;
}

const b64 = (o: unknown) => Buffer.from(JSON.stringify(o)).toString('base64url');
function session(u: User, ttl = 3600) {
  const exp = Math.floor(Date.now() / 1000) + ttl;
  const token = `${b64({ alg: 'HS256', typ: 'JWT' })}.${b64({ sub: u.id, email: u.email, role: 'authenticated', aud: 'authenticated', exp, iat: exp - ttl, session_id: crypto.randomUUID() })}.c2ln`;
  return {
    access_token: token, token_type: 'bearer', expires_in: ttl, expires_at: exp, refresh_token: `r.${u.id}`,
    user: { id: u.id, aud: 'authenticated', role: 'authenticated', email: u.email, app_metadata: {}, user_metadata: {}, created_at: new Date().toISOString() },
  };
}
function who(req: http.IncomingMessage): User | null {
  const t = String(req.headers.authorization ?? '').replace(/^Bearer /, '');
  try {
    const p = JSON.parse(Buffer.from(t.split('.')[1]!, 'base64url').toString()) as { sub: string; exp: number };
    const u = byId.get(p.sub);
    return u && !u.tokensRevoked && p.exp * 1000 > Date.now() ? u : null;
  } catch {
    return null;
  }
}

const CORS = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*', 'access-control-max-age': '600' };
const json = (res: http.ServerResponse, status: number, body: unknown) => {
  if (res.headersSent || res.destroyed) return;
  res.writeHead(status, { 'content-type': 'application/json', ...CORS });
  res.end(JSON.stringify(body));
};
const read = (req: http.IncomingMessage) =>
  new Promise<Buffer>((ok, no) => {
    const c: Buffer[] = [];
    req.on('data', (d) => c.push(d));
    req.on('end', () => ok(Buffer.concat(c)));
    req.on('error', no);
  });
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Applies a fault set by a test. True when it answered (or cut) the request itself. */
async function faulted(u: User | null, name: string, res: http.ServerResponse): Promise<boolean> {
  const f = u?.faults.get(name);
  if (!f) return false;
  if (f.times !== undefined && --f.times <= 0) u!.faults.delete(name);
  if (f.delayMs) await sleep(f.delayMs);
  if (f.drop) {
    res.destroy();
    return true;
  }
  if (f.status) {
    json(res, f.status, { error: `rig ${f.status}` });
    return true;
  }
  return false;
}

// ── the model ────────────────────────────────────────────────────────────

const textOf = (c: unknown): string =>
  typeof c === 'string' ? c : Array.isArray(c) ? c.map((p) => (p as { text?: string }).text ?? '').join('\n') : '';

/** [[say:…]] answers exactly that; [[b64:…]] the decoded text; [[slow:n,ms]] n words, one per ms;
 *  [[status:429]]; [[hang]] accepts, then nothing; [[stall:n]] n words, then nothing; [[cut:n]] n words, then the
 *  connection drops; [[end:n]] n words, then closes with no finish; [[length:n]] stops for length; [[empty]]; [[lost]] blank once, then answers; [[cost:0.2]] what it cost; [[midError:n]];
 *  [[recall:KEY]] answers with what the conversation said KEY was. Anything else: "Reply to: …". */
async function model(req: http.IncomingMessage, res: http.ServerResponse) {
  const raw = JSON.parse((await read(req)).toString()) as { model: string; messages: { role: string; content: unknown }[]; provider?: unknown };
  const id = String(req.headers.authorization ?? '').replace('Bearer sk-or-', '');
  const u = byId.get(id);
  const log = { model: raw.model, messages: raw.messages, provider: raw.provider, at: Date.now(), aborted: false };
  u?.completions.push(log);
  if (await faulted(u ?? null, 'model', res)) return;
  if (await faulted(u ?? null, `model:${raw.model}`, res)) return;
  const said = textOf(raw.messages[raw.messages.length - 1]?.content);
  const last = u?.script[said.trim()] ?? said;
  const mark = (k: string) => new RegExp(`\\[\\[${k}(?::([^\\]]*))?\\]\\]`).exec(last);
  let m = mark('status');
  if (m) return json(res, Number(m[1]), { error: { message: `upstream ${m[1]}`, code: Number(m[1]) } });

  let gone = false;
  res.on('close', () => {
    if (!res.writableFinished) {
      gone = true;
      log.aborted = true;
    }
  });
  res.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-cache', ...CORS });
  res.flushHeaders();
  const frame = (o: unknown) => res.write(`data: ${JSON.stringify(o)}\n\n`);
  const say = (content: string) => frame({ id: 'gen', model: 'rig/model', choices: [{ index: 0, delta: { content } }] });
  const finish = (reason = 'stop') => {
    frame({ choices: [{ index: 0, delta: {}, finish_reason: reason }] });
    frame({ choices: [], usage: { prompt_tokens: 10, completion_tokens: 10, ...(mark('cost') ? { cost: Number(mark('cost')![1]) } : {}) } });
    res.write('data: [DONE]\n\n');
    res.end();
  };
  const words = async (n: number, ms: number) => {
    for (let i = 1; i <= n && !gone; i++) {
      say(`w${i} `);
      if (ms) await sleep(ms);
    }
  };
  if (mark('hang')) return;
  if (mark('empty')) return finish();
  // Blank the first time it is asked, as a supplier that loses the reply; then "Found it."
  if (mark('lost') && u!.completions.filter((c) => textOf(c.messages[c.messages.length - 1]?.content) === said).length === 1) {
    frame({ provider: 'Blank Co', choices: [{ index: 0, delta: { content: '' } }] });
    return finish();
  }
  if ((m = mark('stall'))) return void (await words(Number(m[1]), 5));
  if ((m = mark('cut'))) {
    await words(Number(m[1]), 10);
    return void res.destroy();
  }
  if ((m = mark('end'))) {
    await words(Number(m[1]), 5);
    return void res.end();
  }
  if ((m = mark('length'))) {
    await words(Number(m[1]), 2);
    return finish('length');
  }
  if ((m = mark('midError'))) {
    await words(Number(m[1]), 5);
    frame({ error: { code: 502, message: 'Provider disconnected' }, choices: [{ index: 0, delta: { content: '' }, finish_reason: 'error' }] });
    return void res.end();
  }
  if ((m = mark('slow'))) {
    const [n, ms] = m[1]!.split(',').map(Number);
    await words(n!, ms ?? 20);
    return gone ? undefined : finish();
  }
  if ((m = mark('recall'))) {
    const all = raw.messages.map((x) => textOf(x.content)).join('\n');
    const hits = [...all.matchAll(new RegExp(`${m[1]} is (\\w+)`, 'g'))];
    say(hits.length ? `${m[1]}=${hits[hits.length - 1]![1]}` : `${m[1]}=unknown`);
    return finish();
  }
  const full = (m = mark('b64')) ? Buffer.from(m[1]!, 'base64').toString() : (m = mark('say')) ? m[1]! : `Reply to: ${last.slice(0, 200)}`;
  for (let i = 0; i < full.length && !gone; i += 400) {
    say(full.slice(i, i + 400));
    await sleep(3);
  }
  finish();
}

// ── Supabase ─────────────────────────────────────────────────────────────

async function supabase(p: string, url: URL, req: http.IncomingMessage, res: http.ServerResponse) {
  if (p === '/auth/v1/token') {
    const b = JSON.parse((await read(req)).toString() || '{}') as { email?: string; password?: string; refresh_token?: string };
    if (url.searchParams.get('grant_type') === 'refresh_token') {
      const u = byId.get(String(b.refresh_token).slice(2));
      if (await faulted(u ?? null, 'refresh', res)) return;
      return u && !u.tokensRevoked ? json(res, 200, session(u)) : json(res, 400, { error_code: 'refresh_token_not_found', msg: 'Invalid Refresh Token' });
    }
    const u = users.get(String(b.email));
    if (await faulted(u ?? null, 'signin', res)) return;
    if (!u || u.password !== b.password) return json(res, 400, { error_code: 'invalid_credentials', msg: 'Invalid login credentials' });
    const ttl = u.faults.get('ttl')?.delayMs;
    return json(res, 200, session(u, ttl ?? 3600));
  }
  if (p === '/auth/v1/signup') {
    const b = JSON.parse((await read(req)).toString()) as { email: string; password: string };
    if (users.has(b.email)) return json(res, 422, { error_code: 'user_already_exists', msg: 'User already registered' });
    return json(res, 200, session(user(b.email, b.password)));
  }
  if (p === '/auth/v1/user') {
    const u = who(req);
    return u ? json(res, 200, session(u).user) : json(res, 401, { msg: 'invalid JWT' });
  }
  if (p === '/auth/v1/logout') return json(res, 204, {});
  if (p === '/auth/v1/recover') return json(res, 200, {});
  const f = /^\/storage\/v1\/object\/(?:authenticated\/)?attachments\/([^/]+)\/([^/]+)$/.exec(p);
  if (f) {
    const u = who(req);
    const bytes = req.method === 'POST' ? await read(req) : null;
    if (await faulted(u, 'storage', res)) return;
    if (!u || u.id !== decodeURIComponent(f[1]!)) return json(res, 403, { message: 'new row violates row-level security policy' });
    if (bytes) {
      u.files.set(f[2]!, bytes);
      return json(res, 200, { Key: f[2] });
    }
    if (req.method === 'DELETE') return json(res, u.files.delete(f[2]!) ? 200 : 404, {});
    const have = u.files.get(f[2]!);
    if (!have) return json(res, 404, { message: 'not found' });
    res.writeHead(200, { 'content-type': 'application/octet-stream', ...CORS });
    return void res.end(have);
  }
  json(res, 404, { message: `rig: no ${req.method} ${p}` });
}

// ── Render ───────────────────────────────────────────────────────────────

async function render(p: string, url: URL, req: http.IncomingMessage, res: http.ServerResponse) {
  const u = who(req);
  const body = req.method === 'GET' ? null : await read(req);
  if (!u) return json(res, 401, { error: 'invalid token' });
  const name = p.slice(1);
  u.hits[`${req.method} ${name}`] = (u.hits[`${req.method} ${name}`] ?? 0) + 1;
  if (await faulted(u, name, res)) return;
  const b = body?.length ? JSON.parse(body.toString()) : {};
  switch (`${req.method} ${p}`) {
    case 'GET /vault':
      return json(res, 200, u.vault);
    case 'POST /vault':
      u.vault = b;
      return json(res, 200, { ok: true });
    case 'PUT /records':
      try {
        for (const r of validateBatch(b)) {
          u.rows.set(r.id, { ...r, seq: ++u.head });
          if (r.kind === 'conv' && r.deleted) for (const [id, x] of u.rows) if (x.kind === 'turn' && x.conversation_id === r.id) u.rows.delete(id);
        }
        return json(res, 200, { head: u.head });
      } catch (e) {
        u.hits.refusedBatches = (u.hits.refusedBatches ?? 0) + 1;
        return json(res, 400, { error: e instanceof BadBatch ? e.message : 'bad' });
      }
    case 'GET /sync': {
      const after = Number(url.searchParams.get('after') ?? 0);
      const all = [...u.rows.values()].filter((r) => r.seq > after).sort((x, y) => x.seq - y.seq);
      return json(res, 200, { records: all.slice(0, 1000), head: u.head, more: all.length > 1000 });
    }
    case 'GET /model-key':
      return json(res, 200, { eligible: u.tester, issued: u.hits['POST model-key'] > 0, limit_usd: 1 });
    case 'POST /model-key':
      return u.tester ? json(res, 200, { key: `sk-or-${u.id}`, limit_usd: 1 }) : json(res, 403, { error: 'not_a_tester' });
    case 'GET /model-key/usage':
      return json(res, 200, u.usage ?? {
        five_hour: { used_usd: 0, limit_usd: 0.15 }, week: { used_usd: 0, limit_usd: 0.4 },
        month: { used_usd: 0, limit_usd: 1, resets_at: Date.now() + 1e9 }, paused_until: null, paused_window: null,
      });
    case 'GET /beta/notice':
      return json(res, 200, { version: u.noticed ? 1 : 0, current: 1 });
    case 'POST /beta/notice':
      u.noticed = true;
      return json(res, 200, { ok: true });
    // This browser, a PC and a phone (web/server/src/devices.ts).
    case 'GET /account/devices':
      return json(res, 200, { devices: devicesOf(u) });
    case 'POST /account/devices/sign-out-others': {
      const others = devicesOf(u).filter((d) => !d.this_device);
      u.signedOut = [...(u.signedOut ?? []), ...others.map((d) => d.id)];
      return json(res, 200, { signed_out: others.length });
    }
    case 'POST /telemetry/turn':
      u.telemetry.push(b);
      return json(res, 200, { ok: true });
  }
  const device = /^DELETE \/account\/devices\/([\w-]+)$/.exec(`${req.method} ${p}`)?.[1];
  if (device) {
    if (!devicesOf(u).some((d) => d.id === device)) return json(res, 404, { error: 'That device is already signed out.' });
    if (device === 'this') return json(res, 409, { error: 'That’s the device you’re using. Use Sign out to sign it out.' });
    u.signedOut = [...(u.signedOut ?? []), device];
    return json(res, 200, { ok: true });
  }
  json(res, 404, { error: 'not found' });
}

const devicesOf = (u: { signedOut?: string[] }) => {
  const ago = (hours: number) => new Date(Date.now() - hours * 3_600_000).toISOString();
  return [
    { id: 'this', kind: 'browser', name: 'Chrome on Linux', signed_in_at: ago(1), last_used_at: ago(0), this_device: true },
    { id: 'pc', kind: 'desktop', name: 'Primnox on Studio PC', signed_in_at: ago(200), last_used_at: ago(3), this_device: false },
    { id: 'phone', kind: 'browser', name: 'Chrome on Android', signed_in_at: ago(900), last_used_at: ago(150), this_device: false },
  ].filter((d) => !u.signedOut?.includes(d.id));
};

// ── controls ─────────────────────────────────────────────────────────────

async function control(p: string, req: http.IncomingMessage, res: http.ServerResponse) {
  const b = JSON.parse((await read(req)).toString() || '{}') as Record<string, never> & { email: string };
  if (p === '/user') {
    const u = user(b.email, b.password);
    Object.assign(u, (b.set as object | undefined) ?? {});
    return json(res, 200, { id: u.id });
  }
  const u = users.get(b.email);
  if (!u) return json(res, 404, { error: 'no such test user' });
  if (p === '/fault') {
    if (b.fault) u.faults.set(b.name, { ...(b.fault as Fault) });
    else u.faults.delete(b.name);
    return json(res, 200, {});
  }
  if (p === '/state')
    return json(res, 200, {
      id: u.id, completions: u.completions, hits: u.hits, head: u.head, telemetry: u.telemetry, files: u.files.size, vault: u.vault,
      rows: [...u.rows.values()].map((r) => ({ ...r, bytes: r.body?.length ?? 0, body: undefined })),
      bodies: [...u.rows.values()].map((r) => r.body ?? '').join('\n').slice(0, 2_000_000),
    });
  if (p === '/kick') {
    for (const [ws, s] of sockets) if ([...s].some((t) => t.includes(u.id))) ws.terminate();
    return json(res, 200, {});
  }
  json(res, 404, {});
}

const MIME: Record<string, string> = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.png': 'image/png', '.json': 'application/json', '.wasm': 'application/wasm' };
const server = http.createServer((req, res) => {
  const url = new URL(req.url ?? '/', `http://localhost:${PORT}`);
  const p = url.pathname;
  if (req.method === 'OPTIONS') {
    res.writeHead(204, CORS);
    return void res.end();
  }
  const run = async () => {
    if (p.startsWith('/sb/')) return supabase(p.slice(3), url, req, res);
    if (p.startsWith('/api/')) return render(p.slice(4), url, req, res);
    if (p === '/or/api/v1/chat/completions') return model(req, res);
    if (p === '/or/api/v1/models') return json(res, 200, { data: [{ id: 'deepseek/deepseek-v4.1-flash-1214' }, { id: 'rig/model' }] });
    if (p.startsWith('/ctl/')) return control(p.slice(4), req, res);
    let file = path.join(APP, decodeURIComponent(p));
    if (!file.startsWith(APP) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) file = path.join(APP, 'index.html');
    res.writeHead(200, { 'content-type': MIME[path.extname(file)] ?? 'application/octet-stream', 'cache-control': 'no-cache' });
    fs.createReadStream(file).pipe(res);
  };
  run().catch((e) => {
    console.error(p, e);
    json(res, 500, { error: 'rig' });
  });
});

// Realtime: Phoenix channels, enough for join, heartbeat and broadcast.
const sockets = new Map<WebSocket, Set<string>>();
const wss = new WebSocketServer({ server });
wss.on('connection', (ws) => {
  sockets.set(ws, new Set());
  ws.on('close', () => sockets.delete(ws));
  ws.on('message', (data, isBinary) => {
    if (isBinary) {
      // realtime-js v2 sends broadcasts as binary frames (its serializer.js): push (kind 3) in, broadcast (kind 4) out.
      const b = data as Buffer;
      const [, j, r, t, e, m, enc] = b;
      let at = 7 + j! + r!;
      const topic = b.subarray(at, (at += t!));
      const ev = b.subarray(at, (at += e!));
      const out = Buffer.concat([Buffer.from([4, t!, e!, 0, enc!]), topic, ev, b.subarray(at + m!)]);
      for (const [w, set] of sockets) if (w !== ws && set.has(topic.toString())) w.send(out);
      return;
    }
    const raw = JSON.parse(data.toString()) as unknown;
    const arr = Array.isArray(raw);
    const [join_ref, ref, topic, event, payload] = arr
      ? (raw as [string, string, string, string, unknown])
      : ((m) => [m.join_ref, m.ref, m.topic, m.event, m.payload] as const)(raw as Record<string, string>);
    const send = (w: WebSocket, jr: unknown, rf: unknown, ev: string, pl: unknown) =>
      w.send(JSON.stringify(arr ? [jr, rf, topic, ev, pl] : { join_ref: jr, ref: rf, topic, event: ev, payload: pl }));
    if (event === 'phx_join') sockets.get(ws)!.add(topic);
    if (event === 'phx_leave') sockets.get(ws)!.delete(topic);
    if (event === 'broadcast') {
      for (const [w, t] of sockets) if (w !== ws && t.has(topic)) send(w, null, null, 'broadcast', payload);
      return;
    }
    send(ws, join_ref, ref, 'phx_reply', { status: 'ok', response: event === 'phx_join' ? { postgres_changes: [] } : {} });
  });
});
server.listen(PORT, () => console.log(`rig on http://localhost:${PORT}`));
