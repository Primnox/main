/* Primnox's downloads: reads files out of one public R2 bucket, and does nothing else.
 *
 * Installed apps ask it for latest.json, the installer that names, and the memory search models. GitHub and
 * Hugging Face have the same files and are asked when this doesn't answer, so every fault here is a plain error
 * status, never a page that says 200.
 *
 * Nothing can be written, deleted or listed through it: the code has no way to. Only the three kinds of path below
 * are looked up, so a file put in the bucket by mistake somewhere else is not public.
 */
const PUBLIC = /^(?:latest\.json$|releases\/|models\/)/;

// How Google Search Console knows that this address is ours. Chrome warned about Primnox Setup because Google had
// seen it too rarely (2026-12-30), and only an address's owner can ask for a review. It looks again from time to
// time, so this stays. No secret: anybody may read it.
const GOOGLE = 'google96b3c80a3c3f2ae6.html';

// latest.json changes with each release. Everything else has its version in its path.
const cacheFor = (key) => (key === 'latest.json' ? 'public, max-age=60, must-revalidate' : 'public, max-age=86400');

const say = (status, text, headers = {}) =>
  new Response(text ? `${text}\n` : null, {
    status,
    headers: { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store', ...headers },
  });

/** The one range asked for: {offset, length}; null for the whole file; false when the file has no such part. */
export function rangeOf(header, size) {
  const m = /^bytes=(\d*)-(\d*)$/.exec((header ?? '').trim());
  // Several ranges at once, or none we understand: the whole file, as the standard allows.
  if (!m || (!m[1] && !m[2])) return null;
  if (!m[1]) {
    const last = Math.min(Number(m[2]), size);
    return last > 0 ? { offset: size - last, length: last } : false;
  }
  const from = Number(m[1]);
  const to = m[2] ? Math.min(Number(m[2]), size - 1) : size - 1;
  if (m[2] && Number(m[2]) < from) return null;
  return from < size ? { offset: from, length: to - from + 1 } : false;
}

const names = (list, etag) =>
  list.split(',').some((t) => t.trim() === '*' || t.trim().replace(/^W\//, '') === etag);

export default {
  async fetch(request, env) {
    const head = request.method === 'HEAD';
    if (!head && request.method !== 'GET') return say(405, 'This address only gives files out.', { allow: 'GET, HEAD' });

    let key;
    try {
      key = decodeURIComponent(new URL(request.url).pathname.slice(1));
    } catch {
      return say(400, 'That address is not written correctly.');
    }
    if (key === GOOGLE) {
      return say(200, head ? '' : `google-site-verification: ${GOOGLE}`, { 'content-type': 'text/html; charset=utf-8' });
    }
    if (!PUBLIC.test(key) || key.endsWith('/')) return say(404, 'There is no such file.');

    try {
      const file = await env.FILES.head(key);
      if (!file) return say(404, 'There is no such file.');

      const headers = new Headers({
        'content-type': file.httpMetadata?.contentType ?? (key.endsWith('.json') ? 'application/json' : 'application/octet-stream'),
        'cache-control': cacheFor(key),
        etag: file.httpEtag,
        'last-modified': file.uploaded.toUTCString(),
        'accept-ranges': 'bytes',
        'x-content-type-options': 'nosniff',
        'content-security-policy': "default-src 'none'; sandbox",
      });

      const known = request.headers.get('if-none-match');
      if (known && names(known, file.httpEtag)) return new Response(null, { status: 304, headers });

      // A download that goes on where it stopped says which file it began with. Another one now: from the start.
      const began = request.headers.get('if-range');
      const same = !began || began === file.httpEtag || began === file.uploaded.toUTCString();
      const range = head || !same ? null : rangeOf(request.headers.get('range'), file.size);
      if (range === false) return say(416, 'The file is shorter than that.', { 'content-range': `bytes */${file.size}` });

      headers.set('content-length', String(range ? range.length : file.size));
      if (head) return new Response(null, { headers });

      // The file these headers were written for, or none: it can be replaced between the two reads.
      const found = await env.FILES.get(key, { onlyIf: { etagMatches: file.etag }, ...(range ? { range } : {}) });
      if (!found?.body) return say(503, 'The file was just replaced. Try again.', { 'retry-after': '1' });
      if (range) headers.set('content-range', `bytes ${range.offset}-${range.offset + range.length - 1}/${file.size}`);
      return new Response(found.body, { status: range ? 206 : 200, headers });
    } catch {
      return say(503, 'The file could not be read just now. Try again.', { 'retry-after': '30' });
    }
  },
};
