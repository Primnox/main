/* Gate + the real Python runner, end to end, on this machine. Skipped unless
   RUNNER_PYTHON points at a Python with the runner's requirements installed. */

import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { makeGate, type RunnerReply } from './gate.js';

const python = process.env.RUNNER_PYTHON;
const runnerDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../runner');

function runReal(job: unknown): Promise<RunnerReply> {
  const p = spawnSync(
    python as string,
    ['-c', 'import json,sys;from handler import lambda_handler;print(json.dumps(lambda_handler(json.load(sys.stdin),None)))'],
    { cwd: runnerDir, input: JSON.stringify(job), encoding: 'utf8', maxBuffer: 20_000_000 },
  );
  const last = p.stdout.trim().split('\n').pop() ?? '';
  return Promise.resolve(JSON.parse(last) as RunnerReply);
}

describe.skipIf(!python)('gate + real runner', () => {
  const handle = makeGate({
    allowedOrigins: ['http://localhost:5275'],
    verify: async () => 'user-local',
    invokeRunner: runReal,
    log: () => undefined,
  });

  it('makes a PowerPoint and a CSV from model-style code', async () => {
    const code = [
      'from pptx import Presentation',
      'p = Presentation()',
      's = p.slides.add_slide(p.slide_layouts[0])',
      's.shapes.title.text = "Primnox"',
      'p.save("outputs/deck.pptx")',
      'open("outputs/notes.csv","w").write("a,b\\n1,2\\n")',
      'print("made")',
    ].join('\n');
    const r = await handle({
      rawPath: '/run',
      headers: { origin: 'http://localhost:5275', authorization: 'Bearer x' },
      body: JSON.stringify({ code }),
      requestContext: { http: { method: 'POST' } },
    });
    expect(r.statusCode).toBe(200);
    const body = JSON.parse(r.body);
    expect(body.ok).toBe(true);
    expect(body.files.map((f: { name: string }) => f.name)).toEqual(['deck.pptx', 'notes.csv']);
    expect(Buffer.from(body.files[0].b64, 'base64').subarray(0, 2).toString()).toBe('PK');
  }, 60_000);

  it('returns the error for failing code', async () => {
    const r = await handle({
      rawPath: '/run',
      headers: { authorization: 'Bearer x' },
      body: JSON.stringify({ code: 'import requests' }),
      requestContext: { http: { method: 'POST' } },
    });
    const body = JSON.parse(r.body);
    expect(body.ok).toBe(false);
    expect(body.stderr).toContain('ModuleNotFoundError');
  }, 60_000);
});
