import Fastify, { type FastifyInstance } from 'fastify';
import { beforeEach, describe, expect, it } from 'vitest';
import { randomBytes } from 'node:crypto';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { norm, openScorer, projectPFromEnv, registerProjectP, sealScorer, type Scorer } from './project-p.js';

// A made-up word and a stand-in scorer: the real ones are never in this repository.
const WORD = 'pumpkin';
let seen: string[];
let now: number;
let app: FastifyInstance;
const scorer: Scorer = {
  guess(t) {
    seen.push(t);
    return t.startsWith('p') ? [62, 'Warm.'] : [0, 'It starts with a P. That one does not.'];
  },
};

async function make(opts: { scorer?: Scorer | null; perMinute?: number } = {}) {
  seen = [];
  now = 1_000_000;
  app = Fastify();
  registerProjectP(app, {
    answer: WORD,
    scorer: opts.scorer === undefined ? scorer : opts.scorer,
    origins: ['https://guess.example', 'http://127.0.0.1:5295'],
    perMinute: opts.perMinute,
    now: () => now,
  });
  await app.ready();
}

const guess = (g: string, headers: Record<string, string> = {}) =>
  app.inject({ method: 'POST', url: '/p/guess', payload: g, headers: { 'content-type': 'text/plain', 'x-forwarded-for': '203.0.113.7', ...headers } });

describe('Project P guesses, on the server', () => {
  beforeEach(() => make());

  it('says when a guess is right, and gives the word for the way out', async () => {
    const r = await guess('is it  PUMPKIN?');
    expect(r.json()).toEqual({ code: 100, line: 'That is it.', word: WORD });
  });

  it('never hands the right word to the scorer', async () => {
    await guess('pumpkin');
    await guess('Pumpkin pie');
    expect(seen).toEqual([]);
  });

  it('scores every other guess, tidied the way the page tidies it', async () => {
    expect((await guess('  Péar ')).json()).toEqual({ code: 62, line: 'Warm.' });
    expect((await guess('apple')).json()).toEqual({ code: 0, line: 'It starts with a P. That one does not.' });
    expect(seen).toEqual(['pear', 'apple']);
  });

  it('never says the word in an answer to a wrong guess', async () => {
    for (const g of ['p', 'pump', 'pumpkins', 'pumpkinx', 'kin']) expect((await guess(g)).body).not.toContain(WORD);
  });

  it('allows thirty guesses a minute from one address', async () => {
    for (let i = 0; i < 30; i++) expect((await guess('pear')).statusCode).toBe(200);
    const no = await guess('pear');
    expect(no.statusCode).toBe(429);
    expect(no.json().line).toMatch(/thirty guesses a minute/);
    expect(no.headers['retry-after']).toBeDefined();
    // Someone else isn't held up, and a minute later this one may go on.
    expect((await guess('pear', { 'x-forwarded-for': '198.51.100.2' })).statusCode).toBe(200);
    now += 60_000;
    expect((await guess('pear')).statusCode).toBe(200);
  });

  it('holds everybody to a limit too, for a guesser who makes up an address each time', async () => {
    let refused = 0;
    for (let i = 0; i < 310; i++) refused += Number((await guess('pear', { 'x-forwarded-for': `198.51.${i >> 8}.${i & 255}` })).statusCode === 429);
    expect(refused).toBe(10);
    now += 60_000;
    expect((await guess('pear')).statusCode).toBe(200);
  });

  it('takes one guess at a time, not a word list', async () => {
    const r = await guess('apple pear plum grape pumpkin melon');
    expect(r.statusCode).toBe(400);
    expect(r.json().line).toBe('That’s a lot of words. Try one.');
  });

  it('answers Project P’s own pages, and no others', async () => {
    const ok = await guess('pear', { origin: 'https://guess.example' });
    expect(ok.headers['access-control-allow-origin']).toBe('https://guess.example');
    const other = await guess('pear', { origin: 'https://evil.example' });
    expect(other.headers['access-control-allow-origin']).not.toBe('https://evil.example');
  });

  it('turns away an essay', async () => {
    const r = await guess('p'.repeat(201));
    expect(r.statusCode).toBe(400);
  });

  it('still knows the word when the scorer is missing, and says that guesses can’t be checked otherwise', async () => {
    await make({ scorer: null });
    expect((await guess('pumpkin')).json().word).toBe(WORD);
    const r = await guess('pear');
    expect(r.statusCode).toBe(503);
    expect(r.json().line).toMatch(/can’t be checked right now/);
  });

  it('is off on a server with no word set', async () => {
    expect(await projectPFromEnv({})).toBeNull();
    const on = await projectPFromEnv({ P_ANSWER: 'Pumpkin', P_SCORER_PATH: '/nowhere.wasm' });
    expect(on?.scorer).toBeNull();
    expect(on?.origins).toEqual(['https://guess-project-p.onrender.com']);
  });

  it('tidies like the page does', () => {
    expect(norm('  CAFÉ   au-lait! ')).toBe('cafe au-lait');
  });

  it('opens the sealed scorer only with its key', () => {
    const key = randomBytes(32), bytes = randomBytes(5000);
    const sealed = sealScorer(bytes, key);
    expect(openScorer(sealed, key).equals(bytes)).toBe(true);
    expect(() => openScorer(sealed, randomBytes(32))).toThrow();
    const bent = Buffer.from(sealed.trim(), 'base64'); bent[40] ^= 1;
    expect(() => openScorer(bent.toString('base64'), key)).toThrow();
  });

  it('with a wrong key the word still works and the meter rests', async () => {
    const dir = mkdtempSync(path.join(tmpdir(), 'pp-'));
    const file = path.join(dir, 's.sealed');
    writeFileSync(file, sealScorer(randomBytes(100), randomBytes(32)));
    const on = await projectPFromEnv({ P_ANSWER: 'pumpkin', P_SCORER_KEY: randomBytes(32).toString('base64'), P_SCORER_SEALED: file });
    expect(on?.answer).toBe('pumpkin');
    expect(on?.scorer).toBeNull();
  });
});
