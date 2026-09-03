/* The GitHub App callback and Supabase's own PKCE callback both land on this
   URL carrying `?code=`. These tests pin the rule that keeps them apart. */

import { beforeEach, describe, expect, it, vi } from 'vitest';

const STATE_KEY = 'primnox-web/github-oauth-state';

function stubBrowser(search: string, stashedState: string | null) {
  const store = new Map<string, string>();
  if (stashedState) store.set(STATE_KEY, stashedState);
  const loc = { search, pathname: '/primnox-chat/', hash: '' } as Location;
  const replaced: string[] = [];

  vi.stubGlobal('sessionStorage', {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, v),
    removeItem: (k: string) => void store.delete(k),
  });
  vi.stubGlobal('window', {
    location: loc,
    history: { replaceState: (_s: unknown, _t: string, url: string) => void replaced.push(url) },
  });
  return { loc, replaced, store };
}

// fresh module per case — capture state lives at module scope
async function load() {
  vi.resetModules();
  return import('./connect');
}

describe('captureInstallCallback', () => {
  beforeEach(() => vi.unstubAllGlobals());

  it("leaves Supabase's own ?code= alone when we never started an install", async () => {
    const { loc, replaced } = stubBrowser('?code=supabase-pkce-code', null);
    const m = await load();
    m.captureInstallCallback(loc);
    expect(m.readInstallCallback()).toBeNull();
    expect(replaced).toHaveLength(0); // URL untouched — Supabase still gets its code
  });

  it('captures our callback and strips it off the URL', async () => {
    const { loc, replaced, store } = stubBrowser(
      '?code=gh-code&state=s-1&installation_id=987&setup_action=install',
      's-1',
    );
    const m = await load();
    m.captureInstallCallback(loc);

    expect(m.readInstallCallback()).toEqual({
      code: 'gh-code',
      installationId: '987',
      setupAction: 'install',
    });
    expect(replaced).toEqual(['/primnox-chat/']); // no ?code= left for supabase-js
    expect(store.has(STATE_KEY)).toBe(false);
  });

  it('preserves unrelated query params when stripping', async () => {
    const { loc, replaced } = stubBrowser('?keep=1&code=gh&state=s-2', 's-2');
    const m = await load();
    m.captureInstallCallback(loc);
    expect(replaced).toEqual(['/primnox-chat/?keep=1']);
  });

  it('reports a state mismatch once, and still strips the URL', async () => {
    const { loc, replaced } = stubBrowser('?code=gh&state=WRONG', 's-3');
    const m = await load();
    m.captureInstallCallback(loc);
    expect(() => m.readInstallCallback()).toThrow(/state mismatch/i);
    expect(m.readInstallCallback()).toBeNull(); // not re-thrown on the next read
    expect(replaced).toEqual(['/primnox-chat/']);
  });

  /* StrictMode double-invokes effects. The read used to consume sessionStorage,
     so the second pass reported a mismatch that never happened. */
  it('is idempotent across repeated reads until cleared', async () => {
    const { loc } = stubBrowser('?code=gh&state=s-4', 's-4');
    const m = await load();
    m.captureInstallCallback(loc);
    expect(m.readInstallCallback()?.code).toBe('gh');
    expect(m.readInstallCallback()?.code).toBe('gh');
    m.clearInstallCallback();
    expect(m.readInstallCallback()).toBeNull(); // single-use code, not re-POSTed
  });

  it('ignores a plain page load', async () => {
    const { loc, replaced } = stubBrowser('', 's-5');
    const m = await load();
    m.captureInstallCallback(loc);
    expect(m.readInstallCallback()).toBeNull();
    expect(replaced).toHaveLength(0);
  });
});
