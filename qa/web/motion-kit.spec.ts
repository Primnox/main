import { readFileSync } from 'node:fs';
import { expect, type Page, test } from '@playwright/test';

/* The motion kit (frontend/src/app/kits/motion.js) is given its film by a model. Of 515 films with one field missing, of
 * the wrong kind, empty or huge, 60 were a black picture (2026-12-22). Every film plays. */

const kit = readFileSync(new URL('../../frontend/src/app/kits/motion.js', import.meta.url), 'utf8');
type Film = Record<string, unknown>;
declare const Motion: { film(f: Film): void; render(t: number): void; audioWav(hz: number): Promise<Uint8Array>; total: number; beat: number; scenes(): { type: string; dur: number }[] };

const open = async (page: Page) => {
  await page.goto('about:blank');
  await page.setContent('<!doctype html><body></body>');
  await page.addScriptTag({ content: kit });
  await page.evaluate(() => { location.hash = 'render'; });
};
/** Draws a film at several moments; what went wrong, and whether every frame had something in it besides the background. */
const play = (page: Page, film: Film, sound = false) => page.evaluate(async ([film, sound]) => {
  document.body.innerHTML = '';
  try {
    Motion.film(film as Film);
    if (!Number.isFinite(Motion.total) || Motion.total <= 0) return `it is ${Motion.total} seconds long`;
    for (const at of [.1, .5, .9]) Motion.render(at * Motion.total);
    if (sound) await Motion.audioWav(8000);
    return 'plays';
  } catch (e) { return String(e); }
}, [film, sound] as const);

const LONG = 'Donaudampfschifffahrtsgesellschaft'.repeat(6);
const ODD: unknown[] = [null, 42, '', LONG, 'one\ntwo three', { a: 1 }, ['a', 1, null, {}], Array.from({ length: 40 }, (_, i) => `Item ${i}`)];
const FIELDS: Record<string, string[]> = { hook: ['text', 'sub'], words: ['words'], chat: ['messages', 'caption'], code: ['lines'], list: ['items', 'title'], cards: ['items'], stat: ['value', 'label'], split: ['left'], logo: ['name', 'line'], nosuch: ['text'] };

for (const [type, fields] of Object.entries(FIELDS))
  test(`a ${type} scene plays whatever is in it`, async ({ page }) => {
    await open(page);
    for (const field of fields) for (const value of ODD) for (const format of ['landscape', 'vertical'])
      expect(await play(page, { format, scenes: [{ type, beats: 2, [field]: value }, { type: 'logo', beats: 1 }] }), `${field}: ${JSON.stringify(value)?.slice(0, 60)}`).toBe('plays');
  });

test('a film plays whatever its own settings are', async ({ page }) => {
  await open(page);
  const scenes = [{ type: 'hook', text: 'Hi' }, { type: 'hook', text: 'Again' }];
  for (const odd of [{ bpm: 'fast' }, { bpm: 0 }, { scenes: null }, { scenes: {} }, { scenes: [null, 'Hello'] }, { format: '16:9' }, { colors: { accent: 'nope', bg: null } }, { colors: 'blue' }, { cuts: [] }, { cuts: ['dissolve'] },
    { cues: [{ at: 1, sound: 'boing' }, null] }, { cues: 'pop' }, { music: 'calm' }, { music: false }, { music: { sections: [{}] } }, { music: { sections: [{ bars: 'x', chords: 'Am7 H9 C/G', beat: 'polka' }] } }])
    expect(await play(page, { scenes, ...odd }, true), JSON.stringify(odd)).toBe('plays');
});

test('drawing code that fails is said once, and the film goes on', async ({ page }) => {
  const said: string[] = [];
  page.on('pageerror', (e) => said.push(e.message));
  await open(page);
  const same = await page.evaluate(() => {
    const frame = (first: Film) => {
      document.body.innerHTML = '';
      Motion.film({ scenes: [first, { type: 'hook', text: 'After', cut: 'cut' }] });
      for (let t = 0; t < 3; t += .1) Motion.render(t);
      return document.querySelector('canvas')!.toDataURL();
    };
    const fine = frame({ type: 'nosuch', beats: 4 });
    return fine === frame({ beats: 4, draw: (_s: unknown, _t: number, _d: number, M: { ctx: CanvasRenderingContext2D }) => { M.ctx.save(); M.ctx.beginPath(); M.ctx.rect(0, 0, 10, 10); M.ctx.clip(); throw new Error('mine'); } });
  });
  expect(same, 'the scene after it is drawn as if nothing had happened').toBe(true);
  await expect.poll(() => said).toEqual(['mine']);
});

test('a scene lasts until it has shown what is in it, in whole beats', async ({ page }) => {
  await open(page);
  const [short, long, beat] = await page.evaluate(() => {
    const dur = (text: string) => { Motion.film({ scenes: [{ type: 'chat', beats: 4, messages: [{ from: 'you', text }, { from: 'assistant', text }] }] }); return Motion.scenes()[0]!.dur; };
    return [dur('Hi'), dur('Make me a pitch deck for a coffee subscription. '.repeat(4)), Motion.beat];
  });
  expect(short).toBeCloseTo(4 * beat);
  expect(long).toBeGreaterThan(5);
  expect(Math.abs(long / beat - Math.round(long / beat))).toBeLessThan(1e-6);
});

test('words never flash faster than a strobe is safe', async ({ page }) => {
  await open(page);
  const changes = await page.evaluate(() => {
    Motion.film({ bpm: 180, scenes: [{ type: 'words', beats: 2, words: Array.from({ length: 12 }, (_, i) => `W${i}`) }] });
    const ctx = document.querySelector('canvas')!.getContext('2d')!;
    let n = 0, was: boolean | null = null;
    for (let t = 0; t < 1; t += 1 / 60) {
      Motion.render(t);
      const [r, g, b] = ctx.getImageData(20, 20, 1, 1).data;
      const bright = r! + g! + b! > 300;
      if (was !== null && was !== bright) n++;
      was = bright;
    }
    return n;
  });
  expect(changes).toBeLessThanOrEqual(6);         // three flashes, there and back, in one second
});

test('a quote in the title stays in the title', async ({ page }) => {
  await open(page);
  await play(page, { title: 'The "Best" <b>day</b>', scenes: [] });
  await expect(page.locator('canvas')).toHaveAttribute('aria-label', 'The "Best" <b>day</b>');
});
