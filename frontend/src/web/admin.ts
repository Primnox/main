/* The admin dashboard's data (AdminView.tsx). Everything lives on Primnox's
 * server (web/server/src/admin.ts); this calls it as the signed-in person. The
 * local mock gets an in-memory twin in which the person signed in is an admin. */
import { inTime, said } from './said';

export type Role = 'admin' | 'manager' | 'beta_tester';
/** Where a person's AI credits have a key. */
export type Place = 'web' | 'desktop';
export type Limits = { five_hour_usd: number | null; week_usd: number | null; month_usd: number | null };

export type Person = {
  email: string;
  role: Role | null;
  joined_at: string | null;
  confirmed: boolean;
  last_sign_in_at: string | null;
  paused: boolean;
  limits: Limits;
  turns_7d: number;
  last_turn_at: string | null;
  notice_seen: boolean;
  /* What says where they use Primnox. Not from an older server: the page and the desktop app go out on their own days. */
  places?: Place[];
  web_seen_at?: string | null;
  /** From the desktop app's check-in, with what it runs ("Primnox desktop 2.0.0 · Windows 11"). Null too when switched off. */
  pc_seen_at?: string | null;
  pc?: string | null;
  credit: null | { month_usd: number | null; limit_usd: number; paused_until: string | null; paused_window: string | null };
};

export type Window = { usedUsd: number; limitUsd: number };
export type Usage = {
  fiveHour: Window;
  week: Window;
  month: { usedUsd: number | null; limitUsd: number; resetsAt: number };
  pausedUntil: number | null;
  pausedWindow: string | null;
};

export type TurnStat = {
  at: string;
  model: string;
  input_tokens: number | null;
  output_tokens: number | null;
  first_token_ms: number | null;
  total_ms: number | null;
  status: string;
  error_code: string | null;
  tier?: 'free' | 'low' | 'medium' | null;
  rerouted?: boolean;
  served_model?: string | null;
  reason?: string | null;
};

export type LogEntry = { id: number; at: string; actor: string; action: string; target: string | null; detail: Record<string, unknown> | null };

export type PersonDetail = { person: Person; usage: Usage | null; turns: TurnStat[]; log: LogEntry[]; pcs?: { label: string | null; last_seen_at: string }[]; can_read_chats: boolean };

export type Overview = {
  people: {
    accounts: number;
    confirmed: number;
    signed_in_7d: number;
    /** Used it on the web, on a PC, or both: each person once. */
    used_7d?: number;
    web_7d?: number;
    pc_7d?: number;
    chatting_7d: number;
    admins: number;
    managers: number;
    testers: number;
    waiting: number;
    paused_now: number;
  };
  spend: { today_usd: number; week_usd: number; month_usd: number };
  replies_7d: {
    turns: number;
    failed: number;
    first_token_ms: number | null;
    total_ms: number | null;
    input_tokens: number;
    output_tokens: number;
  };
  models: { model: string; turns: number; failed: number; first_token_ms: number | null; output_tokens: number }[];
  daily: { day: string; turns: number; failed: number }[];
  /** Everybody's incognito replies added up, by model. Whose they were isn't known to anybody. */
  incognito_7d?: { model: string; chats: number; replies: number; failed: number; first_token_ms: number | null; total_ms: number | null }[];
  /** What the PCs seen in the last 30 days run. */
  builds?: { label: string; pcs: number }[];
};

/** Somebody asked for AI credits (web/server/src/credits.ts). "more": they have them, and they are used up for now. */
export type AdminRequest = {
  id: string;
  email: string;
  kind: 'first' | 'more';
  note: string | null;
  state: 'pending' | 'approved' | 'declined';
  at: string;
  joined_at: string | null;
  answered_at: string | null;
  answered_by: string | null;
};

/** A sealed vault row and sealed records, as the server keeps them. */
export type SealedChats = {
  vault: Record<string, unknown> | null;
  records: { id: string; kind: 'conv' | 'turn'; conversation_id: string | null; seq: number; ts: number; deleted: boolean; body: string | null }[];
};

/** How Primnox's server is (web/server/src/health.ts). Numbers, and errors without anybody's words in them. */
export type ServerHealth = {
  up_s: number;
  memory_mb: number;
  peak_mb: number;
  database_ms: number | null;
  waits_ms: number;
  last_minutes: { minutes: number; requests: number; failed: number; slow: number };
  errors: { at: string; route: string; status: number; what: string }[];
  runs: { started_at: string; last_seen_at: string; how: 'running' | 'stopped' | 'broke_off'; version: string | null; peak_mb: number; requests: number; failed: number }[];
};
/** The key is there because whoever reported it gave the link. */
export type ReportedShare = { id: string; key: string | null; reports: number; reported_at: string | null };
export type Controls = { notice: { id: string; text: string; kind: 'info' | 'warning'; until: string } | null; off: string[] };
export type NewControls = { notice: { text: string; kind: 'info' | 'warning'; hours: number } | null; off: string[] };

export interface AdminApi {
  server(): Promise<{ health: ServerHealth | null; controls: Controls; reported?: ReportedShare[] }>;
  setControls(next: NewControls): Promise<Controls>;
  /** A shared chat somebody reported: taken down, or left. */
  settleShare(id: string, down: boolean): Promise<{ ok: boolean }>;
  me(): Promise<Role | null>;
  overview(): Promise<Overview>;
  people(): Promise<Person[]>;
  person(email: string): Promise<PersonDetail>;
  setRole(email: string, role: Role | null): Promise<void>;
  setCredit(email: string, change: { paused?: boolean; limits?: Partial<Limits> }): Promise<void>;
  freshKey(email: string): Promise<void>;
  invite(email: string, role: Role): Promise<void>;
  log(before?: number): Promise<LogEntry[]>;
  requests(): Promise<AdminRequest[]>;
  answer(id: string, approve: boolean): Promise<void>;
  chats(email: string): Promise<SealedChats>;
  /** A one-use address that opens the docs (staff only; web/server/src/docs.ts). */
  docsLink(): Promise<string>;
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
  const call = async <T = Record<string, unknown>>(method: string, path: string, body?: unknown): Promise<T> => {
    const res = await f(`${base}${path}`, {
      method,
      signal: inTime(),
      headers: { authorization: `Bearer ${await accessToken()}`, ...(body !== undefined ? { 'content-type': 'application/json' } : {}) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const json = (await res.json().catch(() => ({}))) as { error?: string };
    if (!res.ok) throw new AdminError(res.status, said(json, 'Primnox’s server refused that. Try again.'));
    return json as T;
  };
  const p = (email: string) => `/admin/people/${encodeURIComponent(email)}`;
  return {
    me: async () => (await call<{ role: Role | null }>('GET', '/admin/me')).role ?? null,
    overview: () => call<Overview>('GET', '/admin/overview'),
    server: () => call('GET', '/admin/server'),
    setControls: (next) => call('PUT', '/admin/controls', next),
    settleShare: (id, down) => call('PUT', `/admin/shares/${encodeURIComponent(id)}`, { down }),
    people: async () => (await call<{ people: Person[] }>('GET', '/admin/people')).people ?? [],
    person: (email) => call<PersonDetail>('GET', p(email)),
    setRole: async (email, role) => {
      await call('PUT', p(email), { role });
    },
    setCredit: async (email, change) => {
      await call('PUT', `${p(email)}/credit`, change);
    },
    freshKey: async (email) => {
      await call('POST', `${p(email)}/fresh-key`, {});
    },
    invite: async (email, role) => {
      await call('POST', '/admin/invite', { email, role });
    },
    log: async (before) => (await call<{ log: LogEntry[] }>('GET', `/admin/log${before ? `?before=${before}` : ''}`)).log ?? [],
    requests: async () => (await call<{ requests: AdminRequest[] }>('GET', '/admin/requests')).requests ?? [],
    answer: async (id, approve) => {
      await call('POST', `/admin/requests/${encodeURIComponent(id)}`, { approve });
    },
    chats: (email) => call<SealedChats>('GET', `${p(email)}/chats`),
    docsLink: async () => `${base}${(await call<{ path: string }>('POST', '/docs/ticket', {})).path}`,
  };
}

const NO_LIMITS: Limits = { five_hour_usd: null, week_usd: null, month_usd: null };

/** The local mock: the person signed in is an admin. Same rules as the server's, roughly. */
export function memoryAdminApi(myEmail: () => string | null): AdminApi {
  let controls: Controls = { notice: null, off: [] };
  const roles = new Map<string, { role: Role; paused: boolean; limits: Limits }>();
  const log: LogEntry[] = [];
  const asked: AdminRequest[] = [
    { id: '1', email: 'asha@example.com', kind: 'first', note: 'For my thesis on tides. I have no card to pay with.', state: 'pending', at: new Date(Date.now() - 3_600_000).toISOString(), joined_at: new Date(Date.now() - 86_400_000).toISOString(), answered_at: null, answered_by: null },
    { id: '2', email: 'kiran@example.com', kind: 'more', note: null, state: 'pending', at: new Date(Date.now() - 600_000).toISOString(), joined_at: null, answered_at: null, answered_by: null },
  ];
  const me = () => (myEmail() ?? '').toLowerCase();
  const ensureMe = () => {
    if (me() && !roles.has(me())) roles.set(me(), { role: 'admin', paused: false, limits: { ...NO_LIMITS } });
  };
  const note = (action: string, target: string, detail: Record<string, unknown> | null = null) =>
    log.unshift({ id: log.length + 1, at: new Date().toISOString(), actor: me(), action, target, detail });
  const person = (email: string): Person => {
    const r = roles.get(email);
    const mine = email === me();
    return {
      email,
      role: r?.role ?? null,
      joined_at: mine ? new Date().toISOString() : null,
      confirmed: mine,
      last_sign_in_at: mine ? new Date().toISOString() : null,
      paused: !!r?.paused,
      limits: r?.limits ?? { ...NO_LIMITS },
      turns_7d: 0,
      last_turn_at: null,
      notice_seen: mine,
      places: [],
      web_seen_at: mine ? new Date().toISOString() : null,
      pc_seen_at: null,
      pc: null,
      credit: null,
    };
  };
  return {
    async me() {
      ensureMe();
      return roles.get(me())?.role ?? null;
    },
    async overview() {
      ensureMe();
      const list = [...roles.values()];
      return {
        people: {
          accounts: 1,
          confirmed: 1,
          signed_in_7d: 1,
          used_7d: 1,
          web_7d: 1,
          pc_7d: 0,
          chatting_7d: 0,
          admins: list.filter((r) => r.role === 'admin').length,
          managers: list.filter((r) => r.role === 'manager').length,
          testers: list.filter((r) => r.role === 'beta_tester').length,
          waiting: Math.max(0, roles.size - 1),
          paused_now: list.filter((r) => r.paused).length,
        },
        spend: { today_usd: 0, week_usd: 0, month_usd: 0 },
        replies_7d: { turns: 0, failed: 0, first_token_ms: null, total_ms: null, input_tokens: 0, output_tokens: 0 },
        models: [],
        daily: [],
        builds: [],
      };
    },
    async server() {
      ensureMe();
      return { health: null, controls };
    },
    async setControls(next) {
      ensureMe();
      controls = { notice: next.notice && { id: String(Date.now()), text: next.notice.text, kind: next.notice.kind, until: new Date(Date.now() + next.notice.hours * 3_600_000).toISOString() }, off: next.off };
      note('controls.changed', 'everybody', { off: next.off, notice: next.notice?.text ?? null });
      return controls;
    },
    async settleShare() {
      ensureMe();
      return { ok: true };
    },
    async people() {
      ensureMe();
      return [...roles.keys()].map(person);
    },
    async person(email) {
      const e = email.trim().toLowerCase();
      return { person: person(e), usage: null, turns: [], log: log.filter((l) => l.target === e), pcs: [], can_read_chats: e === me() };
    },
    async requests() {
      return asked.map((q) => ({ ...q }));
    },
    async answer(id, approve) {
      const q = asked.find((x) => x.id === id && x.state === 'pending');
      if (!q) throw new AdminError(409, 'Somebody has answered this one already.');
      Object.assign(q, { state: approve ? 'approved' : 'declined', answered_at: new Date().toISOString(), answered_by: me() });
      if (approve && !roles.has(q.email)) roles.set(q.email, { role: 'beta_tester', paused: false, limits: { ...NO_LIMITS } });
      note(approve ? 'credit.approved' : 'credit.declined', q.email, { kind: q.kind });
    },
    async setRole(email, role) {
      const e = email.trim().toLowerCase();
      if (e === me() && role !== 'admin') throw new AdminError(403, 'You can’t remove your own admin role. Ask another admin to do it.');
      if (role) roles.set(e, { paused: false, limits: { ...NO_LIMITS }, ...roles.get(e), role });
      else roles.delete(e);
      note(role ? 'role.given' : 'role.removed', e, { to: role });
    },
    async setCredit(email, change) {
      const e = email.trim().toLowerCase();
      const r = roles.get(e);
      if (!r) throw new AdminError(400, 'Give them a role first: AI credits come with a role.');
      if (change.paused !== undefined) r.paused = change.paused;
      if (change.limits) r.limits = { ...r.limits, ...change.limits };
      note('credit.changed', e, change as Record<string, unknown>);
    },
    async freshKey(email) {
      note('credit.fresh_key', email.trim().toLowerCase());
    },
    async invite(email, role) {
      const e = email.trim().toLowerCase();
      roles.set(e, { paused: false, limits: { ...NO_LIMITS }, ...roles.get(e), role });
      note('invited', e, { role });
    },
    async log() {
      return [...log];
    },
    async chats() {
      throw new AdminError(404, 'The local mock keeps no one else’s chats.');
    },
    async docsLink() {
      throw new AdminError(404, 'The docs open from Primnox’s server, which the local mock doesn’t have.');
    },
  };
}
