/* Which style is kept, when presses and answers cross (app/appStyle.ts). */
import { afterEach, expect, it, vi } from 'vitest';
import { pickStyle, readKept, showStyle } from '../src/app/appStyle';

type Asked = { method: string; style?: string; answer: (body: unknown, status?: number) => Promise<void> };
/** A server that answers when told to, and keeps what it said yes to. */
function server() {
  const asked: Asked[] = [];
  vi.stubGlobal('fetch', vi.fn((_: string, init?: RequestInit) => new Promise<Response>((done) => {
    asked.push({
      method: init?.method ?? 'GET', style: init?.body ? JSON.parse(String(init.body)).settings['look.style'] : undefined,
      answer: async (body, status = 200) => { done(new Response(JSON.stringify(body), { status })); await settle(); },
    });
  })));
  return asked;
}
const settle = () => new Promise<void>((r) => setTimeout(r, 0));
const shown = () => [document.documentElement.dataset.pnxStyle ?? 'flat', localStorage.getItem('primnox.style')];
const yes = { stored: {}, rejected: {} };
afterEach(() => { vi.unstubAllGlobals(); showStyle('flat'); localStorage.clear(); });

it('keeps the last of three quick presses, sent one at a time', async () => {
  const asked = server();
  const all = [pickStyle('poured'), pickStyle('liquid'), pickStyle('flat'), pickStyle('liquid')];
  await settle();
  expect(asked.map((a) => a.style)).toEqual(['poured']);
  expect(shown()).toEqual(['liquid', 'liquid']);
  await asked[0]!.answer(yes);
  expect(asked.map((a) => a.style)).toEqual(['poured', 'liquid']);
  await asked[1]!.answer(yes);
  await Promise.all(all);
  expect([shown(), asked.length]).toEqual([['liquid', 'liquid'], 2]);
});
it('is not put back by the refusal of an earlier press', async () => {
  const asked = server();
  const all = [pickStyle('poured'), pickStyle('liquid')];
  await asked[0]!.answer({ detail: 'The disk is full.' }, 500);
  expect(shown()[0]).toBe('liquid');
  await asked[1]!.answer(yes);
  await Promise.all(all);
  expect(shown()).toEqual(['liquid', 'liquid']);
});
it('goes back to the last one that was kept when the last press is refused', async () => {
  const asked = server();
  const ends = Promise.allSettled([pickStyle('poured'), pickStyle('liquid')]);
  await asked[0]!.answer(yes);
  await asked[1]!.answer({ stored: {}, rejected: { 'look.style': 'Pick another.' } });
  expect((await ends).map((e) => e.status)).toEqual(['rejected', 'rejected']);
  expect(shown()).toEqual(['poured', 'poured']);
});
it('drops an answer that was asked for before the press', async () => {
  const asked = server();
  const reading = readKept();
  const picking = pickStyle('liquid');
  await asked[1]!.answer(yes);
  await asked[0]!.answer({ stored: { 'look.style': 'flat' } });
  await Promise.all([reading, picking]);
  expect(shown()).toEqual(['liquid', 'liquid']);
});
it('follows another window, and not while keeping its own', async () => {
  const asked = server();
  const there = (newValue: string | null) => window.dispatchEvent(new StorageEvent('storage', { key: 'primnox.style', newValue }));
  there('poured');
  expect([shown()[0], asked.length]).toEqual(['poured', 0]);
  there(null);
  expect(shown()[0]).toBe('poured');
  const picking = pickStyle('liquid');
  there('flat');
  expect(shown()[0]).toBe('liquid');
  await asked[0]!.answer(yes);
  await picking;
  there('nonsense');
  expect(shown()[0]).toBe('flat');
});
