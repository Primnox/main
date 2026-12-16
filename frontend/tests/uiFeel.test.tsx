/* What opens by shortcut is just there, and times a person can place. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent } from '@testing-library/react';
import { ago } from '../src/lib/ago';
import { byShortcut, watchInput } from '../src/lib/inputKind';

describe('how it was asked for', () => {
  watchInput();
  afterEach(() => vi.restoreAllMocks());
  it('a shortcut counts, for a moment; typing, Enter and a click do not', () => {
    const now = vi.spyOn(performance, 'now').mockReturnValue(10_000);
    fireEvent.keyDown(document.body, { key: 'Enter' });
    fireEvent.keyDown(document.body, { key: 'Control', ctrlKey: true });
    expect(byShortcut()).toBe(false);
    fireEvent.keyDown(document.body, { key: 'k', ctrlKey: true });
    expect(byShortcut()).toBe(true);
    fireEvent.pointerDown(document.body);
    expect(byShortcut()).toBe(false);
    fireEvent.keyDown(document.body, { key: '2', altKey: true });
    now.mockReturnValue(11_000);
    expect(byShortcut()).toBe(false);
  });
});

it('says how long ago while that means something, then the day', () => {
  const now = new Date(2026, 11, 17, 12).getTime();
  const day = 86_400_000;
  expect([30_000, 5 * 60_000, 3 * 3_600_000, 2 * day].map((d) => ago(now - d, now))).toEqual(['just now', '5m ago', '3h ago', '2d ago']);
  expect(ago(now - 10 * day, now)).toMatch(/7/);
  expect(ago(now - 10 * day, now)).not.toMatch(/ago|2026/);
  expect(ago(now - 400 * day, now)).toMatch(/2025/);
  expect(ago(null)).toBe('');
});
