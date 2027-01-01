/* The admin dashboard's data (AdminView.tsx). Everything lives on Primnox's
 * server (web/server/src/admin.ts); this calls it as the signed-in person. The
 * local mock gets an in-memory twin in which the person signed in is an admin. */
import { inTime, said } from './said';
import type { Range, Trends } from './adminTrends';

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
/** Files made on AWS Lambda in the last 24 hours (web/server/src/machine.ts). Null where it isn't set up. */
export type FilesToday = { on: boolean; today: number; most: number };
export type Controls = { notice: { id: string; text: string; kind: 'info' | 'warning'; until: string } | null; off: string[] };
export type NewControls = { notice: { text: string; kind: 'info' | 'warning'; hours: number } | null; off: string[] };

export interface AdminApi {
  server(): Promise<{ health: ServerHealth | null; controls: Controls; reported?: ReportedShare[]; files?: FilesToday | null }>;
  /** Day by day, and as many days before (web/server/src/trends.ts). */
  trends(days: Range): Promise<Trends>;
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
    trends: (days) => call<Trends>('GET', `/admin/trends?days=${days}`),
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

/** Made-up numbers for the local mock, so that the dashboard can be looked at with something in it. The same ones each time. */
function sampleAdmin() {
  const ago = (ms: number) => new Date(Date.now() - ms).toISOString();
  const H = 3_600_000;
  const wave = (i: number, seed: number) => Math.abs(Math.sin(i * 1.7 + seed) * 0.5 + Math.sin(i * 0.43 + seed * 2) * 0.5);
  const day = (back: number): Trends['daily'][number] => {
    const grow = Math.max(0, 1 - back / 110);
    const people = Math.round(grow * (4 + 9 * wave(back, 1)));
    const replies = people * 6 + Math.round(20 * wave(back, 2) * grow);
    return { day: new Date(Date.now() - back * 24 * H).toISOString().slice(0, 10), replies, failed: back === 6 ? Math.round(replies * 0.4) : Math.round(replies * 0.04 * wave(back, 3)), people, joined: wave(back, 4) > 0.55 ? 1 + (back % 2) : 0, spend_usd: back > 30 ? null : Math.round(replies * 0.21) / 100 };
  };
  const total = (from: number, to: number) => {
    const d = Array.from({ length: to - from }, (_, i) => day(from + i));
    const add = (f: (x: Trends['daily'][number]) => number) => d.reduce((n, x) => n + f(x), 0);
    return { replies: add((x) => x.replies), failed: add((x) => x.failed), people: Math.max(...d.map((x) => x.people)) + 3, joined: add((x) => x.joined), spend_usd: to > 31 ? null : add((x) => x.spend_usd ?? 0) };
  };
  return {
    trends: (days: Range): Trends => ({ days, daily: Array.from({ length: days }, (_, i) => day(days - 1 - i)), now: { ...total(0, days), spend_usd: total(0, Math.min(days, 31)).spend_usd }, before: total(days, 2 * days) }),
    health: {
      up_s: 51 * 3600, memory_mb: 148, peak_mb: 212, database_ms: 9, waits_ms: 31, last_minutes: { minutes: 10, requests: 412, failed: 0, slow: 1 },
      errors: [{ at: ago(5 * H), route: '/records', status: 503, what: 'ETIMEDOUT: timeout' }],
      runs: [
        { started_at: ago(51 * H), last_seen_at: ago(0), how: 'running' as const, version: 'a1b2c3d', peak_mb: 212, requests: 81_204, failed: 3 },
        { started_at: ago(80 * H), last_seen_at: ago(51 * H), how: 'broke_off' as const, version: '9f8e7d6', peak_mb: 498, requests: 40_911, failed: 57 },
      ],
    } satisfies ServerHealth,
    models: [
      { model: 'deepseek/deepseek-v4.1-flash-1214', turns: 402, failed: 9, first_token_ms: 1240, output_tokens: 288_000 },
      { model: 'google/gemini-3-flash', turns: 131, failed: 2, first_token_ms: 980, output_tokens: 96_400 },
      { model: 'meta-llama/llama-5-scout:free', turns: 38, failed: 11, first_token_ms: 4100, output_tokens: 17_300 },
    ],
    people: [
      { email: 'asha@example.com', role: null, joined: 24, web: 2, pc: null, month: null, replies: 0 },
      { email: 'kiran@example.com', role: 'beta_tester', joined: 900, web: 0.4, pc: 30, month: 0.91, replies: 64, until: 2 },
      { email: 'meera.raghunathan@example.com', role: 'beta_tester', joined: 1400, web: null, pc: 5, month: 0.37, replies: 41 },
      { email: 'li@example.com', role: 'manager', joined: 2100, web: 70, pc: null, month: 0.02, replies: 3 },
      { email: 'noor@example.com', role: 'beta_tester', joined: null, web: null, pc: null, month: null, replies: 0 },
    ] as { email: string; role: Role | null; joined: number | null; web: number | null; pc: number | null; month: number | null; replies: number; until?: number }[],
    ago,
    H,
  };
}

const NO_LIMITS: Limits = { five_hour_usd: null, week_usd: null, month_usd: null };

/** The local mock: the person signed in is an admin. Same rules as the server's, roughly. */
export function memoryAdminApi(myEmail: () => string | null, full = false): AdminApi {
  const all = sampleAdmin();
  /** `full`: with made-up people and numbers, for looking at it. */
  const sample = full ? all : { ...all, people: [], models: [], health: null };
  let controls: Controls = { notice: null, off: [] };
  const roles = new Map<string, { role: Role; paused: boolean; limits: Limits }>();
  for (const p of sample.people) if (p.role) roles.set(p.email, { role: p.role, paused: false, limits: { ...NO_LIMITS } });
  const log: LogEntry[] = !full ? [] : [
    { id: 4, at: sample.ago(2 * sample.H), actor: 'li@example.com', action: 'credit.approved', target: 'kiran@example.com', detail: { kind: 'more' } },
    { id: 3, at: sample.ago(3 * sample.H), actor: 'li@example.com', action: 'role.given', target: 'meera.raghunathan@example.com', detail: { to: 'beta_tester' } },
    { id: 2, at: sample.ago(27 * sample.H), actor: 'sam@example.com', action: 'controls.changed', target: 'everybody', detail: { off: ['files'], notice: null } },
    { id: 1, at: sample.ago(60 * sample.H), actor: 'sam@example.com', action: 'invited', target: 'noor@example.com', detail: { role: 'beta_tester' } },
  ];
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
    const it = sample.people.find((x) => x.email === email);
    const back = (h: number | null | undefined) => (h === null || h === undefined ? null : sample.ago(h * sample.H));
    if (it)
      return {
        email, role: r?.role ?? null, joined_at: back(it.joined), confirmed: it.joined !== null, last_sign_in_at: back(it.joined), paused: !!r?.paused, limits: r?.limits ?? { ...NO_LIMITS },
        turns_7d: it.replies, last_turn_at: back(it.web ?? it.pc), notice_seen: true, places: [], web_seen_at: back(it.web), pc_seen_at: back(it.pc), pc: it.pc === null ? null : 'Primnox desktop 2.0.0 · Windows 11',
        credit: it.month === null || !r ? null : { month_usd: it.month, limit_usd: 1, paused_until: it.until ? new Date(Date.now() + it.until * sample.H).toISOString() : null, paused_window: it.until ? 'five_hour' : null },
      };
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
          ...(full ? { accounts: 5, confirmed: 5, signed_in_7d: 4, used_7d: 5, web_7d: 4, pc_7d: 2, chatting_7d: 3 } : { accounts: 1, confirmed: 1, signed_in_7d: 1, used_7d: 1, web_7d: 1, pc_7d: 0, chatting_7d: 0 }),
          admins: list.filter((r) => r.role === 'admin').length,
          managers: list.filter((r) => r.role === 'manager').length,
          testers: list.filter((r) => r.role === 'beta_tester').length,
          waiting: full ? 1 : Math.max(0, roles.size - 1),
          paused_now: (full ? 1 : 0) + list.filter((r) => r.paused).length,
        },
        spend: { today_usd: 0.14, week_usd: 1.02, month_usd: 1.3 },
        replies_7d: { turns: 571, failed: 22, first_token_ms: 1370, total_ms: 8200, input_tokens: 4_210_000, output_tokens: 401_700 },
        models: sample.models,
        daily: sample.trends(7).daily.map((d) => ({ day: d.day, turns: d.replies, failed: d.failed })),
        builds: [{ label: 'Primnox desktop 2.0.0-alpha.7 · Windows 11', pcs: 3 }, { label: 'Primnox desktop 2.0.0-alpha.6 · Windows 10', pcs: 1 }],
      };
    },
    async server() {
      ensureMe();
      return { health: sample.health, controls, reported: [], files: { on: !controls.off.includes('files'), today: 41, most: 600 } };
    },
    async setControls(next) {
      ensureMe();
      controls = { notice: next.notice && { id: String(Date.now()), text: next.notice.text, kind: next.notice.kind, until: new Date(Date.now() + next.notice.hours * 3_600_000).toISOString() }, off: next.off };
      note('controls.changed', 'everybody', { off: next.off, notice: next.notice?.text ?? null });
      return controls;
    },
    async trends(days) {
      ensureMe();
      return sample.trends(days);
    },
    async settleShare() {
      ensureMe();
      return { ok: true };
    },
    async people() {
      ensureMe();
      return [...new Set([...roles.keys(), ...sample.people.map((p) => p.email)])].map(person);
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
