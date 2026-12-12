import { beforeEach, describe, expect, it } from 'vitest';
import { readDismissed, rememberDismissed } from '../src/lib/dismissedNotices';

beforeEach(() => localStorage.clear());

describe('dismissed notices', () => {
  it('stay dismissed after a reload', () => {
    rememberDismissed('t1');
    expect(readDismissed().has('t1')).toBe(true);
  });
  it('survive junk in storage', () => {
    localStorage.setItem('primnox.dismissedNotices', '{not json');
    expect(readDismissed().size).toBe(0);
  });
  it('are capped', () => {
    for (let i = 0; i < 520; i++) rememberDismissed('t' + i);
    expect(readDismissed().size).toBe(500);
    expect(readDismissed().has('t519')).toBe(true);
    expect(readDismissed().has('t0')).toBe(false);
  });
});
