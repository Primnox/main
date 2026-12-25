import { describe, expect, it } from 'vitest';
import type { Item, ToolItem } from '../src/app/code/codeFold';
import { cameBackWrong, commandFor, past, stepSaid, workSaid } from '../src/app/code/plainWords';

const tool = (name: string, args: Record<string, unknown> = {}, more: Partial<ToolItem> = {}): ToolItem => ({ k: 'tool', name, args, status: 'success', output: [], summary: '', ...more }) as ToolItem;

describe('what Code did, in words anybody follows', () => {
  it('says each step as a sentence, without paths, patterns or exit codes', () => {
    expect(stepSaid(tool('code_read', { path: 'src/app/app.css' }))).toBe('Read app.css');
    expect(stepSaid(tool('code_edit', { path: 'src\\settings.js' }))).toBe('Changed settings.js');
    expect(stepSaid(tool('code_write', { path: 'src/theme.js' }, { summary: 'Created src/theme.js (10 lines)' }))).toBe('Made theme.js');
    expect(stepSaid(tool('code_write', { path: 'src/theme.js' }, { summary: 'Rewrote src/theme.js (+2 −1)' }))).toBe('Rewrote theme.js');
    expect(stepSaid(tool('code_search', { pattern: 'settings|theme' }))).toBe('Looked for “settings” or “theme”');
    expect(stepSaid(tool('code_search', { pattern: '^export (const|let)' }))).toBe('Searched the project');
    expect(stepSaid(tool('code_run', { command: 'node --test', description: 'Run the tests.' }))).toBe('Ran the tests');
    expect(stepSaid(tool('code_run', { command: 'npm install left-pad' }))).toBe('Installed what the project needs');
    expect(stepSaid(tool('code_run', { command: 'Get-ChildItem | Select Name' }))).toBe('Ran a command');
    expect(stepSaid(tool('artifact_create', { title: 'Corner shop' }))).toBe('Made “Corner shop”');
  });

  it('puts a whole request in one line', () => {
    const items: Item[] = [
      tool('code_list', { path: '.' }), tool('code_read', { path: 'a.css' }), tool('code_read', { path: 'b.js' }), tool('code_read', { path: 'a.css' }),
      tool('code_plan', { steps: '- [ ] x' }), tool('code_edit', { path: 'a.css' }), tool('code_write', { path: 'c.js' }, { summary: 'Created c.js (3 lines)' }), tool('code_edit', { path: 'c.js' }),
      tool('code_run', { command: 'x', description: 'Run the tests' }),
    ];
    expect(workSaid(items)).toBe('Read 2 files, changed 2 and ran the tests');
    expect(workSaid([tool('code_search', { pattern: 'total' })])).toBe('Looked through the project');
    expect(workSaid([tool('code_edit', { path: 'src/a.css' }), tool('code_run', { command: 'a' }, { status: 'error' })])).toBe('Changed a.css · one step didn’t work');
    expect(workSaid([tool('code_run', { command: 'x' }, { status: 'error' })])).toBe('One step didn’t work');
    // A test that fails did run, and while the work goes on it is no bad news.
    const failed = tool('code_run', { command: 'x', description: 'Run the tests' }, { status: 'error', summary: 'exit 1 · 2.0s' });
    expect(workSaid([failed])).toBe('Ran the tests · the last command ended with a problem');
    expect(workSaid([failed], true)).toBe('Ran the tests');
    expect(workSaid([tool('code_read', { path: 'x' }, { status: 'error' })], true)).toBe('Looking into it');
    expect(workSaid([{ k: 'thinking', text: 'hm' } as Item])).toBe('Thought about it');
    expect(workSaid([])).toBe('');
  });

  it('knows its verbs, and leaves what is no verb alone', () => {
    expect(['Build the site', 'Stop the server', 'Try again', 'Create a table', 'Verify it', 'Production build', 'npm ci'].map(past)).toEqual(['Built the site', 'Stopped the server', 'Tried again', 'Created a table', 'Verified it', 'Production build', 'npm ci']);
    expect(commandFor({ args: { command: 'git commit -m "x"' } })).toBe('Save the changes in Git');
  });

  it('tells a command that came back wrong from one that worked', () => {
    expect([cameBackWrong(tool('code_run', {}, { summary: 'exit 1 · 0.2s' })), cameBackWrong(tool('code_run', {}, { summary: 'exit 0 · 0.2s' }))]).toEqual([true, false]);
  });
});
