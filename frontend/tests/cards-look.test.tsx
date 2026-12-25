/* Settings > Appearance > Cards: the person picks the look, each shown as a card. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { StrictMode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { readStyle, showStyle } from '../src/app/appStyle';
import { CardsSection, readLook } from '../src/app/settings/CardsSection';
import { StyleSection } from '../src/app/settings/StyleSection';
import { Cover } from '../src/app/desk/Cover';
import { ThinkStage, twoLines } from '../src/app/liquid/ThinkStage';
import { EmptyState } from '../src/app/PageChrome';

// What it draws is looked at in a real browser (qa/web); here, that it is asked to, and when.
const drawn = vi.hoisted(() => [] as { lit: boolean; card: string; pour: boolean }[]);
const able = vi.hoisted(() => ({ yes: true }));
vi.mock('../src/app/liquid/engine', () => ({
  SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => able.yes,
  liquid: (_: HTMLCanvasElement, skin: { lit: boolean; card: string }, _seed: number, born: number | null) => { drawn.push({ lit: skin.lit, card: skin.card, pour: born !== null }); return { ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }; },
  thinking: () => true,
}));
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;

afterEach(() => { cleanup(); vi.unstubAllGlobals(); act(() => showStyle('flat')); drawn.length = 0; able.yes = true; localStorage.clear(); });
const open = async (stored: Record<string, string>, patch: () => Response | Promise<Response> = () => new Response(JSON.stringify({ stored: {}, rejected: {} }))) => {
  const sent: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (_: string, init?: RequestInit) => {
    if (init?.method !== 'PATCH') return new Response(JSON.stringify({ stored }));
    sent.push(JSON.parse(String(init.body)).settings);
    return patch();
  }));
  render(<PrimnoxFluentProvider><StyleSection /><CardsSection /></PrimnoxFluentProvider>);
  await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
  return sent;
};
const radio = (name: RegExp) => screen.getByRole('radio', { name });
const looks = () => within(screen.getByRole('radiogroup', { name: 'Cards' }));
const ways = () => within(screen.getByRole('radiogroup', { name: 'Style' }));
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
  it('keeps the last of three quick presses, whatever becomes of the first', async () => {
    const answers: ((r: Response) => void)[] = [];
    const sent = await open({}, () => new Promise<Response>((done) => { answers.push(done); }));
    for (const l of [/^Loud/, /^Surprise/, /^No cards/]) await press(l);
    expect([sent, picked()]).toEqual([[{ 'chat.cards': 'loud' }], ['No cards']]);
    await act(async () => { answers[0](new Response(JSON.stringify({ detail: 'The disk is full.' }), { status: 500 })); await new Promise((r) => setTimeout(r, 0)); });
    expect([sent.at(-1), sent.length, picked()]).toEqual([{ 'chat.cards': 'off' }, 2, ['No cards']]);
    expect(screen.queryByText(/wasn’t saved/)).toBeNull();
    await act(async () => { answers[1](new Response(JSON.stringify({ stored: {}, rejected: { 'chat.cards': 'Pick another.' } }))); await new Promise((r) => setTimeout(r, 0)); });
    // None of them was kept: it is what it was, and says so.
    expect(picked()).toEqual(['Calm']);
    expect(screen.getByText(/wasn’t saved/)).toBeInTheDocument();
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
    expect([picked(ways), sent, localStorage.getItem('primnox.style')]).toEqual([['Liquid'], [{ 'look.style': 'liquid' }], 'liquid']);
    // The one that is picked shows how it arrives, and again when it is pressed again. The colours are shown in it.
    expect(drawn.filter((d) => d.pour && d.lit)).toHaveLength(1);
    await press(/^Liquid/);
    expect(drawn.filter((d) => d.pour && d.lit)).toHaveLength(2);
    expect(sent).toHaveLength(1);
    expect(looks().getAllByRole('radio').filter((r) => r.querySelector('[data-way="liquid"]'))).toHaveLength(3);
  });
  it('goes back when it could not be saved, and is there with no cards too: it is the whole app’s', async () => {
    await open({}, () => new Response('{}', { status: 500 }));
    await press(/^Poured/);
    expect([picked(ways), document.documentElement.dataset.pnxStyle]).toEqual([['Flat'], undefined]);
    cleanup();
    await open({ 'chat.cards': 'off', 'look.style': 'poured' });
    expect([picked(ways), document.documentElement.dataset.pnxStyle]).toEqual([['Poured'], 'poured']);
  });
  it('changes every card at once, and no word on one', () => {
    render(reply(false));
    const flat = tile().textContent;
    expect([tile().dataset.way, tile().querySelector('canvas')]).toEqual([undefined, null]);
    for (const way of ['poured', 'liquid'] as const) {
      act(() => showStyle(way));
      expect([tile().dataset.way, tile().textContent, tile().querySelector('canvas')!.getAttribute('aria-hidden')]).toEqual([way, flat, 'true']);
    }
    expect(drawn.map((d) => [d.lit, d.card])).toEqual([[false, '#3FB8AE'], [true, '#3FB8AE']]);
  });
  it('pours what was seen being written, and not what was there when the chat was opened', () => {
    act(() => showStyle('liquid'));
    const { rerender } = render(reply(true));
    rerender(reply(false));
    expect(drawn.map((d) => d.pour)).toEqual([true]);
    cleanup();
    render(reply(false));
    expect(drawn.map((d) => d.pour)).toEqual([true, false]);
  });
  it('is poured when it is set up twice at the start, as React does to check', () => {
    act(() => showStyle('liquid'));
    render(<StrictMode>{reply(true)}</StrictMode>);
    expect(drawn.at(-1)!.pour).toBe(true);
  });
  it('is a plain slab on a computer that can’t draw it', () => {
    able.yes = false;
    act(() => showStyle('liquid'));
    render(reply(false));
    expect([tile().dataset.plain, drawn]).toEqual(['true', []]);
    expect(tile().textContent).toContain('₹1,800');
  });
  it('knows only its own names', () => {
    expect(['flat', 'poured', 'liquid', 'gas', undefined, null, 'toString'].map(readStyle)).toEqual(['flat', 'poured', 'liquid', 'flat', 'flat', 'flat', 'flat']);
  });
});

describe('the rest of the app', () => {
  const put = (what: JSX.Element) => render(<PrimnoxFluentProvider>{what}</PrimnoxFluentProvider>);
  it('dresses what is one colour: the head of a chat, an empty screen', () => {
    put(<><Cover id="conv_1" text="Dinner?" /><EmptyState scene="calendar" title="Nothing yet" /></>);
    const both = () => [...document.querySelectorAll<HTMLElement>('.pnx-cover, .pnx-empty')];
    expect(both().map((e) => [e.dataset.way, e.querySelectorAll('canvas').length])).toEqual([[undefined, 0], [undefined, 0]]);
    const words = document.body.textContent;
    act(() => showStyle('liquid'));
    expect(both().map((e) => [e.dataset.way, e.querySelectorAll('canvas').length])).toEqual([['liquid', 1], ['liquid', 1]]);
    expect(document.body.textContent).toBe(words);
    // Nothing on a screen is poured: it was there.
    expect(drawn.every((d) => !d.pour)).toBe(true);
    act(() => showStyle('flat'));
    expect(both().map((e) => [e.dataset.way, e.querySelectorAll('canvas').length])).toEqual([[undefined, 0], [undefined, 0]]);
  });
  it('leaves them flat on a computer that can’t draw it', () => {
    able.yes = false;
    act(() => showStyle('liquid'));
    put(<Cover id="conv_1" text="Dinner?" />);
    expect(document.querySelector<HTMLElement>('.pnx-cover')!.dataset.way).toBeUndefined();
  });
  it('shows the drop reaching for what is used, after a moment, and not where things are flat', () => {
    vi.useFakeTimers();
    try {
      const used = ['Checked memory', 'Searched past chats for “Goa”', 'Read a page', 'Searching the web for “trains to Goa”'].map((words, i) => ({ key: `${i}`, words, done: i < 3 }));
      const stage = () => document.querySelector('.pnx-think');
      put(<ThinkStage used={used} />);
      act(() => void vi.advanceTimersByTime(900));
      expect(stage()).toBeNull();
      cleanup();
      act(() => showStyle('poured'));
      put(<ThinkStage used={used} />);
      expect(stage()).toBeNull();
      act(() => void vi.advanceTimersByTime(900));
      expect([...stage()!.querySelectorAll('b')].map((b) => b.textContent)).toEqual(['Searched past chats', 'Read a page', 'Searching the web']);
      // The line under it says the same, and is read out.
      expect(stage()!.getAttribute('aria-hidden')).toBe('true');
    } finally {
      vi.useRealTimers();
    }
  });
  it('splits what a step says in two', () => {
    expect(['Searching the web for “rust async”', 'Checked memory', 'Reading: “notes.md”'].map(twoLines)).toEqual([['Searching the web', '“rust async”'], ['Checked memory', ''], ['Reading', '“notes.md”']]);
  });
});
