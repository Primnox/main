/* Files made on Primnox's own computer, which is AWS Lambda (web/machine/lambda): quicker than in the browser, and the same on a weak phone.
 *
 * Primnox's server signs the asking for exactly this script and these files (web/server/src/machine.ts) and never sees them; the browser asks Lambda
 * itself. Whatever keeps Lambda from it (off, offline, too much for today, too large for it), the answer is null and the browser makes the files
 * (index.ts). What the script itself did wrong is an answer like any other. */
import { toBase64 } from '../files';
import { inTime } from '../said';
import type { Job, Made } from './index';

export type Slip = { url: string; headers: Record<string, string> };
export interface MachineApi {
  /** Whether there is one now. */
  on(): Promise<boolean>;
  /** `chat`: each has a machine of its own there. */
  slip(sha256: string, chat: string): Promise<Slip>;
}

/** Lambda takes 6 MB. */
const MOST_IN = 5_900_000;
const SECONDS = 130;
const hex = (b: ArrayBuffer) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join('');

export function httpMachineApi(base: string, accessToken: () => Promise<string>, f: typeof fetch = (...a) => fetch(...a)): MachineApi {
  let known: { on: boolean; at: number } | null = null;
  const call = async <T>(path: string, body?: unknown): Promise<T> => {
    const r = await f(`${base}/machine${path}`, {
      method: body === undefined ? 'GET' : 'POST', signal: inTime(),
      headers: { authorization: `Bearer ${await accessToken()}`, ...(body === undefined ? {} : { 'content-type': 'application/json' }) },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    if (!r.ok) throw new Error(`the server answered ${r.status}`);
    return (await r.json()) as T;
  };
  return {
    async on() {
      if (known && Date.now() - known.at < 10 * 60_000) return known.on;
      const on = await call<{ on?: boolean }>('').then((j) => j.on === true, () => false);
      known = { on, at: Date.now() };
      return on;
    },
    slip: (sha256, chat) => call('/slip', { sha256, chat }),
  };
}

type Answer = { ok?: unknown; why?: unknown; out?: unknown; files?: unknown; left_out?: unknown; too_large?: unknown };

/** Runs it there. Null: it has to be done here. Throws only when the person stopped it. */
export async function onMachine({ code, files, signal, onStep }: Job, chat: string, api: MachineApi, safeName: (name: string) => string, f: typeof fetch = (...a) => fetch(...a)): Promise<Made | null> {
  // A third more as text, and the script.
  if (files.reduce((n, x) => n + x.data.length * 1.34, code.length * 2) > MOST_IN) return null;
  const body = new TextEncoder().encode(JSON.stringify({ code, files: files.map((x) => ({ name: x.name, data: toBase64(x.data) })) }));
  if (body.length > MOST_IN) return null;
  onStep?.('Making files');
  // By hand: `AbortSignal.any` is younger than some browsers this is opened in.
  const end = new AbortController();
  const stop = () => end.abort();
  const late = setTimeout(stop, SECONDS * 1000);
  signal?.addEventListener('abort', stop, { once: true });
  try {
    const slip = await api.slip(hex(await crypto.subtle.digest('SHA-256', body)), chat);
    if (signal?.aborted) throw new Error('stopped');
    const r = await f(slip.url, { method: 'POST', headers: slip.headers, body, signal: end.signal });
    if (!r.ok || r.headers.get('x-amz-function-error')) throw new Error(`Lambda answered ${r.status} ${r.headers.get('x-amzn-errortype') ?? r.headers.get('x-amz-function-error') ?? ''}`);
    const a = (await r.json()) as Answer;
    if (a.too_large || !Array.isArray(a.files)) return null;
    const made = a.files.filter((x): x is { name: string; data: string } => typeof x?.name === 'string' && typeof x.data === 'string');
    return {
      ok: a.ok === true, why: typeof a.why === 'string' ? a.why.slice(0, 200) : '', out: typeof a.out === 'string' ? a.out : '',
      files: made.map((x) => ({ name: safeName(x.name), data: Uint8Array.from(atob(x.data), (c) => c.charCodeAt(0)) })), leftOut: typeof a.left_out === 'number' ? a.left_out : 0,
    };
  } catch (e) {
    if (signal?.aborted) throw new DOMException('stopped', 'AbortError');
    console.warn('[files] in the browser instead:', e);
    return null;
  } finally {
    clearTimeout(late);
    signal?.removeEventListener('abort', stop);
  }
}
