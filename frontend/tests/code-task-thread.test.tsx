/* The task list under a running Code request as beads on a thread (Poured and Liquid). */
import { act, cleanup, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { showStyle } from '../src/app/appStyle';
import { TaskThread } from '../src/app/code/TaskThread';
import type { Task } from '../src/app/code/SessionPanes';

const drawn = vi.hoisted(() => ({ runs: [] as { id: number; way: string }[][] }));
vi.mock('../src/app/liquid/engine', () => ({ canPour: () => true, polish: () => true, thinking: () => true }));
vi.mock('../src/app/todo/Rail', () => ({ Rail: ({ beads, runs, moving }: { beads: { state: string }[]; runs: { current: { id: number; way: string }[] }; moving: boolean }) => { drawn.runs.push([...runs.current]); return <i data-testid="rail" data-states={beads.map((b) => b.state).join(' ')} data-moving={moving} />; } }));
beforeEach(() => { vi.useFakeTimers(); showStyle('liquid'); drawn.runs = []; });
afterEach(() => { cleanup(); vi.useRealTimers(); act(() => showStyle('flat')); });

const of = (...s: Task['status'][]): Task[] => s.map((status, i) => ({ text: `Task ${i + 1}`, status }));
const page = (tasks: Task[]) => <PrimnoxFluentProvider><TaskThread tasks={tasks} /></PrimnoxFluentProvider>;
const rail = () => screen.getByTestId('rail').dataset;

it('says how each one stands in words, and which is being worked on', () => {
  render(page(of('done', 'active', 'todo', 'dropped')));
  expect(screen.getAllByRole('listitem').map((l) => l.textContent)).toEqual(['Done: Task 1', 'Working on: Task 2', 'To do: Task 3', 'Not needed: Task 4']);
  expect(screen.getAllByRole('listitem').map((l) => l.getAttribute('aria-current'))).toEqual([null, 'step', null, null]);
  expect(rail()).toMatchObject({ states: 'done open open dropped', moving: 'false' });
});

it('sends a drop on to the next when one is done, and rests again', () => {
  const { rerender } = render(page(of('active', 'todo', 'todo')));
  rerender(page(of('done', 'active', 'todo')));
  expect(rail()).toMatchObject({ states: 'done open open', moving: 'true' });
  expect(drawn.runs.at(-1)).toMatchObject([{ id: 1, way: 'next' }]);
  act(() => { vi.advanceTimersByTime(4000); });
  expect(rail().moving).toBe('false');
  // The clock beside it hands over the same list again each second.
  rerender(page(of('done', 'active', 'todo')));
  expect(rail().moving).toBe('false');
});

it('sends one drop when several are done at once, and none from the last or for another list', () => {
  const { rerender } = render(page(of('active', 'todo', 'todo', 'todo')));
  rerender(page(of('done', 'done', 'done', 'active')));
  expect(drawn.runs.at(-1)).toMatchObject([{ id: 3, way: 'next' }]);
  act(() => { vi.advanceTimersByTime(4000); });
  rerender(page(of('done', 'done', 'done', 'done')));
  expect(rail().moving).toBe('false');
  rerender(page(of('done', 'active')));
  expect(rail().moving).toBe('false');
});
