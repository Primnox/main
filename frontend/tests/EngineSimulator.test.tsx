/* Simulate on a lesson's own engine: what each control sends, and what is done
 * with the run that comes back. The runs themselves are the backend's tests. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider, sampleAvlLesson } from '@primnox/ui';
import { EngineSimulator } from '../src/app/views/study/EngineSimulator';
import type { SimulateEngine, SimulateInputs, SimulateRun } from '../src/lib/crs';

const frame = sampleAvlLesson.beats[2].frames[0];
const START: Record<SimulateEngine, SimulateInputs> = {
  avl: { ops: [['insert', 30]], balanced: true }, sorting: { array: [5, 2, 9], algorithm: 'insertion' }, search: { array: [2, 5, 9], target: 5 },
  linear: { kind: 'stack', ops: [['push', 'A']] },
  graph: { nodes: ['a', 'b', 'c'], edges: [['a', 'b']], directed: false, algorithm: 'bfs', start: 'a' },
  maths: { expression: 'x^2', stretch: 1, right: 0, up: 0 }, diagram: { removed: [] },
};
const made = (engine: SimulateEngine, inputs: SimulateInputs, over: Partial<SimulateRun> = {}): SimulateRun => ({
  engine, inputs, counts: [{ label: 'Levels', value: '2' }], table: [], note: '', goals: [{ id: 'double', text: 'Needs two rotations.', done: false }],
  frames: [{ frame, event: 'First.' }, { frame, event: 'Then this.' }, { frame, event: 'And this.' }], ...over,
});

let sent: (SimulateInputs | null)[] = [];
let reply: (inputs: SimulateInputs | null) => SimulateRun | string | Promise<SimulateRun>;
beforeEach(() => {
  sent = [];
  window.localStorage.clear();
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.stubGlobal('fetch', vi.fn(async (_url: string, init?: RequestInit) => {
    const { inputs } = JSON.parse(String(init?.body));
    sent.push(inputs);
    const out = await reply(inputs);
    const bad = typeof out === 'string';
    return new Response(JSON.stringify(bad ? { detail: out } : out), { status: bad ? 400 : 200, headers: { 'Content-Type': 'application/json' } });
  }));
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

const show = async (engine: SimulateEngine) => {
  reply = (inputs) => made(engine, inputs ?? START[engine]);
  render(<PrimnoxFluentProvider><EngineSimulator lessonId="ls_1" engine={engine} /></PrimnoxFluentProvider>);
  await screen.findByRole('button', { name: 'Start over' });
  expect(sent).toEqual([null]);
};
const click = async (name: string | RegExp, role = 'button') => {
  const before = sent.length;
  fireEvent.click(screen.getByRole(role, { name }));
  await waitFor(() => expect(sent.length).toBe(before + 1));
  await act(async () => undefined);
  return sent[sent.length - 1];
};
const type = (name: string, value: string) => fireEvent.change(screen.getByRole('textbox', { name }), { target: { value } });

describe('a run', () => {
  it('opens on how the lesson’s example ended, and plays a change from its beginning', async () => {
    await show('avl');
    expect(screen.getByText('And this.')).toBeInTheDocument();
    type('A key', '20');
    await click('Add it');
    expect(await screen.findByText('First.')).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(950));
    expect(screen.getByText('Then this.')).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(950));
    expect(screen.getByText('And this.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Play again' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Back' }));
    expect(screen.getByText('Then this.')).toBeInTheDocument();
  });

  it('what can’t be done is said, and the run before stays', async () => {
    await show('avl');
    reply = () => '30 is already in the tree. This tree keeps each key once.';
    type('A key', '30');
    await click('Add it');
    expect(await screen.findByRole('alert')).toHaveTextContent('30 is already in the tree.');
    expect(screen.getByText('And this.')).toBeInTheDocument();
  });

  it('a goal reached is ticked and stays so', async () => {
    await show('avl');
    const goals = screen.getByRole('list', { name: 'Can you…' });
    reply = (inputs) => made('avl', inputs!, { goals: [{ id: 'double', text: 'Needs two rotations.', done: true }] });
    await click('Undo');
    expect(await within(goals).findByRole('img', { name: 'Done' })).toBeInTheDocument();
    reply = (inputs) => made('avl', inputs ?? START.avl);
    await click('Start over');
    expect(within(goals).getByRole('img', { name: 'Done' })).toBeInTheDocument();
  });

  it('an answer to an older change doesn’t replace a newer one', async () => {
    await show('sorting');
    let late: (r: SimulateRun) => void = () => undefined;
    reply = () => new Promise((resolve) => { late = resolve; });
    await click('Merge', 'radio');
    const slow = late;
    reply = (inputs) => made('sorting', inputs!, { counts: [{ label: 'Comparisons', value: '7' }] });
    await click('Quick', 'radio');
    expect(await screen.findByText('7')).toBeInTheDocument();
    await act(async () => slow(made('sorting', { ...START.sorting, algorithm: 'merge' }, { counts: [{ label: 'Comparisons', value: '99' }] })));
    expect(screen.queryByText('99')).toBeNull();
  });

  it('a lesson that can’t be run says why', async () => {
    reply = () => 'This lesson has nothing to try out.';
    render(<PrimnoxFluentProvider><EngineSimulator lessonId="ls_1" engine="avl" /></PrimnoxFluentProvider>);
    expect(await screen.findByText('This lesson has nothing to try out.')).toBeInTheDocument();
  });
});

describe('the controls', () => {
  it('a tree: add, delete, undo, and balancing', async () => {
    await show('avl');
    expect(screen.getByRole('button', { name: 'Add it' })).toBeDisabled();
    type('A key', '7');
    expect(await click('Delete it')).toEqual({ ops: [['insert', 30], ['delete', 7]], balanced: true });
    expect(await click('Never rebalances', 'radio')).toMatchObject({ balanced: false });
  });

  it('a list: as typed, and nothing but numbers', async () => {
    await show('sorting');
    type('The list', '4, x');
    expect(screen.getByRole('button', { name: 'Sort it' })).toBeDisabled();
    expect(screen.getByText(/Use numbers with commas/)).toBeInTheDocument();
    type('The list', '4 1;3');
    expect(await click('Sort it')).toEqual({ array: [4, 1, 3], algorithm: 'insertion' });
  });

  it('a search: its list is put in order first', async () => {
    await show('search');
    type('Look for', '9');
    expect(await click('Search')).toEqual({ array: [2, 5, 9], target: 9 });
    type('The list', '8, 3, 5');
    expect(await click('Use this list')).toMatchObject({ array: [3, 5, 8] });
  });

  it('a stack: push and pop', async () => {
    await show('linear');
    type('Something to put in', 'B');
    expect(await click('Push')).toEqual({ kind: 'stack', ops: [['push', 'A'], ['push', 'B']] });
    expect(await click('Pop')).toMatchObject({ ops: [['push', 'A'], ['push', 'B'], ['pop', null]] });
  });

  it('a graph: another start, edges taken away and put in, a new node', async () => {
    await show('graph');
    expect(await click('Take the edge away')).toMatchObject({ edges: [] });
    expect(await click('Join them')).toMatchObject({ edges: [['a', 'b']] });
    expect(await click('Add node d')).toMatchObject({ nodes: ['a', 'b', 'c', 'd'] });
    expect(await click('Depth-first', 'radio')).toMatchObject({ algorithm: 'dfs' });
    fireEvent.click(screen.getByRole('button', { name: /^Node 20/ }));
    await waitFor(() => expect(sent[sent.length - 1]).toMatchObject({ start: expect.any(String) }));
  });

  it('a curve: sliding sends the place it stops at, not every one on the way', async () => {
    await show('maths');
    const up = screen.getByRole('slider', { name: 'Move it up' });
    for (const value of ['1', '2', '3']) fireEvent.change(up, { target: { value } });
    expect(sent).toHaveLength(1);
    await act(() => vi.advanceTimersByTimeAsync(200));
    expect(sent.slice(1)).toEqual([{ expression: 'x^2', stretch: 1, right: 0, up: 3 }]);
    type('The function', 'sin(x)');
    expect(await click('Draw it')).toEqual({ expression: 'sin(x)', stretch: 1, right: 0, up: 0 });
  });

  it('a diagram: a part is taken out and put back by clicking it', async () => {
    await show('diagram');
    const part = screen.getAllByRole('button', { name: /^Node/ })[0];
    fireEvent.click(part);
    await waitFor(() => expect(sent).toHaveLength(2));
    const gone = sent[1]!.removed!;
    expect(gone).toHaveLength(1);
    await act(async () => undefined);
    fireEvent.click(screen.getAllByRole('button', { name: /^Node/ })[0]);
    await waitFor(() => expect(sent[2]).toEqual({ removed: [] }));
  });
});
