import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { codeMoodFor, TurnLoader, WaveBar, SkeletonRows } from '@primnox/ui';
import { readingFacts, type Item, type ToolItem } from '../src/app/code/codeFold';

const tool = (name: string, status: ToolItem['status'], args: Record<string, unknown> = {}): ToolItem => ({
  k: 'tool',
  name,
  status,
  args,
  output: [],
});

describe('reading-code mood (the user picked a mood per situation)', () => {
  it('is focused for a single read', () => {
    expect(codeMoodFor(readingFacts([tool('code_read', 'running', { path: 'a.py' })])!)).toBe('focused');
  });

  it('is curious while searching or listing', () => {
    expect(codeMoodFor(readingFacts([tool('code_search', 'running', { pattern: 'foo' })])!)).toBe('curious');
    expect(codeMoodFor(readingFacts([tool('code_list', 'running', { path: '.' })])!)).toBe('curious');
  });

  it('is investigating right after a command failed', () => {
    const items: Item[] = [tool('code_run', 'error', { command: 'pytest' }), tool('code_read', 'running', { path: 'a.py' })];
    expect(codeMoodFor(readingFacts(items)!)).toBe('investigating');
  });

  it('is satisfied when reading back a file it just changed', () => {
    const items: Item[] = [tool('code_edit', 'success', { path: 'a.py' }), tool('code_read', 'running', { path: 'a.py' })];
    expect(codeMoodFor(readingFacts(items)!)).toBe('satisfied');
  });

  it('is eager on the third read in a row', () => {
    const items: Item[] = [
      tool('code_read', 'success', { path: 'a.py' }),
      tool('code_read', 'success', { path: 'b.py' }),
      tool('code_read', 'running', { path: 'c.py' }),
    ];
    expect(codeMoodFor(readingFacts(items)!)).toBe('eager');
  });

  it('a passing command before the read is not a failure to investigate', () => {
    const items: Item[] = [tool('code_run', 'success', { command: 'pytest' }), tool('code_read', 'running', { path: 'a.py' })];
    expect(codeMoodFor(readingFacts(items)!)).toBe('focused');
  });

  it('gives no mood when the running step is not a read, or nothing runs', () => {
    expect(readingFacts([tool('code_run', 'running', { command: 'ls' })])).toBeNull();
    expect(readingFacts([tool('code_read', 'success', { path: 'a.py' })])).toBeNull();
    expect(readingFacts([])).toBeNull();
  });
});

describe('a reply stage has its own loader', () => {
  const loaderFor = (status: string) =>
    [...render(<TurnLoader status={status} />).container.querySelectorAll('.pnx-ld')]
      .flatMap((e) => [...e.classList])
      .find((c) => c.startsWith('pnx-ld-') && c !== 'pnx-ld-scaled') ?? null;

  it('queued, gathering, thinking and a tool each look different', () => {
    expect(loaderFor('queued')).toBe('pnx-ld-queued');
    expect(loaderFor('building_context')).toBe('pnx-ld-gather');
    expect(loaderFor('thinking')).toBe('pnx-ld-think');
    expect(loaderFor('tool_running')).toBe('pnx-ld-tool');
  });

  it('writing and waiting for you draw nothing here (caret and question drop instead)', () => {
    expect(loaderFor('streaming')).toBeNull();
    expect(loaderFor('awaiting_input')).toBeNull();
  });
});

describe('progress only claims a number it knows', () => {
  it('a known download says its percentage', () => {
    const { getByRole } = render(<WaveBar percent={42.4} label="Downloading" />);
    expect(getByRole('progressbar')).toHaveAttribute('aria-valuenow', '42');
  });

  it('an unknown size has no number', () => {
    const { getByRole } = render(<WaveBar percent={null} label="Downloading" />);
    expect(getByRole('progressbar')).not.toHaveAttribute('aria-valuenow');
  });

  it('placeholder rows are announced as loading', () => {
    const { getByRole } = render(<SkeletonRows rows={2} label="Loading files…" />);
    expect(getByRole('progressbar', { name: 'Loading files…' })).toBeInTheDocument();
  });
});
