import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { DeleteError, eraseAccount, forgetThem, httpAccountDeletion, sayDeleted, wasDeleted } from '../src/web/deleteAccount';
import { r2Blobs, supabaseBlobs } from '../src/web/files';
import { WEB_API, WebBackend } from '../src/web/backend';
import { memoryKV } from '../src/web/store';

/* Settings › Account › Delete account (server: web/server/src/erase.ts). */

vi.mock('../src/lib/platform', () => ({ IN_BROWSER: true, IS_WEB: true, IS_REMOTE: false }));
const { DeleteAccountSection } = await import('../src/web/DeleteAccountSection');

afterEach(() => vi.restoreAllMocks());

describe('the order it is done in', () => {
  const parts = (over: Record<string, () => Promise<void>> = {}) => {
    const did: string[] = [];
    const step = (name: string) => async () => {
      await over[name]?.();
      did.push(name);
    };
    return { did, api: { check: step('check'), go: step('go') }, files: { empty: step('files') } };
  };

  it('asks first, then the files, then the rest', async () => {
    const p = parts();
    await eraseAccount('a@b.co', p.api, p.files);
    expect(p.did).toEqual(['check', 'files', 'go']);
  });

  it('an account that may not be deleted keeps its files', async () => {
    const p = parts({ check: async () => { throw new DeleteError(409, 'You’re an admin.'); } });
    await expect(eraseAccount('a@b.co', p.api, p.files)).rejects.toThrow('You’re an admin.');
    expect(p.did).toEqual([]);
  });

  it('with a file left the account stays, so it can be asked again', async () => {
    const p = parts({ files: async () => { throw new Error('storage DELETE 500'); } });
    await expect(eraseAccount('a@b.co', p.api, p.files)).rejects.toThrow(/files couldn’t be deleted, so your account is still here/);
    expect(p.did).toEqual(['check']);
  });
});

describe('what the server is asked', () => {
  it('as the signed-in person, and its refusal is passed on', async () => {
    const sent: { url: string; init: RequestInit }[] = [];
    let answer = () => Response.json({ ok: true });
    const api = httpAccountDeletion('https://api.test', async () => 'tok', (async (url: string, init: RequestInit) => (sent.push({ url, init }), answer())) as unknown as typeof fetch);
    await api.check('a@b.co');
    await api.go('a@b.co');
    expect(sent.map((s) => [s.init.method, s.url, s.init.body])).toEqual([
      ['POST', 'https://api.test/account/delete', '{"email":"a@b.co","check":true}'],
      ['POST', 'https://api.test/account/delete', '{"email":"a@b.co"}'],
    ]);
    expect(sent[0]!.init.headers).toMatchObject({ authorization: 'Bearer tok' });
    answer = () => Response.json({ error: 'You’re an admin, so your account can’t be deleted yet.' }, { status: 409 });
    await expect(api.go('a@b.co')).rejects.toMatchObject({ status: 409, message: 'You’re an admin, so your account can’t be deleted yet.' });
    answer = () => Response.json({ error: 'internal' }, { status: 500 });
    await expect(api.go('a@b.co')).rejects.toThrow('Primnox’s server couldn’t delete your account just now. Try again in a minute.');
  });
});

describe('the files', () => {
  const store = (kept: string[], sticky = false) => {
    const calls: string[] = [];
    const f = (async (url: string, init: RequestInit) => {
      const body = JSON.parse(String(init.body));
      calls.push(`${init.method} ${url}`);
      if (init.method === 'POST') return Response.json(kept.slice(0, 2).map((name) => ({ name })));
      expect(body.prefixes.every((p: string) => p.startsWith('u1/'))).toBe(true);
      if (sticky) return Response.json([]);
      return Response.json(kept.splice(0, body.prefixes.length).map((name) => ({ name })));
    }) as unknown as typeof fetch;
    return { calls, blobs: supabaseBlobs({ url: 'https://x.supabase.co', anonKey: 'anon', userId: () => 'u1', accessToken: async () => 't', fetchImpl: f }) };
  };

  it('all go, however many there are, and only those in their own folder', async () => {
    const kept = ['a', 'b', 'c', 'd', 'e'];
    const { blobs, calls } = store(kept);
    await blobs.empty();
    expect(kept).toEqual([]);
    expect(calls.slice(0, 2)).toEqual(['POST https://x.supabase.co/storage/v1/object/list/attachments', 'DELETE https://x.supabase.co/storage/v1/object/attachments']);
    expect(calls).toHaveLength(7);
  });

  it('one that stays is an error, not a wait without end', async () => {
    await expect(store(['a'], true).blobs.empty()).rejects.toThrow('storage kept files');
  });

  it('those from before R2 go too', async () => {
    const kept = ['a'];
    await r2Blobs({ api: 'https://api.test', accessToken: async () => 't', old: store(kept).blobs }).empty();
    expect(kept).toEqual([]);
  });
});

describe('what stays behind in the browser', () => {
  it('is how the app looks, not what was done in it', () => {
    localStorage.setItem('pnx.tabs', '[{"title":"My diagnosis"}]');
    localStorage.setItem('primnox.density', 'compact');
    forgetThem(localStorage);
    expect(localStorage.getItem('pnx.tabs')).toBeNull();
    expect(localStorage.getItem('primnox.density')).toBe('compact');
    localStorage.clear();
  });

  it('is said once at the sign-in', () => {
    expect(wasDeleted()).toBeUndefined();
    sayDeleted();
    expect(wasDeleted()).toMatch(/^Your account is deleted/);
    expect(wasDeleted()).toBeUndefined();
  });
});

describe('the engine in the page', () => {
  const call = (b: WebBackend, email: string) => b.handle('POST', new URL(`${WEB_API}/web/account/delete`), { email });

  it('passes a refusal on in words, and a dropped line as one', async () => {
    let fail: Error | null = new DeleteError(409, 'Ask another admin.');
    const erase = vi.fn(async () => { if (fail) throw fail; });
    const b = new WebBackend({ kv: memoryKV(), account: { email: () => 'a@b.co', signOut: async () => undefined, erase } });
    expect(await call(b, 'a@b.co')).toMatchObject({ status: 409, json: { detail: 'Ask another admin.' } });
    fail = new TypeError('Failed to fetch');
    expect(await call(b, 'a@b.co')).toMatchObject({ status: 503, json: { detail: expect.stringMatching(/didn’t answer/) } });
    fail = null;
    expect((await call(b, 'a@b.co')).status).toBe(200);
    expect(erase).toHaveBeenLastCalledWith('a@b.co');
  });

  it('without an account there is nothing to delete', async () => {
    expect((await call(new WebBackend({ kv: memoryKV() }), 'a@b.co')).status).toBe(404);
  });
});

describe('the dialog', () => {
  it('needs the address typed, says what went wrong, and can be tried again', async () => {
    let answer = () => Response.json({ detail: 'Some of your files couldn’t be deleted.' }, { status: 503 });
    const f = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => answer());
    const user = userEvent.setup();
    render(<FluentProvider theme={webDarkTheme}><DeleteAccountSection email="Sam@example.com" /></FluentProvider>);
    await user.click(screen.getByRole('button', { name: 'Delete account' }));
    const go = await screen.findByRole('button', { name: 'Delete my account' });
    expect(go).toBeDisabled();
    const box = screen.getByLabelText('Type Sam@example.com to delete it');
    await user.type(box, 'sam@example.co');
    expect(go).toBeDisabled();
    await user.keyboard('{Enter}');
    expect(f).not.toHaveBeenCalled();
    await user.type(box, 'm');
    await user.click(go);
    expect(await screen.findByText('Some of your files couldn’t be deleted.')).toBeInTheDocument();
    expect(go).toBeEnabled();
    answer = () => Response.json({ ok: true });
    await user.click(go);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Deleting…' })).toBeDisabled());
    expect(f).toHaveBeenCalledTimes(2);
    expect(JSON.parse(String(f.mock.calls[1]![1]!.body))).toEqual({ email: 'sam@example.com' });
  });
});
