import { afterEach, describe, expect, it, vi } from 'vitest';

/* The Docs button once loaded the docs in the desktop app's own window, which
 * has no back button: the shell had turned the new window down, and the
 * fallback sent the app there instead (reported 2026-12-20). */

import { openDocs } from '../src/web/AdminView';

const answer = (status: number, body: unknown) =>
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify(body), { status }));

afterEach(() => vi.restoreAllMocks());

describe('openDocs', () => {
  it('on the desktop, hands the address to the browser and leaves the app where it is', async () => {
    answer(200, { url: 'https://main-2ubb.onrender.com/docs/?t=one-use' });
    const open = vi.spyOn(window, 'open').mockReturnValue(null);
    const assign = vi.fn();
    vi.spyOn(window, 'location', 'get').mockReturnValue({ ...window.location, assign } as Location);

    expect(await openDocs(true)).toBeNull();

    expect(open).toHaveBeenCalledTimes(1);
    expect(open).toHaveBeenCalledWith('https://main-2ubb.onrender.com/docs/?t=one-use', '_blank', 'noopener,noreferrer');
    expect(assign).not.toHaveBeenCalled();
  });

  it('in a browser, opens the tab on the click and fills it in when the server answers', async () => {
    answer(200, { url: 'https://main-2ubb.onrender.com/docs/?t=one-use' });
    const tab = { opener: {}, location: { href: '' }, close: vi.fn() };
    const open = vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window);

    expect(await openDocs(false)).toBeNull();

    expect(open).toHaveBeenCalledWith('', '_blank');
    expect(tab.opener).toBeNull();
    expect(tab.location.href).toBe('https://main-2ubb.onrender.com/docs/?t=one-use');
  });

  it('says so when the server turns it down', async () => {
    answer(403, { detail: 'Only admins and managers can open the docs.' });
    vi.spyOn(window, 'open').mockReturnValue(null);
    expect(await openDocs(true)).toBe('Only admins and managers can open the docs.');
  });
});
