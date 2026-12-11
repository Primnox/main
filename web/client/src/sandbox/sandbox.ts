/* The web sandbox, browser side (spec: .planning/specs/web-sandbox.md).

   The model asks for code to run by writing a ```run-python block. This file
   finds those blocks, sends one to the sandbox gate, and keeps the result in
   this browser only — sealed with the vault key, under a key that never leaves
   the device. Primnox's servers keep no file. */

import { openJSON, sealJSON, type Sealed } from '../crypto/aead';

export const RUN_FENCE = 'run-python';

export interface RunBlock {
  /** position among this reply's run blocks, stable for caching */
  index: number;
  code: string;
}

export interface RunFile {
  name: string;
  mime: string;
  bytes: number;
  b64: string;
  preview?: { mime: string; b64: string };
}

export interface RunResult {
  ok: boolean;
  exit_code: number | null;
  timed_out: boolean;
  stdout: string;
  stderr: string;
  files: RunFile[];
}

export class SandboxError extends Error {
  constructor(
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

const FENCE = /```run-python[^\n]*\n([\s\S]*?)```/g;

export function runBlocks(text: string | undefined): RunBlock[] {
  if (!text) return [];
  const out: RunBlock[] = [];
  for (const m of text.matchAll(FENCE)) {
    const code = (m[1] ?? '').trim();
    if (code) out.push({ index: out.length, code });
  }
  return out;
}

export const SANDBOX_PROMPT = [
  'You can make files. To run Python, write it in a fenced block whose language is `run-python`;',
  'Primnox runs it when your reply finishes and shows the files to the user.',
  'Save every file to the `outputs/` folder. Files the user attached are in `inputs/`.',
  'Available: python-pptx, python-docx, openpyxl, matplotlib, reportlab, pandas, numpy, pillow.',
  'There is no internet and no pip install. Runs stop after 60 seconds; keep files under 4 MB.',
  'Use one run-python block per reply unless the user asks for more, and print a one-line summary at the end.',
  'Use ordinary ```python blocks for code the user should read but not run.',
].join(' ');

export interface RunDeps {
  url: string;
  accessToken: () => Promise<string>;
  fetchImpl?: typeof fetch;
}

const PLAIN: Record<string, string> = {
  auth: 'Your session has ended. Sign in again.',
  too_large: 'That is more than the sandbox accepts.',
  output_too_large: 'The files made are over the 4 MB limit.',
  runner_failed: 'The sandbox did not answer. Try again.',
};

export async function runCode(
  deps: RunDeps,
  code: string,
  files: Array<{ name: string; b64: string }> = [],
): Promise<RunResult> {
  const f = deps.fetchImpl ?? fetch;
  let res: Response;
  try {
    res = await f(`${deps.url.replace(/\/+$/, '')}/run`, {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        authorization: `Bearer ${await deps.accessToken()}`,
      },
      body: JSON.stringify({ code, files }),
    });
  } catch {
    throw new SandboxError('unreachable', 'Could not reach the sandbox. Check your connection and try again.');
  }
  const body = (await res.json().catch(() => null)) as
    | (RunResult & { error?: { code?: string; message?: string } })
    | null;
  if (!res.ok || !body || body.error) {
    const code = body?.error?.code ?? `http_${res.status}`;
    throw new SandboxError(code, body?.error?.message ?? PLAIN[code] ?? `The sandbox answered ${res.status}.`);
  }
  return body;
}

export const cacheKey = (turnId: string, index: number) => `sandbox:${turnId}:${index}`;

interface KV {
  get<T>(key: string): Promise<T | undefined>;
  set(key: string, value: unknown): Promise<void>;
}

export async function saveResult(kv: KV, dek: CryptoKey, turnId: string, index: number, r: RunResult) {
  const key = cacheKey(turnId, index);
  await kv.set(key, await sealJSON(dek, r, key));
}

export async function loadResult(
  kv: KV,
  dek: CryptoKey,
  turnId: string,
  index: number,
): Promise<RunResult | null> {
  const key = cacheKey(turnId, index);
  const sealed = await kv.get<Sealed>(key);
  if (!sealed) return null;
  try {
    return await openJSON<RunResult>(dek, sealed, key);
  } catch {
    return null;
  }
}

/** The message Fix it sends: the error, trimmed, and a plain request. */
export function fixMessage(r: RunResult | null, err?: string): string {
  const detail = (err ?? (r?.timed_out ? 'It ran past the 60-second limit.' : r?.stderr) ?? '').trim();
  const tail = detail.length > 4000 ? detail.slice(-4000) : detail;
  return `The code didn't work:\n\n\`\`\`\n${tail || 'It finished without making any files.'}\n\`\`\`\n\nPlease fix it.`;
}

export function blobFor(b64: string, mime: string): Blob {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type: mime });
}

export function prettyBytes(n: number): string {
  if (n < 1000) return `${n} B`;
  if (n < 1_000_000) return `${(n / 1000).toFixed(n < 10_000 ? 1 : 0)} KB`;
  return `${(n / 1_000_000).toFixed(1)} MB`;
}
