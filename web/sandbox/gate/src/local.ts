/* Run the gate on this computer, with the runner as a local Python process.
   For development only: it skips sign-in unless SUPABASE_JWKS_URL is set.

     RUNNER_PYTHON=/path/to/python npm run dev     (listens on :8790) */

import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRemoteJWKSet, jwtVerify } from 'jose';
import { makeGate, parseOrigins, type RunnerReply } from './gate.js';

const runnerDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../runner');
const python = process.env.RUNNER_PYTHON ?? 'python';
const port = Number(process.env.PORT ?? 8790);
const jwksUrl = process.env.SUPABASE_JWKS_URL;
const jwks = jwksUrl ? createRemoteJWKSet(new URL(jwksUrl)) : null;

function runLocally(job: unknown): Promise<RunnerReply> {
  return new Promise((resolve, reject) => {
    const p = spawn(
      python,
      ['-c', 'import json,sys;from handler import lambda_handler;print(json.dumps(lambda_handler(json.load(sys.stdin),None)))'],
      { cwd: runnerDir },
    );
    let out = '';
    p.stdout.on('data', (d) => (out += d));
    p.on('error', reject);
    p.on('close', () => {
      const last = out.trim().split('\n').pop() ?? '';
      try {
        resolve(JSON.parse(last) as RunnerReply);
      } catch (e) {
        reject(e);
      }
    });
    p.stdin.end(JSON.stringify(job));
  });
}

const handle = makeGate({
  allowedOrigins: parseOrigins(process.env.ALLOWED_ORIGINS ?? '*'),
  async verify(token) {
    if (!jwks) return 'local-dev';
    const { payload } = await jwtVerify(token, jwks, {
      issuer: process.env.SUPABASE_JWT_ISS,
      audience: 'authenticated',
    });
    return String(payload.sub);
  },
  invokeRunner: runLocally,
  log: (e) => console.log(JSON.stringify(e)),
});

createServer((req, res) => {
  let body = '';
  req.on('data', (c) => (body += c));
  req.on('end', async () => {
    const r = await handle({
      rawPath: req.url?.split('?')[0],
      headers: req.headers as Record<string, string>,
      body,
      requestContext: { http: { method: req.method } },
    });
    res.writeHead(r.statusCode, r.headers).end(r.body);
  });
}).listen(port, () => console.log(`sandbox gate (local) on http://localhost:${port}/run`));
