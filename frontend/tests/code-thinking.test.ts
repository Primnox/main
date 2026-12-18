import { describe, expect, it } from 'vitest';
import { diffCounts, turnChanges } from '../src/app/code/turnChanges';
import { hunkLabel } from '../src/app/code/CodeParts';
import { stripToolEcho } from '../src/app/code/echo';
import { emptyCode, foldAllowed, foldCode, foldExploration, gatherThinking, type Item } from '../src/app/code/codeFold';

const think = (text: string): Item => ({ k: 'thinking', text });
const say = (text: string): Item => ({ k: 'text', text });
const read = (path: string): Item => ({ k: 'tool', id: path, name: 'code_read', args: { path }, status: 'success' }) as Item;

describe('thinking in a Code request', () => {
  it('is gathered into one, in order, out of the steps', () => {
    const { items, thoughts } = gatherThinking([think('First.'), read('a.ts'), think('  '), say('Done.'), think('Second.')]);
    expect(thoughts).toBe('First.\n\nSecond.');
    expect(items).toEqual([read('a.ts'), say('Done.')]);
  });

  it('is nothing when there was none', () => {
    expect(gatherThinking([say('Hi.')]).thoughts).toBe('');
  });

  it('no longer keeps look-around steps from folding together', () => {
    const { items } = gatherThinking([read('a.ts'), think('Hm.'), read('b.ts'), think('Ah.'), read('c.ts')]);
    expect(foldExploration(items).map((e) => e.kind)).toEqual(['explored']);
  });

  it('folds mapping the project in with the rest of the looking around', () => {
    const map = { k: 'tool', id: 'm', name: 'code_map', args: {}, status: 'success' } as Item;
    const out = foldExploration([read('a.ts'), map, read('b.ts')]);
    expect(out).toHaveLength(1);
    expect(out[0].kind === 'explored' && out[0].summary).toBe('Mapped the project, read 2 files');
  });

  it('is not split by a text that draws nothing', () => {
    expect(foldExploration([read('a.ts'), say('```'), read('b.ts'), say(' '), read('c.ts')]).map((e) => e.kind)).toEqual(['explored']);
  });
});

const allowed = (resolved: string | null, action = 'code_run'): Item => ({ k: 'permission', id: 'p', action, detail: '', options: [], resolved });
const run = { k: 'tool', id: 'r', name: 'code_run', args: {}, status: 'success' } as Item;

describe('approvals in a Code request', () => {
  it('fold a one-off yes into the step it let run', () => {
    expect(foldAllowed([allowed('allow_once'), say('```'), run])).toEqual([say('```'), run]);
    expect(foldAllowed([allowed('allow_turn'), run])).toEqual([run]);
    const note = { k: 'note', text: 'Pause a sec?', delivered: true } as Item;
    expect(foldAllowed([allowed('allow_once'), note, run])).toEqual([note, run]);
  });

  it('keep a rule, a no, and a yes whose step never came', () => {
    for (const items of [[allowed('allow_always'), run], [allowed('deny'), say('Fine.')], [allowed('allow_once'), say('Stopped.')], [allowed('allow_once', 'code_edit'), run]])
      expect(foldAllowed(items)).toEqual(items);
  });

  it('keep a question still waiting for you', () => {
    const items = [allowed(null), run];
    expect(foldAllowed(items)).toEqual(items);
  });
});

describe('artifacts in a Code session', () => {
  const ev = (kind: string, payload: Record<string, unknown>, turn_id: string | null = 't1', sequence = 1) =>
    ({ kind, payload, turn_id, sequence, conversation_id: 'c', ts: 1 }) as never;
  const made = () =>
    [ev('turn.created', { user_message: { text: 'Draw it' } }), ev('artifact.created', { artifact_id: 'a1', title: 'Plan', kind: 'svg', version: 1 }, 't1', 2)].reduce(foldCode, emptyCode());

  it('loses the card of one deleted elsewhere', () => {
    const s = foldCode(made(), ev('artifact.deleted', { artifact_id: 'a1', title: 'Plan' }, null, 3));
    expect(s.turns[0].items.some((it) => it.k === 'artifact')).toBe(false);
  });

  it('takes the new name of one renamed elsewhere', () => {
    const s = foldCode(made(), ev('artifact.updated', { artifact_id: 'a1', title: 'Floor plan', change: 'renamed' }, null, 3));
    expect(s.turns[0].items.find((it) => it.k === 'artifact')).toMatchObject({ title: 'Floor plan' });
  });
});

describe('what a Code request shows', () => {
  it('counts a new file from its diff', () => {
    expect(diffCounts('--- a\n+++ b\n@@ -0,0 +1,2 @@\n+one\n+two')).toEqual({ added: 2, removed: 0 });
    expect(diffCounts('')).toBeNull();
  });

  it('lists the biggest change first, and a write with its lines', () => {
    const write = { k: 'tool', id: 'w', name: 'code_write', args: { path: 'a.json' }, status: 'success', summary: 'Wrote 2 lines', diff: '@@ -0,0 +1,2 @@\n+{\n+}' } as Item;
    const edit = { k: 'tool', id: 'e', name: 'code_edit', args: { path: 'b.ts' }, status: 'success', summary: '+9 −3' } as Item;
    expect(turnChanges([write, edit]).files).toEqual([
      { path: 'b.ts', added: 9, removed: 3 },
      { path: 'a.json', added: 2, removed: 0 },
    ]);
  });

  it('labels a hunk by its lines', () => {
    expect(hunkLabel('@@ -57,7 +56,7 @@ function onKey')).toBe('Lines 56–62 · function onKey');
    expect(hunkLabel('@@ -3 +3 @@')).toBe('Line 3');
    expect(hunkLabel('not a hunk')).toBe('not a hunk');
  });

  it('does not show tool-result wording the model wrote back', () => {
    const echoed = 'User: Tool code_write completed successfully.\nSummary: Created src/a.tsx (200 lines)\nIf the task needs another step, send the next';
    expect(stripToolEcho(echoed)).toBe('');
    expect(stripToolEcho(`Done.\n\n${echoed}\n\nNext I will wire the player.`)).toBe('Done.\n\nNext I will wire the player.');
    expect(stripToolEcho('The summary: it works.')).toBe('The summary: it works.');
  });
});
