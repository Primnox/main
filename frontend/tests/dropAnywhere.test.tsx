/* A file dropped outside a drop target never makes the browser open it. */
import { describe, expect, it } from 'vitest';
import { renderHook } from '@testing-library/react';
import { useNoFileNavigation } from '../src/lib/useNoFileNavigation';

const drop = (types: string[]) => {
  const e = new Event('drop', { bubbles: true, cancelable: true });
  Object.defineProperty(e, 'dataTransfer', { value: { types } });
  document.body.dispatchEvent(e);
  return e.defaultPrevented;
};

describe('a missed file drop', () => {
  it('is swallowed, while dragged text is left alone', () => {
    const { unmount } = renderHook(() => useNoFileNavigation());
    expect(drop(['Files'])).toBe(true);
    expect(drop(['text/plain'])).toBe(false);
    unmount();
    expect(drop(['Files'])).toBe(false);
  });
});
