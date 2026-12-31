/* The line that says what is being done (app/WorkLine.tsx), and the sentence it leaves behind. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { WorkMark } from '@primnox/ui';
import { HOLD_MS, StepsDone, WorkLine } from '../src/app/WorkLine';
import { stepsSaid } from '../src/lib/stepsSaid';

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());
const words = () => screen.getByRole('status').textContent;
const shape = () => document.querySelector<HTMLElement>('.pnx-wm')?.dataset.kind;
const pass = (ms: number) => act(() => { vi.advanceTimersByTime(ms); });

describe('the line', () => {
  it('changes its words and its mark together, and holds each long enough to read', () => {
    const at = (label: string, kind: 'think' | 'look' | 'read') => <WorkLine mark={<WorkMark kind={kind} />} label={label} secs={0} />;
    const { rerender } = render(at('Thinking…', 'think'));
    rerender(at('Searching the web…', 'look'));
    expect([words(), shape()]).toEqual(['Searching the web…', 'look']);
    rerender(at('Reading example.com…', 'read'));
    expect([words(), shape()]).toEqual(['Searching the web…', 'look']);
    pass(HOLD_MS);
    expect([words(), shape()]).toEqual(['Reading example.com…', 'read']);
  });
  it('never flashes "Running a tool…" when the real step follows at once, but says it if none does', () => {
    const { rerender } = render(<WorkLine mark={null} label="Thinking…" secs={0} />);
    rerender(<WorkLine mark={null} label="Running a tool…" vague secs={0} />);
    pass(HOLD_MS / 2);
    rerender(<WorkLine mark={null} label="Checking memory…" secs={0} />);
    expect(words()).toBe('Checking memory…');
    rerender(<WorkLine mark={null} label="Running a tool…" vague secs={0} />);
    pass(HOLD_MS);
    expect(words()).toBe('Running a tool…');
  });
  it('leaves the words before out of what is read or found, and the clock out of what is announced', () => {
    const { rerender } = render(<WorkLine mark={null} label="Thinking…" secs={3} />);
    rerender(<WorkLine mark={null} label="Checking memory…" secs={72} />);
    expect(screen.queryByText('Thinking…')).toBeNull();
    expect(words()).toBe('Checking memory…');
    expect(screen.getByText('1m 12s').closest('[aria-hidden="true"]')).not.toBeNull();
  });
  it('is a button only when there are steps to open', () => {
    const { rerender } = render(<WorkLine mark={null} label="Thinking…" secs={0} />);
    expect(screen.queryByRole('button')).toBeNull();
    rerender(<WorkLine mark={null} label="Thinking…" secs={0} steps={<p>Checked memory</p>} />);
    const line = screen.getByRole('button', { name: 'Thinking… Show the steps' });
    const fold = screen.getByText('Checked memory').closest('.pnx-work-fold')!;
    expect(fold.hasAttribute('inert')).toBe(true);
    fireEvent.click(line);
    expect(line.getAttribute('aria-expanded')).toBe('true');
    expect(fold.hasAttribute('inert')).toBe(false);
  });
});

describe('what was done', () => {
  const step = (name: string, status = 'done') => ({ name, status });
  it('is one sentence, and what failed is not counted as done', () => {
    expect(stepsSaid([step('web_search'), step('web_search'), step('read_page'), step('recall_memory')])).toBe('Searched the web twice, read 1 page, checked memory');
    expect(stepsSaid([step('draw'), step('system_info'), step('ask')])).toBe('Did 3 steps');
    expect(stepsSaid([step('run_python'), step('draw'), step('read_file', 'error')])).toBe('Ran code, 1 more step, 1 didn’t finish');
    expect(stepsSaid([step('fetch_url'), step('recall_memory'), { ...step('remember', 'error'), code: 'ask_first' }])).toBe('Read 1 page, checked memory, 1 not saved');
  });
  it('opens on its steps', () => {
    render(<StepsDone said="Did 3 steps"><p>Drew it</p></StepsDone>);
    fireEvent.click(screen.getByRole('button', { name: 'Did 3 steps' }));
    expect(screen.getByText('Drew it').closest('.pnx-work-fold')!.hasAttribute('inert')).toBe(false);
  });
});
