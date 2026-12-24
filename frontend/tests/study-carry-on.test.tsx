/* Lessons in Poured and Liquid: the lesson to carry on with is a tile. In Flat it is the card it was. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, expect, it, vi } from 'vitest';
import { showStyle } from '../src/app/appStyle';
import { StudyHome } from '../src/app/views/study/StudyHome';
import type { LessonSummary } from '../src/lib/crs';

const able = vi.hoisted(() => ({ yes: true }));
vi.mock('../src/app/liquid/engine', () => ({
  SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => able.yes,
  liquid: () => ({ ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }), polish: () => true, thinking: () => true,
}));
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
afterEach(() => { cleanup(); vi.unstubAllGlobals(); act(() => showStyle('flat')); able.yes = true; localStorage.clear(); });

const lesson = (over: Partial<LessonSummary>): LessonSummary => ({
  id: 'a', title: 'Why is the sky blue?', topic: '', depth: 'beginner', style: 'clean', status: 'ready', current_step: 2, beats: 6, reason: null, engine: 'diagram',
  minutes_left: 3, predictions: 0, answered: 0, right: 0, missed_steps: [], waiting_at_prediction: false, course_id: null, created_at: 1, updated_at: 1, ...over,
});
const show = (style: 'flat' | 'poured' | 'liquid', over: Partial<LessonSummary> = {}) => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ stored: { 'look.style': style } }))));
  act(() => showStyle(style));
  const [onOpen, onNew] = [vi.fn(), vi.fn()];
  render(<PrimnoxFluentProvider><StudyHome rows={[lesson(over)]} recentAnswers={[]} continueDetail={null} onOpen={onOpen} onNew={onNew} /></PrimnoxFluentProvider>);
  return { onOpen, onNew, here: within(screen.getByRole('region', { name: 'Continue' })) };
};
const beads = () => [document.querySelectorAll('.pnx-carry-beads i').length, document.querySelectorAll('.pnx-carry-beads i[data-done]').length];

it.each(['poured', 'liquid'] as const)('%s: a tile that says where you stopped, and carries on', (style) => {
  const { here, onOpen, onNew } = show(style, { waiting_at_prediction: true });
  expect(here.getByRole('heading', { name: 'Why is the sky blue?' })).toBeInTheDocument();
  expect(here.getByText('You stopped at step 3 of 6, just before a prediction.')).toBeInTheDocument();
  expect(beads()).toEqual([6, 3]);
  fireEvent.click(here.getByRole('button', { name: 'Carry on' }));
  expect(onOpen).toHaveBeenCalledWith('a');
  fireEvent.click(here.getByRole('button', { name: 'Start a new lesson' }));
  expect(onNew).toHaveBeenCalled();
});
it('has a bead for each of thirty steps, and for only one', () => {
  show('liquid', { beats: 30, current_step: 11 });
  expect(beads()).toEqual([30, 12]);
  cleanup();
  show('liquid', { beats: 1, current_step: 0, waiting_at_prediction: true });
  expect(beads()).toEqual([1, 1]);
});
it('is the card it was when flat, or where it cannot be drawn', () => {
  expect(show('flat').here.getByRole('button', { name: 'Resume lesson' })).toBeInTheDocument();
  cleanup();
  able.yes = false;
  expect(show('liquid').here.getByRole('button', { name: 'Resume lesson' })).toBeInTheDocument();
  expect(document.querySelector('.pnx-carry')).toBeNull();
});
