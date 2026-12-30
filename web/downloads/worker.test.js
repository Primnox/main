/* The downloads Worker, run in Cloudflare's own runtime (workerd) with an R2 bucket of its own. */
import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { Miniflare, convertV4MiniflareOptions } from 'miniflare';

import { rangeOf } from './worker.js';

const EXE = 'releases/v2.0.1/Primnox_2.0.1_x64-setup.exe';
const bytes = randomBytes(12 * 1024 * 1024);
let mf, bucket;

const ask = (path, init) => mf.dispatchFetch(`https://downloads.test/${path}`, init);
const body = async (res) => Buffer.from(await res.arrayBuffer());

before(async () => {
  // Its 5 takes another form of options, and turns these into it.
  mf = new Miniflare(convertV4MiniflareOptions({
    modules: true,
    scriptPath: fileURLToPath(new URL('./worker.js', import.meta.url)),
    compatibilityDate: '2026-08-01',
    r2Buckets: ['FILES'],
  }));
  bucket = await mf.getR2Bucket('FILES');
  await bucket.put(EXE, bytes);
  await bucket.put('latest.json', '{"version":"2.0.1"}');
  await bucket.put('notes/private.txt', 'put here by mistake');
});
after(() => mf.dispose());

test('a large file comes whole and identical', async () => {
  const res = await ask(EXE);
  assert.equal(res.status, 200);
  assert.equal(res.headers.get('content-length'), String(bytes.length));
  assert.equal(res.headers.get('accept-ranges'), 'bytes');
  assert.ok((await body(res)).equals(bytes));
});

test('a download goes on where it stopped', async () => {
  const etag = (await ask(EXE, { method: 'HEAD' })).headers.get('etag');
  const res = await ask(EXE, { headers: { range: 'bytes=5000000-', 'if-range': etag } });
  assert.equal(res.status, 206);
  assert.equal(res.headers.get('content-range'), `bytes 5000000-${bytes.length - 1}/${bytes.length}`);
  assert.ok((await body(res)).equals(bytes.subarray(5000000)));
});

test('of another file by now, it starts again', async () => {
  const res = await ask(EXE, { headers: { range: 'bytes=5000000-', 'if-range': '"an older one"' } });
  assert.equal(res.status, 200);
  assert.ok((await body(res)).equals(bytes));
});

test('a part past the end is refused', async () => {
  const res = await ask(EXE, { headers: { range: `bytes=${bytes.length}-` } });
  assert.equal(res.status, 416);
  assert.equal(res.headers.get('content-range'), `bytes */${bytes.length}`);
  await res.text();
});

test('HEAD says how large it is and sends nothing', async () => {
  const res = await ask(EXE, { method: 'HEAD' });
  assert.equal(res.status, 200);
  assert.equal(res.headers.get('content-length'), String(bytes.length));
  assert.equal((await body(res)).length, 0);
});

test('latest.json is kept for a minute at most, a versioned file longer', async () => {
  const latest = await ask('latest.json');
  assert.equal(latest.headers.get('cache-control'), 'public, max-age=60, must-revalidate');
  assert.equal(latest.headers.get('content-type'), 'application/json');
  assert.deepEqual(await latest.json(), { version: '2.0.1' });
  assert.match((await ask(EXE, { method: 'HEAD' })).headers.get('cache-control'), /max-age=86400/);
});

test('one that has it already is told so', async () => {
  const etag = (await ask('latest.json', { method: 'HEAD' })).headers.get('etag');
  const res = await ask('latest.json', { headers: { 'if-none-match': etag } });
  assert.equal(res.status, 304);
});

test('nothing can be sent, changed or deleted', async () => {
  for (const method of ['PUT', 'POST', 'DELETE', 'PATCH', 'OPTIONS']) {
    const res = await ask('latest.json', { method, ...(method === 'OPTIONS' ? {} : { body: 'x' }) });
    assert.equal(res.status, 405, method);
    assert.equal(res.headers.get('allow'), 'GET, HEAD');
    await res.text();
  }
  assert.equal(await (await bucket.get('latest.json')).text(), '{"version":"2.0.1"}');
});

test('there is no list, and only what is meant to be public is', async () => {
  for (const path of ['', '?list-type=2', 'releases/', 'releases', 'models/', 'notes/private.txt', 'releases/none.exe', '%E0%A4%A']) {
    const res = await ask(path);
    assert.ok([400, 404].includes(res.status), `${path}: ${res.status}`);
    assert.equal(res.headers.get('cache-control'), 'no-store');
    assert.doesNotMatch(await res.text(), /Primnox_|private/);
  }
});

test('Google finds the file that says the address is ours', async () => {
  const name = 'google96b3c80a3c3f2ae6.html';
  const res = await ask(name);
  assert.equal(res.status, 200);
  assert.match(res.headers.get('content-type'), /^text\/html/);
  assert.equal((await res.text()).trim(), `google-site-verification: ${name}`);
  assert.equal((await ask(name, { method: 'HEAD' })).status, 200);
  const another = await ask('google0000000000000000.html');
  assert.equal(another.status, 404);
  await another.text();
});

test('ranges as they are written', () => {
  assert.deepEqual(rangeOf('bytes=0-0', 10), { offset: 0, length: 1 });
  assert.deepEqual(rangeOf('bytes=4-99', 10), { offset: 4, length: 6 });
  assert.deepEqual(rangeOf('bytes=-3', 10), { offset: 7, length: 3 });
  assert.equal(rangeOf('bytes=-0', 10), false);
  assert.equal(rangeOf('bytes=10-', 10), false);
  for (const whole of [null, '', 'bytes=0-1,3-4', 'bytes=5-2', 'lines=1-2', 'bytes=-']) assert.equal(rangeOf(whole, 10), null);
});
