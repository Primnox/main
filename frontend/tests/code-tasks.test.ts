import { describe, expect, it } from 'vitest';
import { checklistIn, latestTasks, parseSteps, tally } from '../src/app/code/SessionPanes';
import { emptyCode, foldCode } from '../src/app/code/codeFold';
import { ApiError } from '../src/lib/crs';
import { codeError } from '../src/app/code/errors';

const ev = (kind: string, payload: Record<string, unknown>, turn_id = 't1', sequence = 1) =>
  ({ kind, payload, turn_id, sequence, conversation_id: 'c', ts: 1 }) as any;

describe('the Code task list', () => {
  it('reads checklist lines the way the backend does', () => {
    expect(parseSteps('- [x] Read\n- [~] Fix\n- [ ] Test')).toEqual([
      { text: 'Read', status: 'done' },
      { text: 'Fix', status: 'active' },
      { text: 'Test', status: 'todo' },
    ]);
    expect(parseSteps([{ text: 'a', status: 'in_progress' }, 'b'])).toEqual([
      { text: 'a', status: 'active' },
      { text: 'b', status: 'todo' },
    ]);
  });

  it('finds a plan written in a reply, but not a lone checkbox', () => {
    expect(checklistIn('## Plan\n- [ ] One\n- [ ] Two')).toHaveLength(2);
    expect(checklistIn('- [ ] only one')).toHaveLength(0);
  });

  it('prefers the newest code_plan call', () => {
    let s = foldCode(emptyCode(), ev('turn.created', { user_message: { text: 'go' } }));
    s = foldCode(s, ev('tool.call', { name: 'code_plan', arguments: { steps: '- [ ] A\n- [ ] B' }, job_id: 'j1' }, 't1', 2));
    s = foldCode(s, ev('tool.result', { name: 'code_plan', status: 'success', job_id: 'j1' }, 't1', 3));
    s = foldCode(s, ev('tool.call', { name: 'code_plan', arguments: { steps: '- [x] A\n- [~] B' }, job_id: 'j2' }, 't1', 4));
    const found = latestTasks(s.turns);
    expect(found?.tasks.map((t) => t.status)).toEqual(['done', 'active']);
  });
});

describe('a step on the list', () => {
  const list = (sent: string, steps?: { text: string; status: string }[]) => {
    let s = foldCode(emptyCode(), ev('turn.created', { user_message: { text: 'go' } }));
    s = foldCode(s, ev('tool.call', { name: 'code_plan', arguments: { steps: sent }, job_id: 'j1' }, 't1', 2));
    return latestTasks(foldCode(s, ev('tool.result', { name: 'code_plan', status: 'success', job_id: 'j1', ...(steps ? { steps } : {}) }, 't1', 3)).turns);
  };

  it('can be dropped, with why, and is then neither done nor left', () => {
    const tasks = parseSteps('- [x] Fix\n- [-] Migrate (nothing to move)\n- [ ] Test');
    expect(tasks[1]).toEqual({ text: 'Migrate (nothing to move)', status: 'dropped' });
    expect(tally(tasks)).toEqual({ done: 1, of: 2, open: [{ text: 'Test', status: 'todo' }] });
  });

  it('is shown as the service keeps it, with what the model left off put back', () => {
    const found = list('- [x] Fix', [{ text: 'Fix', status: 'done' }, { text: 'Update the docs', status: 'todo' }]);
    expect(found?.kept).toBe(true);
    expect(tally(found!.tasks).open.map((t) => t.text)).toEqual(['Update the docs']);
    // A list from before it was kept says nothing about what is left: models forgot to tick the last step.
    expect(list('- [x] Fix\n- [ ] Test')?.kept).toBeUndefined();
  });
});

describe('steering notes', () => {
  it('appear once and are marked read when delivered', () => {
    let s = foldCode(emptyCode(), ev('turn.created', { user_message: { text: 'go' } }));
    s = foldCode(s, ev('turn.note', { note_id: 'n1', text: 'shorter', status: 'pending' }, 't1', 2));
    s = foldCode(s, ev('turn.note', { note_id: 'n1', text: 'shorter', status: 'delivered' }, 't1', 3));
    const notes = s.turns[0].items.filter((i) => i.k === 'note');
    expect(notes).toEqual([{ k: 'note', id: 'n1', text: 'shorter', delivered: true }]);
  });
});

describe('codeError', () => {
  it("keeps the backend's own sentence for a refused request", () => {
    expect(codeError(new ApiError('C:\\nope does not exist.', 400, null))).toBe('C:\\nope does not exist.');
    expect(codeError(new ApiError('400 Bad Request', 400, null))).not.toContain('400');
  });
});

describe('the browser pane', () => {
  it('offers local addresses the session printed, newest first', async () => {
    const { localUrlsIn } = await import('../src/app/code/SessionExtras');
    let s = foldCode(emptyCode(), ev('turn.created', { user_message: { text: 'go' } }));
    s = foldCode(s, ev('tool.call', { name: 'code_run', arguments: { command: 'npm run dev' }, job_id: 'j' }, 't1', 2));
    s = foldCode(s, ev('code.output', { name: 'code_run', line: '  Local:   http://localhost:5173/' }, 't1', 3));
    expect(localUrlsIn(s.turns, ['Serving on http://0.0.0.0:8000.'])).toEqual(['http://localhost:5173/', 'http://localhost:8000']);
  });
});

describe('the Code context meter', () => {
  it('keeps the newest context reading of the session', async () => {
    const { latestContext } = await import('../src/app/code/codeFold');
    let s = foldCode(emptyCode(), ev('turn.created', { user_message: { text: 'a' } }, 't1', 1));
    s = foldCode(s, ev('context.used', { tokens: 1000, budget: 8000, dropped_turns: 0 }, 't1', 2));
    s = foldCode(s, ev('turn.created', { user_message: { text: 'b' } }, 't2', 3));
    expect(latestContext(s.turns)).toEqual({ tokens: 1000, budget: 8000, dropped: 0, summarized: 0 });
    s = foldCode(s, ev('context.used', { tokens: 7900, budget: 8000, dropped_turns: 2, summarized_turns: 5 }, 't2', 4));
    expect(latestContext(s.turns)).toEqual({ tokens: 7900, budget: 8000, dropped: 2, summarized: 5 });
    // From a backend from before summaries, or a nonsense value: none.
    s = foldCode(s, ev('context.used', { tokens: 7000, budget: 8000, dropped_turns: 1, summarized_turns: -3 }, 't2', 5));
    expect(latestContext(s.turns)?.summarized).toBe(0);
    // A reading with no window to compare against is ignored, not shown as 0%.
    s = foldCode(s, ev('context.used', { tokens: 5, budget: 0 }, 't2', 6));
    expect(latestContext(s.turns)?.tokens).toBe(7000);
  });
});

describe('a finished request folds its exploring', () => {
  const tool = (name: string, args: Record<string, unknown> = {}, status = 'success') =>
    ({ k: 'tool', name, args, status, output: [] }) as any;

  it('folds three or more reads and searches into one row, and keeps the edit', async () => {
    const { foldExploration } = await import('../src/app/code/codeFold');
    const items = [
      tool('code_read', { path: 'a.ts' }), tool('code_search', { pattern: 'x' }), tool('code_read', { path: 'b.ts' }),
      tool('code_read', { path: 'a.ts' }), tool('code_edit', { path: 'a.ts' }), { k: 'text', text: 'Done.' } as any,
    ];
    const out = foldExploration(items);
    expect(out.map((e) => e.kind)).toEqual(['explored', 'item', 'item']);
    expect(out[0].kind === 'explored' && out[0].summary).toBe('Read 2 files, searched once');
  });

  it('leaves short runs and failures in view', async () => {
    const { foldExploration } = await import('../src/app/code/codeFold');
    expect(foldExploration([tool('code_read'), tool('code_read')]).every((e) => e.kind === 'item')).toBe(true);
    const broken = foldExploration([tool('code_read'), tool('code_read', {}, 'error'), tool('code_read'), tool('code_read')]);
    expect(broken.map((e) => e.kind)).toEqual(['item', 'item', 'item', 'item']);
  });
});
