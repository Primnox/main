/* Settings > Appearance > Colour: ten drops where the app is poured or liquid, and the same ten cards where it is flat. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { showStyle } from '../src/app/appStyle';
import { SettingsView } from '../src/app/views/SettingsView';

const able = vi.hoisted(() => ({ yes: true }));
vi.mock('../src/app/liquid/engine', () => ({
  SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => able.yes, polish: () => true, thinking: () => true,
  liquid: () => ({ ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }),
}));
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;

let style = 'flat';
beforeEach(() => { vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ stored: { 'look.style': style } }), { status: 200 }))); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); act(() => showStyle('flat')); able.yes = true; localStorage.clear(); });
const open = async (as: 'flat' | 'poured' | 'liquid') => {
  style = as;
  act(() => showStyle(as));
  render(<PrimnoxFluentProvider><SettingsView initialTab="Appearance" /></PrimnoxFluentProvider>);
  await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
};
const group = () => screen.queryByRole('radiogroup', { name: 'Colour' });
const drops = () => within(group()!).getAllByRole('radio');
const picked = () => drops().filter((d) => d.getAttribute('aria-checked') === 'true').map((d) => d.textContent);
const NAMES = ['Lavender', 'Dusk', 'Mercury', 'Deep sea', 'Candlelight', 'Rose', 'Forest', 'Ocean', 'Violet', 'Your own'];

it('is the cards it was when flat, and on a computer that can’t draw it', async () => {
  await open('flat');
  expect(group()).toBeNull();
  expect(screen.getByRole('button', { name: 'Dusk' }).getAttribute('aria-pressed')).toBe('false');
  expect(screen.getByLabelText('Your own colour')).toBeTruthy();
  cleanup();
  able.yes = false;
  await open('liquid');
  expect(group()).toBeNull();
});
it('has every colour by name, one of them picked and one stop for Tab', async () => {
  await open('poured');
  expect(drops().map((d) => d.textContent)).toEqual(NAMES);
  expect(picked()).toEqual(['Lavender']);
  expect(drops().filter((d) => d.tabIndex === 0)).toHaveLength(1);
  expect(group()!.querySelectorAll('canvas[aria-hidden="true"]')).toHaveLength(1);
  fireEvent.click(screen.getByRole('radio', { name: 'Forest' }));
  expect([picked(), localStorage.getItem('primnox.palette')]).toEqual([['Forest'], 'forest']);
});
it('is gone through with the arrows, round the end, and opens no picker on the way', async () => {
  const opened = vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => undefined);
  await open('liquid');
  fireEvent.keyDown(drops()[0], { key: 'ArrowRight' });
  expect([picked(), document.activeElement?.textContent]).toEqual([['Dusk'], 'Dusk']);
  fireEvent.keyDown(drops()[1], { key: 'Home' });
  fireEvent.keyDown(drops()[0], { key: 'ArrowLeft' });
  expect([picked(), opened.mock.calls.length]).toEqual([['Your own'], 0]);
  fireEvent.click(drops()[9]);
  expect(opened).toHaveBeenCalledTimes(1);
  opened.mockRestore();
});
it('takes any colour as your own, and says when it had to be moved', async () => {
  await open('liquid');
  const pick = async (hex: string) => { fireEvent.change(group()!.querySelector('input[type="color"]')!, { target: { value: hex } }); await act(async () => { await new Promise((r) => requestAnimationFrame(() => r(null))); }); };
  await pick('#000000');
  expect(picked()).toEqual(['Your own']);
  expect(screen.getByText(/Made a little lighter/)).toBeTruthy();
  // The drop is the colour the app turned, which can be seen, and not the black.
  expect(drops()[9].style.getPropertyValue('--drop')).not.toBe('#000000');
  await pick('#ffffff');
  expect(screen.getByText(/Made a little softer/)).toBeTruthy();
  // The same as Lavender: still only your own is picked.
  await pick('#8e95e1');
  expect(picked()).toEqual(['Your own']);
});
