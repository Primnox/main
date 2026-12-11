/* The sandbox's front door. Pure: every outside effect comes in through deps,
   so the whole request path is testable without AWS or Supabase.

   It checks who is calling, refuses oversize jobs before they cost anything,
   and passes the job to the runner. It never logs code, output or files. */

export interface GateDeps {
  allowedOrigins: string[];
  /** resolves to the user id, or throws for a bad token */
  verify(token: string): Promise<string>;
  invokeRunner(job: RunJob): Promise<RunnerReply>;
  log(entry: Record<string, unknown>): void;
}

export interface RunJob {
  code: string;
  files: Array<{ name: string; b64: string }>;
}

export interface RunnerReply {
  status: number;
  body: unknown;
}

/** Lambda Function URL (payload v2.0) — only the parts used here. */
export interface UrlEvent {
  rawPath?: string;
  headers?: Record<string, string | undefined>;
  body?: string;
  isBase64Encoded?: boolean;
  requestContext?: { http?: { method?: string } };
}

export interface UrlResult {
  statusCode: number;
  headers: Record<string, string>;
  body: string;
}

export const LIMITS = {
  maxCodeBytes: 100_000,
  maxFiles: 5,
  /** base64 characters across all input files (~3 MB decoded) */
  maxFilesB64: 4_000_000,
  /** Function URL request cap is 6 MB; refuse well before it */
  maxBodyBytes: 5_000_000,
};

export function parseOrigins(value: string): string[] {
  return value
    .split(',')
    .map((o) => o.trim().replace(/\/+$/, ''))
    .filter(Boolean);
}

export function allowOrigin(allowed: string[], origin: string | undefined): string | null {
  if (allowed.includes('*')) return '*';
  if (!origin) return null;
  return allowed.includes(origin) ? origin : null;
}

type Check = { ok: true; job: RunJob } | { ok: false; status: number; code: string; message: string };

export function validateJob(raw: unknown): Check {
  const bad = (status: number, code: string, message: string): Check => ({ ok: false, status, code, message });
  if (!raw || typeof raw !== 'object') return bad(400, 'bad_input', 'Send JSON with a "code" field.');
  const { code, files } = raw as { code?: unknown; files?: unknown };
  if (typeof code !== 'string' || !code.trim()) return bad(400, 'bad_input', 'There is no code to run.');
  if (Buffer.byteLength(code, 'utf8') > LIMITS.maxCodeBytes) return bad(400, 'too_large', 'The code is too long to run.');
  const list = files === undefined ? [] : files;
  if (!Array.isArray(list)) return bad(400, 'bad_input', '"files" must be a list.');
  if (list.length > LIMITS.maxFiles) return bad(400, 'too_large', `At most ${LIMITS.maxFiles} input files.`);
  let total = 0;
  const clean: RunJob['files'] = [];
  for (const f of list) {
    if (!f || typeof f !== 'object') return bad(400, 'bad_input', 'Each file needs a name and b64.');
    const { name, b64 } = f as { name?: unknown; b64?: unknown };
    if (typeof name !== 'string' || typeof b64 !== 'string') {
      return bad(400, 'bad_input', 'Each file needs a name and b64.');
    }
    total += b64.length;
    clean.push({ name, b64 });
  }
  if (total > LIMITS.maxFilesB64) return bad(400, 'too_large', 'The input files are too large.');
  return { ok: true, job: { code, files: clean } };
}

export function makeGate(deps: GateDeps) {
  return async function handle(event: UrlEvent): Promise<UrlResult> {
    const started = Date.now();
    const h = lower(event.headers ?? {});
    const origin = allowOrigin(deps.allowedOrigins, h['origin']);
    const cors: Record<string, string> = {
      vary: 'origin',
      'access-control-allow-headers': 'authorization,content-type',
      'access-control-allow-methods': 'POST,OPTIONS',
      'access-control-max-age': '600',
      ...(origin ? { 'access-control-allow-origin': origin } : {}),
    };
    const reply = (statusCode: number, body: unknown): UrlResult => ({
      statusCode,
      headers: { ...cors, 'content-type': 'application/json', 'cache-control': 'no-store' },
      body: JSON.stringify(body),
    });
    const fail = (status: number, code: string, message: string) => {
      deps.log({ msg: 'refused', status, code, ms: Date.now() - started });
      return reply(status, { error: { code, message } });
    };

    const method = event.requestContext?.http?.method ?? 'POST';
    if (method === 'OPTIONS') return { statusCode: 204, headers: cors, body: '' };
    if (method !== 'POST' || (event.rawPath && event.rawPath !== '/run')) {
      return fail(404, 'not_found', 'Only POST /run.');
    }

    const auth = h['authorization'] ?? '';
    if (!auth.startsWith('Bearer ')) return fail(401, 'auth', 'Sign in to run code.');
    let userId: string;
    try {
      userId = await deps.verify(auth.slice(7));
    } catch {
      return fail(401, 'auth', 'Your session has ended. Sign in again.');
    }

    const rawBody = event.isBase64Encoded
      ? Buffer.from(event.body ?? '', 'base64').toString('utf8')
      : event.body ?? '';
    if (Buffer.byteLength(rawBody, 'utf8') > LIMITS.maxBodyBytes) {
      return fail(413, 'too_large', 'The request is too large.');
    }
    let parsed: unknown;
    try {
      parsed = JSON.parse(rawBody);
    } catch {
      return fail(400, 'bad_input', 'Send JSON.');
    }
    const check = validateJob(parsed);
    if (!check.ok) return fail(check.status, check.code, check.message);

    let res: RunnerReply;
    try {
      res = await deps.invokeRunner(check.job);
    } catch {
      return fail(502, 'runner_failed', 'The sandbox did not answer. Try again.');
    }
    deps.log({
      msg: 'ran',
      user: userId.slice(0, 8),
      status: res.status,
      ms: Date.now() - started,
    });
    return reply(res.status, res.body);
  };
}

function lower(h: Record<string, string | undefined>): Record<string, string | undefined> {
  const out: Record<string, string | undefined> = {};
  for (const [k, v] of Object.entries(h)) out[k.toLowerCase()] = v;
  return out;
}
