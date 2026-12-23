import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { fireEvent, render, screen } from '@testing-library/react';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import type { CodeTurn, Item } from '../src/app/code/codeFold';
import { TurnBlock } from '../src/app/views/CodeView';

/* "Messy, unreadable, a user wouldn't understand what's going on" (the owner, 2026-12-23): every step, diff and
   remark was drawn one under another. A request is now one line about the work, and what is for the reader. */
beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as unknown as typeof ResizeObserver;
});
const DIFF = '--- a/src/a.css\n+++ b/src/a.css\n@@ -1,1 +1,2 @@\n one\n+secretly added line\n';
const did: Item[] = [
  { k: 'text', text: 'I will look at the page first.' },
  { k: 'tool', name: 'code_read', args: { path: 'src/a.css' }, status: 'success', output: [], summary: 'Read src/a.css (lines 1–9)' },
  { k: 'tool', name: 'code_edit', args: { path: 'src/a.css' }, status: 'success', output: [], summary: 'Edited src/a.css (+1 −0)', diff: DIFF },
  { k: 'tool', name: 'code_run', args: { command: 'node --test', description: 'Run the tests' }, status: 'success', output: ['ok'], summary: 'exit 0 · 0.2s' },
];
const show = (items: Item[], status = 'completed', more = {}) => {
  const turn: CodeTurn = { id: 't1', userText: 'Add a dark mode', status, items, error: null, startedAt: 0 };
  return render(
    <FluentProvider theme={webLightTheme}>
      <TurnBlock turn={turn} onAnswer={vi.fn(async () => undefined)} onRetry={vi.fn()} onComment={vi.fn()} onOpenFile={vi.fn()} onOpenArtifact={vi.fn()} activeArtifact={null} {...more} />
    </FluentProvider>,
  );
};
const line = () => screen.getByRole('button', { name: /Read a\.css, changed a\.css and ran the tests/ });

describe('a request in Code', () => {
  it('is one line about the work and the answer; the steps are there when the line is opened', () => {
    show([...did, { k: 'text', text: 'Dark mode is in Settings.' }]);
    expect(line()).toHaveAttribute('aria-expanded', 'false');
    expect(screen.getByText('Dark mode is in Settings.').closest('[aria-hidden="true"]')).toBeNull();
    for (const put of ['I will look at the page first.', 'Changed a.css', 'Ran the tests']) expect(screen.getByText(put).closest('[aria-hidden="true"]'), put).not.toBeNull();
    expect(screen.queryByText(/exit 0|secretly added line/)).toBeNull();
    fireEvent.click(line());
    expect(screen.getByText('Changed a.css').closest('[aria-hidden="true"]')).toBeNull();
    fireEvent.click(screen.getByText('Changed a.css'));
    expect(screen.getByText(/secretly added line/)).toBeInTheDocument();
  });

  it('never puts away what needs an answer, nor the last thing it said while it works', () => {
    show([...did, { k: 'permission', id: 'j1', action: 'code_run', detail: '', code: 'npm run deploy', options: [{ id: 'allow_once', label: 'Run' }], resolved: null }], 'running');
    expect(screen.getByRole('button', { name: 'Run' })).toBeVisible();
    expect(screen.getByText('I will look at the page first.').closest('[aria-hidden="true"]')).toBeNull();
  });

  it('says what you said no to', () => {
    show([{ k: 'permission', id: 'j2', action: 'code_run', detail: 'Run this command in the project folder: Delete the old folders', code: 'rm -r old', options: [], resolved: 'deny' }, { k: 'text', text: 'All right.' }]);
    expect(screen.getByText(/You said no · Delete the old folders/)).toBeVisible();
  });

  it('opens every request for who asked to see each step', () => {
    show([...did, { k: 'text', text: 'Done.' }], 'completed', { everyStep: true });
    expect(line()).toHaveAttribute('aria-expanded', 'true');
  });
});
