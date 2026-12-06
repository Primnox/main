import { describe, expect, it } from 'vitest';
import type { CodeTurn, Item } from '../src/app/code/codeFold';
import { OUTPUT_LINES, fence, markdownFileName, sessionMarkdown } from '../src/app/code/sessionMarkdown';

const NOW = new Date('2026-12-06T10:30:00Z');
const S = { title: 'Fix login', folder: '/home/me/app', branch: 'main' };
const turn = (over: Partial<CodeTurn> = {}, items: Item[] = []): CodeTurn => ({
  id: 't', userText: 'Fix the bug', status: 'completed', items, error: null, startedAt: 0, ...over,
});

describe('a Code session as Markdown (tracker 9.15)', () => {
  it('has a title, the folder and branch, and each turn in order', () => {
    const md = sessionMarkdown(S, [
      turn({ userText: 'First' }, [{ k: 'text', text: 'One' }]),
      turn({ userText: 'Second' }, [{ k: 'text', text: 'Two' }]),
    ], NOW);
    expect(md.startsWith('# Fix login\n')).toBe(true);
    expect(md).toContain('Folder: `/home/me/app` · Branch: `main` · Exported 2026-12-06 10:30 UTC');
    expect(md.indexOf('## 1. You')).toBeLessThan(md.indexOf('## 2. You'));
    expect(md.indexOf('One')).toBeLessThan(md.indexOf('Two'));
  });

  it('an empty title or no branch still makes a sound header', () => {
    const md = sessionMarkdown({ title: '  ', folder: 'C:\\x', branch: null }, [], NOW);
    expect(md).toMatch(/^# Code session\n/);
    expect(md).not.toContain('Branch');
  });

  it('a multi-line prompt stays one quote', () => {
    const md = sessionMarkdown(S, [turn({ userText: 'line one\n\nline three' })], NOW);
    expect(md).toContain('> line one\n>\n> line three');
  });

  it('code holding ``` gets a longer fence so it cannot close the block', () => {
    const f = fence('a\n```\nb');
    expect(f.startsWith('````\n')).toBe(true);
    expect(f.endsWith('\n````')).toBe(true);
  });

  it('long tool output is cut, and says how much was cut', () => {
    const lines = Array.from({ length: OUTPUT_LINES + 5 }, (_, i) => `l${i}\n`);
    const md = sessionMarkdown(S, [turn({}, [{ k: 'tool', name: 'bash', args: { command: 'npm test' }, status: 'success', output: lines }])], NOW);
    expect(md).toContain('- **bash** `npm test`');
    expect(md).toContain(`l${OUTPUT_LINES - 1}`);
    expect(md).not.toContain(`l${OUTPUT_LINES}\n`);
    expect(md).toContain('… 5 more lines');
  });

  it('a diff is shown as a diff; a failed or running tool says so', () => {
    const md = sessionMarkdown(S, [turn({}, [
      { k: 'tool', name: 'edit', args: {}, status: 'error', path: 'a.ts', diff: '-x\n+y', output: [] },
      { k: 'tool', name: 'bash', args: { command: 'a\nb' }, status: 'running', output: [] },
    ])], NOW);
    expect(md).toContain('- **edit** `a.ts` — failed');
    expect(md).toContain('```diff\n-x\n+y\n```');
    expect(md).toContain('- **bash** `a b` — still running');
  });

  it('questions and permissions say how they were answered, including words and timeouts', () => {
    const q = (answered: string | null, answeredText?: string): Item => ({
      k: 'question', id: 'q', question: 'Which DB?', options: [{ id: 'pg', label: 'Postgres' }], answered, answeredText,
    });
    const md = sessionMarkdown(S, [turn({}, [
      q('pg'), q('__text__', 'SQLite please'), q('__timeout__'), q(null),
      { k: 'permission', id: 'p', action: 'Run npm install', detail: '', options: [], resolved: 'deny' },
      { k: 'permission', id: 'p2', action: 'Edit a.ts', detail: '', options: [{ id: 'allow_once', label: 'Allow once' }], resolved: 'allow_once' },
    ])], NOW);
    expect(md).toContain('> **Answer:** Postgres');
    expect(md).toContain('> **Answer:** “SQLite please”');
    expect(md).toContain('> **Answer:** No answer in time');
    expect(md).toContain('> **Answer:** not answered');
    expect(md).toContain('- Asked to **Run npm install** — not allowed');
    expect(md).toContain('- Asked to **Edit a.ts** — Allow once');
  });

  it('thinking is folded away, attachments are named, notes are quoted', () => {
    const md = sessionMarkdown(S, [turn({}, [
      { k: 'thinking', text: 'hmm' },
      { k: 'thinking', text: '   ' },
      { k: 'files', files: [{ id: 'f', name: 'shot.png', kind: 'image' }] },
      { k: 'note', id: 'n', text: 'use pnpm', delivered: false },
    ])], NOW);
    expect(md).toContain('<details><summary>Thinking</summary>\n\nhmm\n\n</details>');
    expect(md.match(/<details>/g)).toHaveLength(1);
    expect(md).toContain('Attached: `shot.png`');
    expect(md).toContain('> Sent while it worked (not delivered): use pnpm');
  });

  it('every way a turn can end is said', () => {
    const md = sessionMarkdown(S, [
      turn({ status: 'failed', error: { message: 'Model went away', retryable: true } }),
      turn({ status: 'cancelled' }),
      turn({ status: 'running' }),
      turn({ status: 'queued' }),
      turn({ status: 'completed' }),
    ], NOW);
    expect(md).toContain('**Stopped with an error:** Model went away');
    expect(md).toContain('_Stopped before it finished._');
    expect(md).toContain('_Still working when this was exported._');
    expect(md).toContain('_Not started yet when this was exported._');
    expect(md).toContain('_(no reply)_');
  });

  it('file names are safe on every system', () => {
    expect(markdownFileName('Fix: a/b <c>?')).toBe('Fix a b c.md');
    expect(markdownFileName('...')).toBe('Code session.md');
    expect(markdownFileName('')).toBe('Code session.md');
    expect(markdownFileName('x'.repeat(200))).toHaveLength(83);
    expect(markdownFileName('Ünïcode 修正')).toBe('Ünïcode 修正.md');
  });
});
