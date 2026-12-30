import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { StepBlocked, StepDone, StepFailed, StepGlyph, type StepKind } from '@primnox/ui';
import { fmtElapsed, gerund, nowDoing, runningKind, stepKind, turnTasks } from '../src/app/code/nowDoing';
import { emptyCode, foldCode, type Item, type ToolItem } from '../src/app/code/codeFold';

const ev = (kind: string, payload: Record<string, unknown>, sequence: number) =>
  ({ kind, payload, turn_id: 't1', sequence, conversation_id: 'c', ts: 1 }) as any;

const tool = (name: string, args: Record<string, any>, status: 'running' | 'success' | 'error' = 'running'): Item =>
  ({ k: 'tool', name, args, status, output: [] }) as Item;

describe('what Code says it is doing', () => {
  it('turns a task into its active form', () => {
    expect(gerund('Run the tests')).toBe('Running the tests');
    expect(gerund('Add a subtract function.')).toBe('Adding a subtract function');
    expect(gerund('Write the README')).toBe('Writing the README');
    expect(gerund('Tie up loose ends')).toBe('Tying up loose ends');
    expect(gerund('Fix the parser')).toBe('Fixing the parser');
    expect(gerund('Tests for subtract')).toBe('Tests for subtract');
    expect(gerund('Updated docs')).toBe('Updated docs');
  });

  it('prefers the active task, then the running step', () => {
    const plan = tool('code_plan', { steps: '- [x] Read\n- [~] Add a subtract function\n- [ ] Run the tests' }, 'success');
    expect(turnTasks([plan]).map((t) => t.status)).toEqual(['done', 'active', 'todo']);
    expect(nowDoing([plan, tool('code_read', { path: 'calc.py' })])).toBe('Adding a subtract function');
    const withForm = tool('code_plan', { steps: [{ content: 'Run tests', activeForm: 'Running the calculator tests', status: 'in_progress' }] }, 'success');
    expect(nowDoing([withForm])).toBe('Running the calculator tests');
    expect(nowDoing([tool('code_read', { path: 'calc.py' })])).toBe('Reading calc.py');
    expect(nowDoing([tool('code_run', { command: 'pytest -q' })])).toBe('Running the tests');
    expect(nowDoing([tool('code_read', { path: 'calc.py' }, 'success')])).toBeNull();
  });

  it('picks an icon for each kind of step', () => {
    expect(stepKind('code_read')).toBe('read');
    expect(stepKind('code_write')).toBe('edit');
    expect(stepKind('code_run')).toBe('run');
    expect(stepKind('something_else')).toBe('think');
    expect(stepKind('code_agent')).toBe('agents');
    expect(stepKind('code_check')).toBe('checks');
    expect(stepKind('code_map')).toBe('map');
    expect(stepKind('code_schedule')).toBe('schedule');
    expect(nowDoing([tool('code_agent', { tasks: ['Where is auth?', 'Who writes the cache?'] })])).toBe('Sending 2 helpers to look around');
    expect(nowDoing([tool('code_agent', { tasks: ['Where is auth?'] })])).toBe('Sending a helper to look around');
    expect(runningKind([tool('code_search', { pattern: 'x' })])).toBe('search');
    expect(runningKind([tool('code_search', { pattern: 'x' }, 'success')])).toBeNull();
  });

  it('picks a motion for the situation', () => {
    // Helpers: one is dealt out, a few are reached for, many pull at once.
    expect(stepKind('code_agent', { tasks: ['a'] })).toBe('agents');
    expect(stepKind('code_agent', { tasks: ['a', 'b', 'c'] })).toBe('agents-few');
    expect(stepKind('code_agent', { tasks: ['a', 'b', 'c', 'd'] })).toBe('agents-many');
    // A new task list pulls out; one being worked through reorders.
    expect(stepKind('code_plan', { steps: '- [ ] A\n- [ ] B' })).toBe('plan');
    expect(stepKind('code_plan', { steps: '- [x] A\n- [~] B' })).toBe('plan-update');
    // MCP: plugged in on a server's first call in the request, then activity.
    expect(stepKind('mcp__github__list_issues', {}, { fresh: true })).toBe('mcp-connect');
    expect(stepKind('mcp__github__list_issues')).toBe('mcp');
  });

  it('marks a server’s first MCP call and a step a rule blocked', () => {
    let s = foldCode(emptyCode(), ev('turn.created', { user_message: { text: 'go' } }, 1));
    s = foldCode(s, ev('tool.call', { name: 'mcp__my_db__query', arguments: {} }, 2));
    s = foldCode(s, ev('tool.result', { name: 'mcp__my_db__query', status: 'success' }, 3));
    s = foldCode(s, ev('tool.call', { name: 'mcp__my_db__tables', arguments: {} }, 4));
    s = foldCode(s, ev('tool.call', { name: 'mcp__web__fetch', arguments: {} }, 5));
    let tools = s.turns[0].items as ToolItem[];
    expect(tools.map((t) => !!t.fresh)).toEqual([true, false, true]);
    expect(runningKind(tools)).toBe('mcp-connect');

    s = foldCode(s, ev('tool.result', { name: 'mcp__web__fetch', status: 'error', code: 'blocked_by_rule', summary: "blocked by your project's rules" }, 6));
    s = foldCode(s, ev('tool.result', { name: 'mcp__my_db__tables', status: 'error', summary: 'timed out' }, 7));
    tools = s.turns[0].items as ToolItem[];
    expect(tools[2]).toMatchObject({ status: 'error', blocked: true });
    expect(tools[1].blocked).toBeUndefined();
    // A reopened session has only the summary.
    s = foldCode(s, ev('tool.call', { name: 'code_run', arguments: { command: 'x' } }, 8));
    s = foldCode(s, ev('tool.result', { name: 'code_run', status: 'error', summary: "blocked by your project's rules" }, 9));
    expect((s.turns[0].items.at(-1) as ToolItem).blocked).toBe(true);
    // What Auto left for later didn't fail either.
    for (const code of ['left_for_later', undefined]) {
      s = foldCode(s, ev('tool.call', { name: 'code_run', arguments: { command: 'git push origin main' } }, 10));
      s = foldCode(s, ev('tool.result', { name: 'code_run', status: 'error', code, summary: 'left for later: it sends something out of this computer' }, 11));
      expect((s.turns[0].items.at(-1) as ToolItem).blocked).toBe(true);
    }
  });

  it('shows elapsed time the way people say it', () => {
    expect(fmtElapsed(12)).toBe('12s');
    expect(fmtElapsed(111)).toBe('1m 51s');
    expect(fmtElapsed(3720)).toBe('1h 2m');
  });

  it('draws the icons as hidden, still-able SVGs', () => {
    const { container } = render(
      <>
        <StepGlyph kind="run" />
        <StepGlyph kind="agents" />
        <StepDone className="pnx-sg-still" />
        <StepFailed />
        <StepBlocked />
      </>,
    );
    const svgs = container.querySelectorAll('svg');
    expect(svgs).toHaveLength(5);
    svgs.forEach((s) => expect(s.getAttribute('aria-hidden')).toBe('true'));
    expect(svgs[0].classList.contains('pnx-sg-run')).toBe(true);
    expect(svgs[1].classList.contains('pnx-sg-agents')).toBe(true);
    expect(svgs[2].classList.contains('pnx-sg-still')).toBe(true);
    expect(svgs[4].classList.contains('pnx-sg-blocked')).toBe(true);
  });

  it('draws every kind, each fluid one with its own goo filter', () => {
    const kinds: StepKind[] = ['read', 'search', 'list', 'edit', 'run', 'browse', 'think', 'plan', 'plan-update',
      'agents', 'agents-few', 'agents-many', 'map', 'schedule', 'checks', 'mcp', 'mcp-connect'];
    const { container } = render(<>{kinds.map((k) => <StepGlyph key={k} kind={k} />)}<StepGlyph kind="agents-few" /></>);
    const svgs = [...container.querySelectorAll('svg')];
    kinds.forEach((k, i) => expect(svgs[i].classList.contains(`pnx-sg-${k}`)).toBe(true));
    const ids = [...container.querySelectorAll('filter')].map((f) => f.id);
    expect(ids).toHaveLength(3);
    expect(new Set(ids).size).toBe(3);
    container.querySelectorAll('g[filter]').forEach((g) => expect(ids).toContain(g.getAttribute('filter')!.slice(5, -1)));
  });
});
