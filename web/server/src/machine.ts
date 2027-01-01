/* Files that web chats ask for, made on AWS Lambda: permission slips, never the files.
 *
 * What a model wrote runs in a function of Primnox's own (web/machine/lambda), and the browser asks Lambda for it directly. This server only signs the
 * asking, as it does for attachments (r2.ts): for this person, for exactly the script and files whose fingerprint they sent, for five minutes. So
 * nothing of a chat comes by here, and a slip can't be used for another script or by another person.
 *
 * `X-Amz-Tenant-Id` is what keeps chats apart: each has a machine of its own, and Lambda never lets one that served a chat serve another (its tenant
 * isolation; each chat a new one is the owner's wish of 2027-01-01). It is made here, out of the verified token and the chat's number, and is signed with
 * the rest: whatever number somebody sends, it is never another person's. Lambda is told a fingerprint, and not who or which chat.
 *
 * It costs money each time, little, so there is a most for a person and for everybody in a day, and an admin can let it rest (controls.ts). Without
 * it nothing is lost: the browser makes the file itself (frontend/src/web/python). */

import { createHash, createHmac } from 'node:crypto';
import type { FastifyInstance, FastifyReply } from 'fastify';
import type { ControlsStore } from './controls.js';

export interface MachineConfig {
  accessKeyId: string;
  secretAccessKey: string;
  region: string;
  /** The function's name. */
  fn: string;
}

const hmac = (key: string | Buffer, data: string) => createHmac('sha256', key).update(data).digest();
const sha256 = (data: string) => createHash('sha256').update(data).digest('hex');

/** All four or nothing, as r2.ts. */
export function machineFromEnv(env: NodeJS.ProcessEnv = process.env): MachineConfig | null {
  const names = ['FILES_AWS_ACCESS_KEY_ID', 'FILES_AWS_SECRET_ACCESS_KEY', 'FILES_AWS_REGION', 'FILES_FUNCTION'] as const;
  const missing = names.filter((n) => !env[n]);
  if (missing.length === names.length) return null;
  if (missing.length) throw new Error(`Making files on Lambda is half set up. Also set: ${missing.join(', ')}`);
  return { accessKeyId: env.FILES_AWS_ACCESS_KEY_ID!, secretAccessKey: env.FILES_AWS_SECRET_ACCESS_KEY!, region: env.FILES_AWS_REGION!, fn: env.FILES_FUNCTION! };
}

/** The headers that make a request one of ours (AWS Signature V4). `headers` are signed as they are; `host` is added. */
export function signed(o: {
  method: string;
  host: string;
  path: string;
  service: string;
  region: string;
  accessKeyId: string;
  secretAccessKey: string;
  now: Date;
  /** Of the body, in hex. */
  sha256: string;
  headers?: Record<string, string>;
}): Record<string, string> {
  const stamp = o.now.toISOString().replace(/[-:]|\.\d{3}/g, '');
  const scope = `${stamp.slice(0, 8)}/${o.region}/${o.service}/aws4_request`;
  const sent: Record<string, string> = { ...o.headers, 'x-amz-date': stamp };
  const all = Object.entries({ ...sent, host: o.host })
    .map(([k, v]) => [k.toLowerCase(), v.trim()] as const)
    .sort(([a], [b]) => (a < b ? -1 : 1));
  const names = all.map(([k]) => k).join(';');
  const canonical = [o.method, o.path, '', ...all.map(([k, v]) => `${k}:${v}`), '', names, o.sha256].join('\n');
  const toSign = ['AWS4-HMAC-SHA256', stamp, scope, sha256(canonical)].join('\n');
  const key = [o.service, 'aws4_request'].reduce(hmac, hmac(hmac(`AWS4${o.secretAccessKey}`, stamp.slice(0, 8)), o.region));
  return { ...sent, authorization: `AWS4-HMAC-SHA256 Credential=${o.accessKeyId}/${scope}, SignedHeaders=${names}, Signature=${hmac(key, toSign).toString('hex')}` };
}

/** Which machine: the same for a chat each time, and nothing anybody could read a person out of. */
export const tenantOf = (cfg: MachineConfig, userId: string, chat: string): string => createHmac('sha256', cfg.secretAccessKey).update(`primnox/files/${userId}/${chat}`).digest('hex').slice(0, 40);

export function slipFor(cfg: MachineConfig, userId: string, chat: string, bodySha256: string, now = new Date()): { url: string; headers: Record<string, string> } {
  const host = `lambda.${cfg.region}.amazonaws.com`;
  const path = `/2015-03-31/functions/${cfg.fn}/invocations`;
  const headers = signed({
    method: 'POST', host, path, service: 'lambda', region: cfg.region, accessKeyId: cfg.accessKeyId, secretAccessKey: cfg.secretAccessKey, now, sha256: bodySha256,
    headers: { 'content-type': 'application/json', 'x-amz-content-sha256': bodySha256, 'x-amz-tenant-id': tenantOf(cfg, userId, chat) },
  });
  return { url: `https://${host}${path}`, headers };
}

type Query = (sql: string, args?: unknown[]) => Promise<{ rowCount?: number | null; rows?: Record<string, unknown>[] }>;

/** How many each person, and everybody, had in the last 24 hours (migration 0021). When, and nothing of what. */
export class Slips {
  constructor(
    private query: Query,
    private most: { person: number; all: number },
  ) {}

  /** For Admin › Server. */
  async today(): Promise<{ today: number; most: number }> {
    const r = await this.query(`SELECT count(*) AS n FROM file_slips WHERE at > now() - interval '1 day'`);
    return { today: Number(r.rows?.[0]?.n ?? 0), most: this.most.all };
  }

  /** Counts one, or says that there are no more today. */
  async take(userId: string): Promise<boolean> {
    const r = await this.query(
      `INSERT INTO file_slips (user_id)
       SELECT $1::uuid
       WHERE (SELECT count(*) FROM file_slips WHERE user_id = $1::uuid AND at > now() - interval '1 day') < $2
         AND (SELECT count(*) FROM file_slips WHERE at > now() - interval '1 day') < $3`,
      [userId, this.most.person, this.most.all],
    );
    void this.query(`DELETE FROM file_slips WHERE at < now() - interval '2 days'`).catch(() => undefined);
    return !!r.rowCount;
  }
}

const refuse = (reply: FastifyReply, status: number, error: string) => reply.code(status).send({ error });

export function registerMachine(r: FastifyInstance, cfg: MachineConfig | null, controls: Pick<ControlsStore, 'read'>, slips: Slips): void {
  const on = async () => !!cfg && !(await controls.read()).off.includes('files');
  /** Whether there is one. Asked before the person is, so that nobody is asked about what isn't there. */
  r.get('/machine', async () => ({ on: await on() }));
  r.post<{ Body: { sha256?: unknown; chat?: unknown } }>('/machine/slip', { bodyLimit: 1000 }, async (req, reply) => {
    const { sha256: print, chat } = req.body ?? {};
    if (typeof print !== 'string' || !/^[0-9a-f]{64}$/.test(print) || typeof chat !== 'string' || !/^[\w-]{1,80}$/.test(chat)) return refuse(reply, 400, 'That didn’t work. Try again.');
    if (!cfg || !(await on())) return refuse(reply, 503, 'Files are made in your browser for now.');
    if (!(await slips.take(req.principal!.userId))) return refuse(reply, 429, 'That was the last one on Primnox’s computer today. Your browser makes the next ones.');
    reply.header('cache-control', 'no-store');
    return slipFor(cfg, req.principal!.userId, chat, print);
  });
}
