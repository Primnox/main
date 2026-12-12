import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { WellbeingReminder } from '../src/app/WellbeingReminder';
import { DEFAULT_WELLBEING, writeWellbeing } from '../src/app/wellbeing';

const mount = () =>
  render(
    <FluentProvider theme={webDarkTheme}>
      <WellbeingReminder />
    </FluentProvider>,
  );

describe('WellbeingReminder', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    window.localStorage.clear();
    vi.spyOn(document, 'hasFocus').mockReturnValue(true);
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('says nothing while both reminders are off', () => {
    mount();
    act(() => { vi.advanceTimersByTime(3 * 60 * 60_000); });
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('suggests a break after the chosen time, and snoozing waits ten more minutes', () => {
    writeWellbeing({ ...DEFAULT_WELLBEING, breakMinutes: 5 });
    mount();
    act(() => { vi.advanceTimersByTime(4 * 60_000); });
    expect(screen.queryByRole('status')).toBeNull();
    act(() => { vi.advanceTimersByTime(2 * 60_000); });
    expect(screen.getByRole('status').textContent).toMatch(/short break/);
    act(() => { screen.getByRole('button', { name: /Snooze 10 minutes/ }).click(); });
    expect(screen.queryByRole('status')).toBeNull();
    act(() => { vi.advanceTimersByTime(9 * 60_000); });
    expect(screen.queryByRole('status')).toBeNull();
    act(() => { vi.advanceTimersByTime(2 * 60_000); });
    expect(screen.queryByRole('status')).not.toBeNull();
  });

  it('does not count time while the window is not in front', () => {
    writeWellbeing({ ...DEFAULT_WELLBEING, breakMinutes: 5 });
    vi.spyOn(document, 'hasFocus').mockReturnValue(false);
    mount();
    act(() => { vi.advanceTimersByTime(30 * 60_000); });
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('shows quiet hours once, and Continue dismisses it for the night', () => {
    vi.setSystemTime(new Date(2026, 11, 12, 22, 59, 50));
    writeWellbeing({ ...DEFAULT_WELLBEING, quietOn: true, quietStart: '23:00', quietEnd: '06:00' });
    mount();
    act(() => { vi.advanceTimersByTime(30_000); });
    expect(screen.getByRole('status').textContent).toMatch(/quiet hours/);
    act(() => { screen.getByRole('button', { name: 'Continue' }).click(); });
    act(() => { vi.advanceTimersByTime(10 * 60_000); });
    expect(screen.queryByRole('status')).toBeNull();
  });
});
