/* node --test web/pages. With BLOOD_BROWSER set to the program, real pages are opened too. */
import assert from 'node:assert/strict';
import { createHash, createHmac } from 'node:crypto';
import { chmodSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, describe, it } from 'node:test';
import { ADVANCE_MS, address, allowed, service, turns, why } from './server.mjs';

const KEY = 'k'.repeat(40);
const slipOf = (body, until = Math.floor(Date.now() / 1000) + 120, key = KEY) => `${until}.${createHmac('sha256', key).update(`${until}.${createHash('sha256').update(body).digest('hex')}`).digest('hex')}`;
const start = async (program) => {
  const s = service({ key: KEY, origins: ['https://app.example'], program });
  await new Promise((r) => s.listen(0, '127.0.0.1', r));
  const base = `http://127.0.0.1:${s.address().port}`;
  const look = (asked, { slip, body = JSON.stringify(asked), headers = {} } = {}) => fetch(`${base}/look`, { method: 'POST', body, headers: { 'x-slip': slip ?? slipOf(body), origin: 'https://app.example', ...headers } });
  return { s, base, look };
};

it('opens nothing without a slip for exactly that, and lately', () => {
  const body = '{"url":"https://a.example"}';
  const now = Date.now();
  assert.equal(allowed(KEY, slipOf(body), body, now), true);
  for (const [slip, b] of [[slipOf(body), '{"url":"https://b.example"}'], [slipOf(body, Math.floor(now / 1000) - 5), body], [slipOf(body, Math.floor(now / 1000) + 3600), body], [slipOf(body, undefined, 'x'.repeat(40)), body], ['', body], [undefined, body], ['1.2', body]])
    assert.equal(allowed(KEY, slip, b, now), false);
});

it('takes web addresses only', () => {
  assert.equal(address('https://example.com/a?b=1&c'), 'https://example.com/a?b=1&c');
  for (const bad of ['file:///etc/passwd', 'ftp://a.example', 'https://me:pw@a.example', 'http://localhost/', 'javascript:alert(1)', '', null, 7, `https://a.example/${'x'.repeat(3000)}`]) assert.equal(address(bad), null);
});

it('lets so many in, so many wait, and the rest know', async () => {
  const inTurn = turns(1, 1);
  let open;
  const first = inTurn(() => new Promise((r) => (open = r)));
  const second = inTurn(async () => 'second');
  assert.equal(await inTurn(async () => 'third'), null);
  open('first');
  assert.deepEqual([await first, await second], ['first', 'second']);
  assert.equal(await inTurn(async () => 'later'), 'later');
});

it('lets an intro pass, as long as on the PC', () => {
  const pc = readFileSync(new URL('../../backend/primnox2/integrations/blood.py', import.meta.url), 'utf8');
  assert.equal(Number(/^ADVANCE_MS = (\d+)/m.exec(pc)[1]), ADVANCE_MS);
  assert.ok(ADVANCE_MS >= 5000);
});

it('says what went wrong in a word', () => {
  assert.deepEqual([why(4, 'page 1: dns_failed: x'), why(4, 'blocked: 10.0.0.1'), why(5, ''), why(null, ''), why(6, 'x')], ['no_site', 'private', 'too_long', 'too_long', 'failed']);
});

describe('asked over the net', () => {
  let it1;
  before(async () => {
    const at = join(mkdtempSync(join(tmpdir(), 'fake-')), 'browser');
    writeFileSync(at, `#!/bin/sh\n[ -n "$PAGES_KEY" ] && exit 9\nprintf '{"markdown":"words %s","data":{"title":"T","url":"https://a.example/","height":4000},"screenshot":{"base64":"AAAA"}}' "$(cat url.txt)" > page.json\n`);
    chmodSync(at, 0o755);
    process.env.PAGES_KEY = KEY;
    it1 = await start(at);
  });
  after(() => it1.s.close());

  it('answers with the page, to the web app', async () => {
    const r = await it1.look({ url: 'https://a.example', part: 2 });
    assert.equal(r.headers.get('access-control-allow-origin'), 'https://app.example');
    assert.deepEqual(await r.json(), { ok: true, title: 'T', url: 'https://a.example/', words: 'words https://a.example/', picture: 'AAAA', part: 2, parts: 3 });
  });
  it('once for a slip, not for another page, and not for other sites', async () => {
    const body = JSON.stringify({ url: 'https://a.example' });
    const slip = slipOf(body, Math.floor(Date.now() / 1000) + 60);
    assert.equal((await it1.look(null, { body, slip })).status, 200);
    assert.equal((await it1.look(null, { body, slip })).status, 403);
    assert.equal((await it1.look({ url: 'https://b.example' }, { slip: slipOf(body) })).status, 403);
    assert.equal((await it1.look({ url: 'https://a.example' }, { headers: { origin: 'https://evil.example' } })).headers.get('access-control-allow-origin'), null);
  });
  it('refuses what is too long or no address', async () => {
    assert.equal((await it1.look({ url: 'https://a.example', x: 'x'.repeat(5000) })).status, 413);
    assert.deepEqual(await (await it1.look({ url: 'file:///etc/passwd' })).json(), { ok: false, why: 'address' });
    assert.equal((await fetch(`${it1.base}/`)).status, 404);
    assert.equal((await fetch(`${it1.base}/health`)).status, 200);
  });
});

it('doesn’t start with a short key', () => assert.throws(() => service({ key: 'short', origins: [], program: 'x' })));

it('opens real pages, and nothing private', { skip: !process.env.BLOOD_BROWSER }, async () => {
  const { s, look } = await start(process.env.BLOOD_BROWSER);
  try {
    const page = await (await look({ url: 'https://example.com' })).json();
    assert.equal(page.title, 'Example Domain');
    assert.ok(page.picture.length > 10_000);
    // A public name that leads to this computer.
    for (const url of ['http://127.0.0.1:1/', 'http://169.254.169.254/latest/meta-data/']) assert.deepEqual(await (await look({ url })).json(), { ok: false, why: 'private' });
  } finally {
    s.close();
  }
});
