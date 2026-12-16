import { render } from '@testing-library/react';
import { createRef } from 'react';
import { describe, expect, it } from 'vitest';
import { Drop } from '../src/app/Drop';
import { DropBody, REST, SNAP, tappedOut } from '../src/app/dropBody';
import { homeMood, toolMood, turnMood, type Mood } from '../src/app/dropMood';

const run = (b: DropBody, s: number, each?: () => void) => {
  for (let i = 0; i < s * 60; i++) {
    b.step(1 / 60);
    each?.();
  }
};
const biggest = (b: DropBody) => Math.max(...b.r);
const MOODS: Mood[] = ['home', 'idle', 'night', 'listening', 'waiting', 'gathering', 'thinking', 'writing', 'tools', 'web', 'sandbox', 'needs', 'done', 'error', 'stopped', 'forget', 'bored', 'birth', 'proud'];

describe('the drop', () => {
  it('stretches when pulled, and comes back without swinging past', () => {
    const b = new DropBody();
    run(b, 1);
    b.press({ x: 10, y: 0 });
    b.move({ x: 80, y: 0 });
    run(b, 1);
    expect(biggest(b)).toBeGreaterThan(60);
    b.release();
    b.move(null);
    let least = Infinity;
    run(b, 2, () => (least = Math.min(least, b.r[0])));
    expect(biggest(b)).toBeLessThan(REST * 1.15);
    expect(least).toBeGreaterThan(REST * 0.8);
  });

  it('lets a piece come off when pulled too far, and takes it back', () => {
    const b = new DropBody();
    b.press({ x: 0, y: 0 });
    b.move({ x: SNAP + 40, y: 0 });
    run(b, 0.5);
    expect(b.carried).not.toBeNull();
    b.release();
    b.move(null);
    run(b, 4);
    expect(b.beads).toHaveLength(0);
  });

  it('bursts and gathers again', () => {
    const b = new DropBody();
    b.burst(() => 0.5);
    run(b, 0.2);
    expect(b.beads.length).toBe(9);
    run(b, 6);
    expect(b.beads).toHaveLength(0);
    expect(tappedOut([0, 100, 200, 300], 400)).toBe(true);
    expect(tappedOut([0, 100, 200, 300], 4000)).toBe(false);
  });

  it.each(MOODS)('keeps its shape while %s, even after one long frame', (m) => {
    const b = new DropBody();
    if (m === 'home') b.feel('idle');
    b.feel(m);
    run(b, 4);
    b.step(0.05);
    expect([...b.r].every((r) => Number.isFinite(r) && r > 12 && r < 62)).toBe(true);
    expect(b.path()).not.toMatch(/NaN|Infinity/);
    expect(b.beads.length).toBeLessThan(12);
  });

  it('has the mood of what is really happening', () => {
    expect(turnMood(undefined, true)).toBe('idle');
    expect(turnMood({ status: 'building_context' }, true)).toBe('gathering');
    expect(turnMood({ status: 'building_context' }, false)).toBe('thinking');
    expect(turnMood({ status: 'tool_running', toolCalls: [{ name: 'web_search', status: 'running' }] }, true)).toBe('web');
    expect(turnMood({ status: 'failed' }, true)).toBe('error');
    expect(toolMood('run_python')).toBe('sandbox');
    expect(homeMood(2)).toBe('night');
    expect(homeMood(14)).toBe('home');
  });

  it('is hidden from screen readers and cannot be tabbed to', () => {
    const root = createRef<HTMLDivElement>();
    const { container } = render(<div ref={root}><Drop root={root} mood="thinking" /></div>);
    const el = container.querySelector('.pnx-pdrop-wrap')!;
    expect(el).toHaveAttribute('aria-hidden', 'true');
    expect(el).toHaveAttribute('data-mood', 'thinking');
    expect(el.querySelector('button, a, [tabindex]')).toBeNull();
  });
});
