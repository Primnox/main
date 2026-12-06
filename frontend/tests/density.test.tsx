/* Density setting (tracker 5.8). */
import { afterEach, describe, expect, it } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { readFileSync } from 'node:fs';
import { applyDensity, readDensity, setDensity, useDensity } from '../src/app/density';

afterEach(() => {
  localStorage.clear();
  delete document.documentElement.dataset.pnxDensity;
});

describe('density', () => {
  it('comfortable is the default and sets nothing', () => {
    expect(readDensity()).toBe('comfortable');
    applyDensity('comfortable');
    expect(document.documentElement.dataset.pnxDensity).toBeUndefined();
  });

  it('a choice is applied at once and kept; comfortable clears the stored value', () => {
    setDensity('compact');
    expect(document.documentElement.dataset.pnxDensity).toBe('compact');
    expect(readDensity()).toBe('compact');
    setDensity('comfortable');
    expect(localStorage.getItem('primnox.density')).toBeNull();
    expect(document.documentElement.dataset.pnxDensity).toBeUndefined();
  });

  it('a stored value that is not a density reads as comfortable', () => {
    localStorage.setItem('primnox.density', 'huge');
    expect(readDensity()).toBe('comfortable');
  });

  it('every open settings page follows a change made elsewhere', () => {
    const a = renderHook(() => useDensity());
    const b = renderHook(() => useDensity());
    act(() => a.result.current[1]('spacious'));
    expect(b.result.current[0]).toBe('spacious');
  });

  it('another window changing it is picked up through storage', () => {
    const h = renderHook(() => useDensity());
    localStorage.setItem('primnox.density', 'compact');
    act(() => { window.dispatchEvent(new StorageEvent('storage', { key: 'primnox.density' })); });
    expect(h.result.current[0]).toBe('compact');
    expect(document.documentElement.dataset.pnxDensity).toBe('compact');
  });

  it('the stylesheet scales every Fluent spacing step, and never font sizes', () => {
    const css = readFileSync(`${__dirname}/../src/styles/density.css`, 'utf8');
    for (const k of ['XXS', 'XS', 'SNudge', 'S', 'MNudge', 'M', 'L', 'XL', 'XXL', 'XXXL'])
      for (const axis of ['Vertical', 'Horizontal']) expect(css.match(new RegExp(`--spacing${axis}${k}:`, 'g'))).toHaveLength(2);
    expect(css).not.toMatch(/fontSize|font-size/);
    expect(css).toContain("--spacingVerticalM: 8px;");
    expect(css).toContain("--spacingVerticalM: 16px;");
  });
});
