import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { glide, settleGlide } from '../src/lib/morph';

/* The browser holds a glide's change until it has a picture of the old screen. */
let pictureTaken: (() => void)[];
beforeEach(() => {
  pictureTaken = [];
  (document as unknown as { startViewTransition: unknown }).startViewTransition = (update: () => void) => {
    pictureTaken.push(update);
    return { ready: Promise.resolve(), finished: Promise.resolve() };
  };
});
afterEach(() => {
  delete (document as unknown as { startViewTransition?: unknown }).startViewTransition;
  vi.restoreAllMocks();
});
const picture = () => pictureTaken.splice(0).forEach((f) => f());

it('what is done straight away is not undone by a glide still waiting', () => {
  const seen: string[] = [];
  glide(() => seen.push('library'));
  expect(seen).toEqual([]);
  settleGlide(); // as navigate() and a shortcut do first
  seen.push('new chat');
  picture();
  expect(seen).toEqual(['library', 'new chat']);
});

it('two glides land in the order they were asked for, each once', () => {
  const seen: string[] = [];
  glide(() => seen.push('one'));
  glide(() => seen.push('two'));
  picture();
  settleGlide();
  expect(seen).toEqual(['one', 'two']);
});

it('an older glide landing does not lose sight of a newer one', () => {
  const seen: string[] = [];
  glide(() => seen.push('one'));
  glide(() => seen.push('two'));
  pictureTaken.shift()!();
  settleGlide();
  seen.push('three');
  picture();
  expect(seen).toEqual(['one', 'two', 'three']);
});
