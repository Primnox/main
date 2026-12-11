import { describe, expect, it } from 'vitest';
import { DEFAULT_WELLBEING, minutesOf, quietWindow, type Wellbeing } from '../src/app/wellbeing';

const on = (over: Partial<Wellbeing> = {}): Wellbeing => ({ ...DEFAULT_WELLBEING, quietOn: true, ...over });
// 2026-12-12 is a Saturday (day 6).
const at = (h: number, m = 0, day = 12) => new Date(2026, 11, day, h, m);

describe('quiet hours', () => {
  it('is never quiet while switched off', () => {
    expect(quietWindow({ ...DEFAULT_WELLBEING, quietOn: false }, at(23))).toBeNull();
  });

  it('covers a window inside one day', () => {
    const w = on({ quietStart: '13:00', quietEnd: '14:30' });
    expect(quietWindow(w, at(13, 0))).not.toBeNull();
    expect(quietWindow(w, at(14, 29))).not.toBeNull();
    expect(quietWindow(w, at(14, 30))).toBeNull();
    expect(quietWindow(w, at(12, 59))).toBeNull();
  });

  it('crosses midnight: evening is today, early morning is yesterday', () => {
    const w = on({ quietStart: '22:00', quietEnd: '07:00' });
    expect(quietWindow(w, at(23))).toEqual({ day: 6 });
    expect(quietWindow(w, at(3, 0, 13))).toEqual({ day: 6 }); // Sunday 03:00 belongs to Saturday's window
    expect(quietWindow(w, at(12))).toBeNull();
  });

  it('only runs on the chosen days, by the day the window starts', () => {
    const w = on({ quietStart: '22:00', quietEnd: '07:00', quietDays: [6] });
    expect(quietWindow(w, at(23))).not.toBeNull();       // Saturday night
    expect(quietWindow(w, at(3, 0, 13))).not.toBeNull(); // the same night, after midnight
    expect(quietWindow(w, at(23, 0, 13))).toBeNull();    // Sunday night is not chosen
  });

  it('ignores a window with no length', () => {
    expect(quietWindow(on({ quietStart: '09:00', quietEnd: '09:00' }), at(9))).toBeNull();
  });
});

describe('minutesOf', () => {
  it('reads HH:MM and refuses anything else', () => {
    expect(minutesOf('07:30')).toBe(450);
    expect(minutesOf('24:00')).toBeNull();
    expect(minutesOf('7:30')).toBeNull();
  });
});
