/* Settings > Appearance > Cards: the person picks the look, each shown as a card. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CardsSection, readLook } from '../src/app/settings/CardsSection';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const open = async (stored: Record<string, string>, patch: () => Response | Promise<Response> = () => new Response(JSON.stringify({ stored: {}, rejected: {} }))) => {
  const sent: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (_: string, init?: RequestInit) => {
    if (init?.method !== 'PATCH') return new Response(JSON.stringify({ stored }));
    sent.push(JSON.parse(String(init.body)).settings);
    return patch();
  }));
  render(<FluentProvider theme={webDarkTheme}><CardsSection /></FluentProvider>);
  await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
  return sent;
};
const radio = (name: RegExp) => screen.getByRole('radio', { name });
const picked = () => screen.getAllByRole('radio').filter((r) => r.getAttribute('aria-checked') === 'true').map((r) => r.getAttribute('aria-label')!.split('.')[0]);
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
    expect(screen.getAllByRole('radio')).toHaveLength(4);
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
