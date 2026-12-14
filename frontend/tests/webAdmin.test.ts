import { describe, expect, it } from 'vitest';
import { WEB_API, WebBackend } from '../src/web/backend';
import { httpAdminApi, memoryAdminApi } from '../src/web/admin';
import { memoryKV } from '../src/web/store';

const call = (b: WebBackend, method: string, path: string, body?: unknown) => b.handle(method, new URL(WEB_API + path), body);

describe('the admin dashboard’s calls', () => {
  it('says who I am, lists people, and gives and removes roles', async () => {
    const account = { email: () => 'Boss@Example.com', signOut: async () => undefined };
    const b = new WebBackend({ kv: memoryKV(), account, admin: memoryAdminApi(() => 'Boss@Example.com') });
    expect((await call(b, 'GET', '/web/admin/me')).json).toEqual({ role: 'admin', email: 'boss@example.com' });
    expect((await call(b, 'PUT', `/web/admin/people/${encodeURIComponent('new@example.com')}`, { role: 'beta_tester' })).status).toBe(200);
    const { json } = await call(b, 'GET', '/web/admin/people');
    expect((json as any).people.map((p: any) => [p.email, p.role])).toEqual([
      ['boss@example.com', 'admin'],
      ['new@example.com', 'beta_tester'],
    ]);
    await call(b, 'PUT', `/web/admin/people/${encodeURIComponent('new@example.com')}`, { role: null });
    expect(((await call(b, 'GET', '/web/admin/people')).json as any).people).toHaveLength(1);
  });

  it('a refusal comes back as the server’s sentence', async () => {
    const b = new WebBackend({ kv: memoryKV(), admin: memoryAdminApi(() => 'boss@example.com') });
    const out = await call(b, 'PUT', `/web/admin/people/${encodeURIComponent('boss@example.com')}`, { role: 'manager' });
    expect(out.status).toBe(403);
    expect(JSON.stringify(out.json)).toContain('your own admin role');
  });

  it('without an account there is no role and nothing to list', async () => {
    const b = new WebBackend({ kv: memoryKV() });
    expect((await call(b, 'GET', '/web/admin/me')).json).toEqual({ role: null, email: null });
    expect((await call(b, 'GET', '/web/admin/people')).status).toBe(404);
  });

  it('talks to Primnox’s server as the signed-in person', async () => {
    const seen: { url: string; method: string; auth: string | null; body: unknown }[] = [];
    const f = (async (url: string, init?: RequestInit) => {
      seen.push({ url, method: init?.method ?? 'GET', auth: new Headers(init?.headers).get('authorization'), body: init?.body ? JSON.parse(String(init.body)) : undefined });
      if (init?.method === 'PUT') return new Response(JSON.stringify({ error: 'Managers can add and remove beta testers.' }), { status: 403 });
      return new Response(JSON.stringify({ role: 'manager', people: [] }), { status: 200 });
    }) as unknown as typeof fetch;
    const api = httpAdminApi('https://srv.test', async () => 'tok', f);
    expect(await api.me()).toBe('manager');
    await expect(api.setRole('a@b.co', 'admin')).rejects.toThrow('Managers can add and remove beta testers.');
    expect(seen.map((s) => `${s.method} ${s.url}`)).toEqual(['GET https://srv.test/admin/me', 'PUT https://srv.test/admin/people/a%40b.co']);
    expect(seen[1]!.body).toEqual({ role: 'admin' });
    expect(seen.every((s) => s.auth === 'Bearer tok')).toBe(true);
  });
});
