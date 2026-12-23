/* Attachments on Cloudflare R2: permission slips, never the files.
 *
 * Supabase Storage checks who may open a file itself (migration 0007's policies). R2 has no idea who
 * our users are, so this server decides: a signed-in person asks for one of their files and gets a
 * link, signed with the bucket's key, that works for that one object, that one method, and a few
 * minutes. The sealed bytes go straight between the browser and R2; they never pass through here,
 * so a 20 MB file costs this small server nothing.
 *
 * The object's name starts with the user id out of the verified token (auth.ts), never anything the
 * client sent, so no request can name somebody else's folder. An upload's exact size is part of
 * what is signed: a link asked for a small file can't be used to store a huge one.
 *
 * Signed by hand (AWS Signature V4, as R2 speaks S3) rather than with the AWS SDK: it is one HMAC
 * chain, and r2.test.ts holds it to AWS's published example. */

import { createHash, createHmac } from 'node:crypto';
import type { FastifyInstance, FastifyReply } from 'fastify';
import { Room, type Measure } from './room.js';

export interface R2Config {
  accountId: string;
  accessKeyId: string;
  secretAccessKey: string;
  bucket: string;
}

/** The app caps files at 20 MB; the seal adds a little. The same cap as Supabase's bucket. */
export const MAX_OBJECT_BYTES = 25 * 1024 * 1024;
/** Long enough to start a 20 MB upload on a slow line, short enough that a leaked link is soon useless. */
export const LINK_SECONDS = 300;

/** RFC 3986, which is stricter than encodeURIComponent: SigV4 wants !'()* escaped too. */
const enc = (s: string) => encodeURIComponent(s).replace(/[!'()*]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`);
const hmac = (key: string | Buffer, data: string) => createHmac('sha256', key).update(data).digest();
const sha256 = (data: string) => createHash('sha256').update(data).digest('hex');

/** A link that lets whoever holds it do one thing to one object until it runs out. */
export function presign(o: {
  method: 'GET' | 'PUT' | 'DELETE';
  host: string;
  /** Starts with "/", not yet escaped. */
  path: string;
  accessKeyId: string;
  secretAccessKey: string;
  region: string;
  expires: number;
  now: Date;
  /** Headers the request must carry exactly as signed, besides host. */
  headers?: Record<string, string>;
  /** Other things the address asks for, signed with the rest. */
  query?: Record<string, string>;
}): string {
  const stamp = o.now.toISOString().replace(/[-:]|\.\d{3}/g, '');
  const day = stamp.slice(0, 8);
  const scope = `${day}/${o.region}/s3/aws4_request`;
  const headers = Object.entries({ ...o.headers, host: o.host })
    .map(([k, v]) => [k.toLowerCase(), v.trim()] as const)
    .sort(([a], [b]) => (a < b ? -1 : 1));
  const signed = headers.map(([k]) => k).join(';');
  const query = [
    ['X-Amz-Algorithm', 'AWS4-HMAC-SHA256'],
    ['X-Amz-Credential', `${o.accessKeyId}/${scope}`],
    ['X-Amz-Date', stamp],
    ['X-Amz-Expires', String(o.expires)],
    ['X-Amz-SignedHeaders', signed],
    ...Object.entries(o.query ?? {}),
  ]
    .map(([k, v]) => `${enc(k!)}=${enc(v!)}`)
    .sort() // SigV4 signs them in order
    .join('&');
  const path = o.path.split('/').map(enc).join('/');
  const canonical = [o.method, path, query, ...headers.map(([k, v]) => `${k}:${v}`), '', signed, 'UNSIGNED-PAYLOAD'].join('\n');
  const toSign = ['AWS4-HMAC-SHA256', stamp, scope, sha256(canonical)].join('\n');
  const key = ['s3', 'aws4_request'].reduce(hmac, hmac(hmac(`AWS4${o.secretAccessKey}`, day), o.region));
  return `https://${o.host}${path}?${query}&X-Amz-Signature=${hmac(key, toSign).toString('hex')}`;
}

/** All four or nothing: a half-set bucket is a mistake worth stopping the start for. */
export function r2FromEnv(env: NodeJS.ProcessEnv = process.env): R2Config | null {
  const names = ['R2_ACCOUNT_ID', 'R2_ACCESS_KEY_ID', 'R2_SECRET_ACCESS_KEY', 'R2_BUCKET'] as const;
  const missing = names.filter((n) => !env[n]);
  if (missing.length === names.length) return null;
  if (missing.length) throw new Error(`R2 is half set up. Also set: ${missing.join(', ')}`);
  return {
    accountId: env.R2_ACCOUNT_ID!,
    accessKeyId: env.R2_ACCESS_KEY_ID!,
    secretAccessKey: env.R2_SECRET_ACCESS_KEY!,
    bucket: env.R2_BUCKET!,
  };
}

/** One request this server makes of R2 itself, signed like the links it hands out. */
function ask(r2: R2Config, now: () => Date, fetchImpl: typeof fetch, method: 'GET' | 'DELETE', object = '', query?: Record<string, string>): Promise<Response> {
  const url = presign({
    method,
    host: `${r2.accountId}.r2.cloudflarestorage.com`,
    path: `/${r2.bucket}${object && `/${object}`}`,
    accessKeyId: r2.accessKeyId,
    secretAccessKey: r2.secretAccessKey,
    region: 'auto',
    expires: 60,
    now: now(),
    query,
  });
  return fetchImpl(url, { method, signal: AbortSignal.timeout(10_000) });
}

/** R2's list of a person's folder, a thousand files at a time. */
async function* pages(userId: string, list: (query: Record<string, string>) => Promise<Response>): AsyncGenerator<string> {
  let more = '';
  do {
    const res = await list({ 'list-type': '2', prefix: `${userId}/`, ...(more ? { 'continuation-token': more } : {}) });
    if (!res.ok) throw new Error(`R2 list ${res.status}`);
    const xml = await res.text();
    yield xml;
    more = (/<NextContinuationToken>([^<]+)</.exec(xml)?.[1] ?? '').replace(/&amp;/g, '&');
  } while (more);
}

/** What a person's folder holds, added up from R2's own list. Supabase's bucket has a policy for this
    (migration 0013); R2 takes whatever a link allows, and past 10 GB it is paid for. */
export function measureR2(r2: R2Config, now: () => Date = () => new Date(), fetchImpl: typeof fetch = fetch): Measure {
  return async (userId) => {
    let used = 0;
    for await (const xml of pages(userId, (q) => ask(r2, now, fetchImpl, 'GET', '', q)))
      for (const m of xml.matchAll(/<Size>(\d+)<\/Size>/g)) used += Number(m[1]);
    return used;
  };
}

/** Deletes every file of a person's, for "start over". Throws when one is left, so nobody is told
    that everything is gone while their files are still there. */
export async function emptyR2Folder(r2: R2Config, userId: string, now: () => Date = () => new Date(), fetchImpl: typeof fetch = fetch): Promise<number> {
  // An empty id would name the bucket's root, and this deletes.
  if (!/^[\w-]{8,64}$/.test(userId)) throw new Error('not a user id');
  const names: string[] = [];
  for await (const xml of pages(userId, (q) => ask(r2, now, fetchImpl, 'GET', '', q)))
    for (const m of xml.matchAll(/<Key>([^<]+)<\/Key>/g)) if (m[1]!.startsWith(`${userId}/`)) names.push(m[1]!);
  let next = 0;
  let left = 0;
  await Promise.all(
    Array.from({ length: Math.min(8, names.length) }, async () => {
      while (next < names.length) {
        const res = await ask(r2, now, fetchImpl, 'DELETE', names[next++]!).catch(() => null);
        if (!res?.ok && res?.status !== 404) left++;
      }
    }),
  );
  if (left) throw new Error(`R2 kept ${left} of ${names.length}`);
  return names.length;
}

const FILE_ID = /^[a-z]{2,8}_[0-9a-z-]{1,80}$/i;
const refuse = (reply: FastifyReply, code: number, error: string) => reply.code(code).send({ error });

/** Inside the signed-in scope (routes.ts). */
export function registerFileLinks(r: FastifyInstance, r2: R2Config | null, room?: Room, now: () => Date = () => new Date()): void {
  r.post<{ Params: { id: string }; Body: { action?: unknown; size?: unknown } | null }>('/files/:id/link', async (req, reply) => {
    reply.header('cache-control', 'no-store');
    if (!r2) return refuse(reply, 503, 'File storage isn’t set up on this server yet.');
    const { id } = req.params;
    if (!FILE_ID.test(id)) return refuse(reply, 400, 'That isn’t a file of this account.');
    const { action, size } = req.body ?? {};
    const method = action === 'put' ? 'PUT' : action === 'get' ? 'GET' : action === 'delete' ? 'DELETE' : null;
    if (!method) return refuse(reply, 400, 'Say whether to put, get or delete the file.');
    const headers: Record<string, string> = {};
    if (method === 'PUT') {
      if (!Number.isInteger(size) || (size as number) <= 0) return refuse(reply, 400, 'Say how big the file is before uploading it.');
      if ((size as number) > MAX_OBJECT_BYTES) return refuse(reply, 413, 'That file is too big. Files can be up to 20 MB.');
      headers['content-length'] = String(size);
      const who = req.principal!.userId;
      let fits: boolean;
      try {
        fits = room ? await room.take(who, size as number) : true;
      } catch {
        req.log.warn('R2 could not be asked how much an account keeps');
        return refuse(reply, 502, 'File storage didn’t answer. Try again in a minute.');
      }
      if (!fits) return refuse(reply, 507, 'Your file storage is full. Delete files you don’t need to make room.');
      // The upload goes to R2, not through here, so it counts as on its way for as long as the link works.
      setTimeout(() => room?.done(who, size as number), LINK_SECONDS * 1000).unref();
    }
    return {
      url: presign({
        method,
        host: `${r2.accountId}.r2.cloudflarestorage.com`,
        path: `/${r2.bucket}/${req.principal!.userId}/${id}`,
        accessKeyId: r2.accessKeyId,
        secretAccessKey: r2.secretAccessKey,
        region: 'auto',
        expires: LINK_SECONDS,
        now: now(),
        headers,
      }),
    };
  });
}
