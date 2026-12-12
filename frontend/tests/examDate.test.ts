import { describe, expect, it } from 'vitest';
import { examHasPassed, todayDay } from '../src/app/views/study/StudyCourseForm';

const now = new Date(2026, 11, 12, 15, 0);
describe('exam date guard', () => {
  it('refuses a new date before today, accepts today and later', () => {
    expect(examHasPassed('2026-12-11', '', now)).toBe(true);
    expect(examHasPassed('2026-12-12', '', now)).toBe(false);
    expect(examHasPassed('2027-01-05', '', now)).toBe(false);
    expect(examHasPassed('', '', now)).toBe(false);
  });
  it('leaves a date the course already had alone', () => {
    expect(examHasPassed('2026-11-01', '2026-11-01', now)).toBe(false);
  });
  it('writes today as a local day', () => {
    expect(todayDay(now)).toBe('2026-12-12');
  });
});
