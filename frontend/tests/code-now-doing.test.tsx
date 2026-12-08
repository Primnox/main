import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { StepDone, StepFailed, StepGlyph } from '@primnox/ui';
import { fmtElapsed, gerund, nowDoing, runningKind, stepKind, turnTasks } from '../src/app/code/nowDoing';
import type { Item } from '../src/app/code/codeFold';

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
    expect(nowDoing([tool('code_run', { command: 'pytest -q' })])).toBe('Running pytest -q');
    expect(nowDoing([tool('code_read', { path: 'calc.py' }, 'success')])).toBeNull();
  });

  it('picks an icon for each kind of step', () => {
    expect(stepKind('code_read')).toBe('read');
    expect(stepKind('code_write')).toBe('edit');
    expect(stepKind('code_run')).toBe('run');
    expect(stepKind('something_else')).toBe('think');
    expect(stepKind('code_agent')).toBe('agents');
    expect(nowDoing([tool('code_agent', { tasks: ['Where is auth?', 'Who writes the cache?'] })])).toBe('Sending 2 helpers to look around');
    expect(nowDoing([tool('code_agent', { tasks: ['Where is auth?'] })])).toBe('Sending a helper: Where is auth?');
    expect(runningKind([tool('code_search', { pattern: 'x' })])).toBe('search');
    expect(runningKind([tool('code_search', { pattern: 'x' }, 'success')])).toBeNull();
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
      </>,
    );
    const svgs = container.querySelectorAll('svg');
    expect(svgs).toHaveLength(4);
    svgs.forEach((s) => expect(s.getAttribute('aria-hidden')).toBe('true'));
    expect(svgs[0].classList.contains('pnx-sg-run')).toBe(true);
    expect(svgs[1].classList.contains('pnx-sg-agents')).toBe(true);
    expect(svgs[2].classList.contains('pnx-sg-still')).toBe(true);
  });
});
