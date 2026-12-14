/* The admin dashboard's data (Settings › Account on the web, AdminSection.tsx).
 * The roles live on Primnox's server (web/server/src/admin.ts); this calls it
 * as the signed-in person. The local mock gets an in-memory twin in which the
 * person signed in is an admin. */

export type Role = 'admin' | 'manager' | 'beta_tester';

export type Person = {
  email: string;
  role: Role | null;
  joined_at: string | null;
  confirmed: boolean;
  last_sign_in_at: string | null;
  credit: null | { month_usd: number | null; limit_usd: number; paused_until: string | null; paused_window: string | null };
};

export interface AdminApi {
  me(): Promise<Role | null>;
  people(): Promise<Person[]>;
  setRole(email: string, role: Role | null): Promise<void>;
}

export class AdminError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export function httpAdminApi(base: string, accessToken: () => Promise<string>, f: typeof fetch = (...a) => fetch(...a)): AdminApi {
  const call = async (method: string, path: string, body?: unknown) => {
    const res = await f(`${base}${path}`, {
      method,
      headers: { authorization: `Bearer ${await accessToken()}`, ...(body !== undefined ? { 'content-type': 'application/json' } : {}) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const json = (await res.json().catch(() => ({}))) as { error?: string };
    if (!res.ok) throw new AdminError(res.status, json.error || 'Primnox’s server didn’t take that. Try again.');
    return json as Record<string, unknown>;
  };
  return {
    me: async () => ((await call('GET', '/admin/me')).role as Role | null) ?? null,
    people: async () => ((await call('GET', '/admin/people')).people as Person[]) ?? [],
    setRole: async (email, role) => {
      await call('PUT', `/admin/people/${encodeURIComponent(email)}`, { role });
    },
  };
}

/** The local mock: the person signed in is an admin. Same rules as the server's. */
export function memoryAdminApi(myEmail: () => string | null): AdminApi {
  const roles = new Map<string, Role>();
  const me = () => (myEmail() ?? '').toLowerCase();
  const ensureMe = () => {
    if (me() && !roles.has(me())) roles.set(me(), 'admin');
  };
  return {
    async me() {
      ensureMe();
      return roles.get(me()) ?? null;
    },
    async people() {
      ensureMe();
      return [...roles].map(([email, role]) => ({
        email,
        role,
        joined_at: email === me() ? new Date().toISOString() : null,
        confirmed: email === me(),
        last_sign_in_at: email === me() ? new Date().toISOString() : null,
        credit: null,
      }));
    },
    async setRole(email, role) {
      const e = email.trim().toLowerCase();
      if (e === me() && role !== 'admin') throw new AdminError(403, 'You can’t remove your own admin role. Ask another admin to do it.');
      if (role) roles.set(e, role);
      else roles.delete(e);
    },
  };
}
