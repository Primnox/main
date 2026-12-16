import { afterEach, expect, it } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { applyTextSize, readTextSize, setTextSize, useTextSize } from '../src/app/textSize';

afterEach(() => setTextSize('standard'));
const scale = () => document.documentElement.style.getPropertyValue('--pnx-text');

it('keeps the size you pick, and leaves nothing behind for the standard one', () => {
  const { result } = renderHook(() => useTextSize());
  act(() => result.current[1]('large'));
  expect(result.current[0]).toBe('large');
  expect(scale()).toBe('1.15');
  expect(readTextSize()).toBe('large');
  act(() => result.current[1]('standard'));
  expect(scale()).toBe('');
  expect(localStorage.getItem('primnox.textSize')).toBeNull();
});

it('takes a size it doesn’t know as the standard one', () => {
  localStorage.setItem('primnox.textSize', 'gigantic');
  expect(readTextSize()).toBe('standard');
  applyTextSize(readTextSize());
  expect(scale()).toBe('');
});
