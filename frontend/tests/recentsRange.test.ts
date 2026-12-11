import { beforeEach, describe, expect, it } from 'vitest';
import { readRecentsRange, withinRange, writeRecentsRange } from '../src/app/recentsRange';

const NOW = Date.UTC(2026, 11, 12, 12);
const HOUR = 3_600_000;

describe('withinRange', () => {
  it('all keeps everything', () => {
    expect(withinRange(NOW - 400 * 24 * HOUR, 'all', NOW)).toBe(true);
  });
  it('day keeps the last 24 hours only', () => {
    expect(withinRange(NOW - 23 * HOUR, 'day', NOW)).toBe(true);
    expect(withinRange(NOW - 25 * HOUR, 'day', NOW)).toBe(false);
  });
  it('week keeps the last 7 days only', () => {
    expect(withinRange(NOW - 6 * 24 * HOUR, 'week', NOW)).toBe(true);
    expect(withinRange(NOW - 8 * 24 * HOUR, 'week', NOW)).toBe(false);
  });
});

describe('remembering the choice', () => {
  beforeEach(() => window.localStorage.clear());
  it('defaults to all, stores week and day, and ignores junk', () => {
    expect(readRecentsRange()).toBe('all');
    writeRecentsRange('week');
    expect(readRecentsRange()).toBe('week');
    writeRecentsRange('all');
    expect(readRecentsRange()).toBe('all');
    window.localStorage.setItem('primnox.recentsRange', 'forever');
    expect(readRecentsRange()).toBe('all');
  });
});
