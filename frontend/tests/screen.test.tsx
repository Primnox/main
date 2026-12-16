/* A screen fetched ahead of time opens at once; one that wasn't still opens (lib/screen.tsx). */
import { Suspense } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { render, screen as page } from '@testing-library/react';
import { screen } from '../src/lib/screen';

const Hello = ({ who }: { who: string }) => <p>hello {who}</p>;

describe('screen', () => {
  it('draws in the first render once preloaded', async () => {
    const S = screen(async () => Hello);
    await S.preload();
    render(<Suspense fallback="waiting"><S who="ada" /></Suspense>);
    expect(page.getByText('hello ada')).toBeInTheDocument();
  });
  it('waits for its code when opened first, and asks for it once', async () => {
    const load = vi.fn(async () => Hello);
    const S = screen(load);
    render(<Suspense fallback="waiting"><S who="bob" /></Suspense>);
    expect(await page.findByText('hello bob')).toBeInTheDocument();
    await S.preload();
    expect(load).toHaveBeenCalledTimes(1);
  });
  it('tries again after a failed fetch', async () => {
    const load = vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValue(Hello);
    const S = screen(load);
    await expect(S.preload()).rejects.toThrow('offline');
    await expect(S.preload()).resolves.toBe(Hello);
  });
});
