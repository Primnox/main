/* Settings > Appearance > Cards: the person picks the look, each shown as a card. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { StrictMode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { readWay, showWay } from '../src/app/cardWay';
import { CardsSection, readLook } from '../src/app/settings/CardsSection';

// What it draws is looked at in a real browser (qa/web); here, that it is asked to, and when.
const drawn = vi.hoisted(() => [] as { lit: boolean; card: string; pour: boolean }[]);
const able = vi.hoisted(() => ({ yes: true }));
vi.mock('../src/app/liquid/engine', () => ({
  SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => able.yes,
  liquid: (_: HTMLCanvasElement, skin: { lit: boolean; card: string }, _seed: number, born: number | null) => { drawn.push({ lit: skin.lit, card: skin.card, pour: born !== null }); return { ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }; },
}));
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;

afterEach(() => { cleanup(); vi.unstubAllGlobals(); act(() => showWay('flat')); drawn.length = 0; able.yes = true; localStorage.clear(); });
const open = async (stored: Record<string, string>, patch: () => Response | Promise<Response> = () => new Response(JSON.stringify({ stored: {}, rejected: {} }))) => {
  const sent: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (_: string, init?: RequestInit) => {
    if (init?.method !== 'PATCH') return new Response(JSON.stringify({ stored }));
    sent.push(JSON.parse(String(init.body)).settings);
    return patch();
  }));
  render(<PrimnoxFluentProvider><CardsSection /></PrimnoxFluentProvider>);
  await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
  return sent;
};
const radio = (name: RegExp) => screen.getByRole('radio', { name });
const looks = () => within(screen.getByRole('radiogroup', { name: 'Their colours' }));
const ways = () => within(screen.getByRole('radiogroup', { name: 'What they are made of' }));
const picked = (of = looks) => of().getAllByRole('radio').filter((r) => r.getAttribute('aria-checked') === 'true').map((r) => r.getAttribute('aria-label')!.split('.')[0]);
const press = (name: RegExp) => act(async () => { fireEvent.click(radio(name)); });
const card = (name: RegExp) => radio(name).querySelector<HTMLElement>('.pnx-card');

describe('the look of cards', () => {
  it('is calm until something else is picked, and is kept', async () => {
    const sent = await open({});
    expect(picked()).toEqual(['Calm']);
    await press(/^Loud/);
    expect(picked()).toEqual(['Loud']);
    await press(/^Loud/);
    await press(/^No cards/);
    expect(sent).toEqual([{ 'chat.cards': 'loud' }, { 'chat.cards': 'off' }]);
  });
  it('shows each as a card, and as words for none', async () => {
    await open({ 'chat.cards': 'surprise' });
    expect(picked()).toEqual(['Surprise me']);
    expect([/^Calm/, /^Loud/, /^Surprise/].map((r) => [card(r)!.dataset.font, !!card(r)!.querySelector('.pnx-card-pattern')])).toEqual([[undefined, false], ['festive', true], ['storybook', true]]);
    expect(card(/^No cards/)).toBeNull();
    // Nothing in a preview can be pressed or read out twice.
    expect(document.querySelectorAll('button button')).toHaveLength(0);
    expect(looks().getAllByRole('radio')).toHaveLength(4);
  });
  it('makes up another when Surprise me is pressed again, and asks for nothing', async () => {
    const sent = await open({ 'chat.cards': 'surprise' });
    const seen = [card(/^Surprise/)!.style.backgroundColor];
    for (let i = 0; i < 4; i++) { await press(/^Surprise/); seen.push(card(/^Surprise/)!.style.backgroundColor); }
    expect(new Set(seen).size).toBe(4);
    expect(seen[4]).toBe(seen[0]);
    expect(sent).toEqual([]);
  });
  it('goes back, and says so, when it could not be saved', async () => {
    await open({ 'chat.cards': 'loud' }, () => new Response(JSON.stringify({ detail: 'The disk is full.' }), { status: 500 }));
    await press(/^Calm/);
    expect(picked()).toEqual(['Loud']);
    expect(screen.getByRole('alert').textContent).toMatch(/wasn’t saved/);
  });
  it('knows only its own names', () => {
    expect(['calm', 'loud', 'surprise', 'off', 'x', undefined, 3, 'constructor'].map(readLook)).toEqual(['calm', 'loud', 'surprise', 'off', 'calm', 'calm', 'calm', 'calm']);
  });
});

describe('what cards are made of', () => {
  const reply = (streaming: boolean) => (
    <PrimnoxFluentProvider><MarkdownMessage streaming={streaming} text={'```cards\n{"title": "Dinner", "big": "₹1,800", "colour": "#3FB8AE", "drawing": "food", "buttons": ["Split it"]}\n```'} /></PrimnoxFluentProvider>
  );
  const tile = () => document.querySelector<HTMLElement>('.pnx-card')!;
  it('is flat until something else is picked, and is kept', async () => {
    const sent = await open({});
    expect(picked(ways)).toEqual(['Flat']);
    await press(/^Liquid/);
    expect([picked(ways), sent, localStorage.getItem('primnox.cardWay')]).toEqual([['Liquid'], [{ 'chat.card_way': 'liquid' }], 'liquid']);
    // The one that is picked shows how it arrives, and again when it is pressed again. The colours are shown in it.
    expect(drawn.filter((d) => d.pour && d.lit)).toHaveLength(1);
    await press(/^Liquid/);
    expect(drawn.filter((d) => d.pour && d.lit)).toHaveLength(2);
    expect(sent).toHaveLength(1);
    expect(looks().getAllByRole('radio').filter((r) => r.querySelector('[data-way="liquid"]'))).toHaveLength(3);
  });
  it('goes back when it could not be saved, and has nothing to say about no cards', async () => {
    await open({}, () => new Response('{}', { status: 500 }));
    await press(/^Poured/);
    expect(picked(ways)).toEqual(['Flat']);
    cleanup();
    await open({ 'chat.cards': 'off' });
    expect(screen.queryByRole('radiogroup', { name: 'What they are made of' })).toBeNull();
  });
  it('changes every card at once, and no word on one', () => {
    render(reply(false));
    const flat = tile().textContent;
    expect([tile().dataset.way, tile().querySelector('canvas')]).toEqual([undefined, null]);
    for (const way of ['poured', 'liquid'] as const) {
      act(() => showWay(way));
      expect([tile().dataset.way, tile().textContent, tile().querySelector('canvas')!.getAttribute('aria-hidden')]).toEqual([way, flat, 'true']);
    }
    expect(drawn.map((d) => [d.lit, d.card])).toEqual([[false, '#3FB8AE'], [true, '#3FB8AE']]);
  });
  it('pours what was seen being written, and not what was there when the chat was opened', () => {
    act(() => showWay('liquid'));
    const { rerender } = render(reply(true));
    rerender(reply(false));
    expect(drawn.map((d) => d.pour)).toEqual([true]);
    cleanup();
    render(reply(false));
    expect(drawn.map((d) => d.pour)).toEqual([true, false]);
  });
  it('is poured when it is set up twice at the start, as React does to check', () => {
    act(() => showWay('liquid'));
    render(<StrictMode>{reply(true)}</StrictMode>);
    expect(drawn.at(-1)!.pour).toBe(true);
  });
  it('is a plain slab on a computer that can’t draw it', () => {
    able.yes = false;
    act(() => showWay('liquid'));
    render(reply(false));
    expect([tile().dataset.plain, drawn]).toEqual(['true', []]);
    expect(tile().textContent).toContain('₹1,800');
  });
  it('knows only its own names', () => {
    expect(['flat', 'poured', 'liquid', 'gas', undefined, null, 'toString'].map(readWay)).toEqual(['flat', 'poured', 'liquid', 'flat', 'flat', 'flat', 'flat']);
  });
});
