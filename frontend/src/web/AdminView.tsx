/* The admin dashboard (the Admin item in the sidebar, for admins and managers), one screen for Primnox Web and the
 * desktop app. On the web its /web/admin/* calls are answered by WebBackend (admin.ts), on a PC by the app's own service
 * (backend/primnox2/account/admin_proxy.py); both ask Primnox's server (web/server/src/admin.ts), which checks every
 * permission again and counts the web and the PCs together. This page only hides what someone can't use.
 *
 *   Overview   people, AI credits spent, how replies went (no text), what the PCs run
 *   People     roles, invitations, and a panel per person: where they use it,
 *              AI credits (pause, limits, a fresh key), recent replies, history, and
 *              (admins, for people shown the beta condition) their chats on the web
 *   Requests   who asked for AI credits, with yes and no
 *   Activity   who changed what, and who opened whose chats */
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { inTauri } from '../lib/updates';
import {
  Badge,
  Body1,
  Button,
  Caption1,
  Checkbox,
  Dropdown,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Link,
  Option,
  OverlayDrawer,
  DrawerBody,
  DrawerHeader,
  DrawerHeaderTitle,
  ProgressBar,
  Subtitle1,
  Subtitle2,
  Switch,
  Tab,
  TabList,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Title2,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner, PnxAdd, PnxBook, PnxDelete, PnxDismiss, PnxSearch, PnxSync } from '@primnox/ui';
import { Dialog } from '../app/Dialog';
import { API, errorText } from '../lib/crs';
import { openChats, type OpenedChat } from './adminChats';
import type { AdminRequest, LogEntry, Overview, Person, PersonDetail, Role, SealedChats } from './admin';
import { ServerTab } from './ServerTab';
import { amount, didWhat, everyDay, howItEnded, lastUsed, ROLE_NAME as LABEL, shortModel, usd, when } from './adminWords';

const useStyles = makeStyles({
  page: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL, padding: '24px 28px 48px', maxWidth: '1200px', width: '100%', boxSizing: 'border-box', margin: '0 auto' },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, flexWrap: 'wrap' },
  grow: { flex: 1 },
  tiles: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: tokens.spacingHorizontalM },
  tile: {
    display: 'flex',
    flexDirection: 'column',
    gap: '4px',
    padding: '14px 16px',
    borderRadius: tokens.borderRadiusXLarge,
    backgroundColor: tokens.colorNeutralBackground2,
    border: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  tileValue: { fontSize: '26px', lineHeight: '32px', fontWeight: tokens.fontWeightSemibold },
  dim: { color: tokens.colorNeutralForeground3 },
  section: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  chart: { display: 'flex', alignItems: 'flex-end', gap: '6px', height: '120px', padding: '8px 0' },
  barCol: { flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '4px', height: '100%', justifyContent: 'flex-end' },
  bar: { width: '100%', maxWidth: '28px', borderRadius: '4px 4px 0 0', backgroundColor: tokens.colorBrandBackground, minHeight: '2px' },
  barFail: { backgroundColor: tokens.colorPaletteRedBackground3 },
  tableWrap: { overflowX: 'auto', borderRadius: tokens.borderRadiusXLarge, border: `1px solid ${tokens.colorNeutralStroke2}` },
  row: { cursor: 'pointer' },
  /* Wide enough that the role menu never sits on the next column; narrower windows scroll sideways. */
  peopleTable: { minWidth: '1040px' },
  roleMenu: { minWidth: '140px' },
  name: { color: tokens.colorNeutralForeground1, textAlign: 'left', wordBreak: 'break-word' },
  form: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap', alignItems: 'flex-end' },
  email: { minWidth: '240px', flex: '1 1 240px' },
  drawer: { width: 'min(620px, 100vw)' },
  panel: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL, paddingBottom: '32px' },
  meter: { display: 'flex', flexDirection: 'column', gap: '4px' },
  meterHead: { display: 'flex', justifyContent: 'space-between' },
  /* 0, not auto: an input is never narrower than 20 letters by itself, so the last box ran off the panel, and on a phone the
     whole panel could be pushed sideways. */
  limits: { display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: tokens.spacingHorizontalS },
  limit: { width: '100%', minWidth: 0 },
  repliesTable: { minWidth: '540px' },
  wide: { width: '34%' },
  emails: { width: '21%' },
  roles: { width: '15%' },
  account: { width: '12%' },
  used: { width: '14%' },
  narrow: { width: '11%' },
  buildName: { width: '75%' },
  words: { overflowWrap: 'anywhere' },
  actions: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap', alignItems: 'center' },
  chatList: { display: 'flex', flexDirection: 'column', gap: '4px' },
  chatItem: {
    textAlign: 'left',
    padding: '10px 12px',
    borderRadius: tokens.borderRadiusLarge,
    border: `1px solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    cursor: 'pointer',
    color: tokens.colorNeutralForeground1,
    ':hover': { backgroundColor: tokens.colorNeutralBackground2Hover },
  },
  turn: { display: 'flex', flexDirection: 'column', gap: '6px', padding: '10px 0', borderBottom: `1px solid ${tokens.colorNeutralStroke3}` },
  q: { whiteSpace: 'pre-wrap', fontWeight: tokens.fontWeightSemibold },
  a: { whiteSpace: 'pre-wrap', color: tokens.colorNeutralForeground2 },
});

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await fetch(`${API}/web/admin${path}`, {
    method,
    ...(body !== undefined ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}),
  }).catch((e: unknown) => {
    throw new Error(errorText(e)); // "Failed to fetch" stood in a red box
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j?.detail === 'string' ? j.detail : (j?.detail?.message ?? 'That didn’t work. Try again.'));
  return j as T;
}
const who = (email: string) => `/people/${encodeURIComponent(email)}`;

const secs = (ms: number | null | undefined) => (ms === null || ms === undefined ? '—' : `${(ms / 1000).toFixed(1)} s`);
const big = (n: number) => (n >= 1_000_000 ? `${short(n / 1_000_000)}M` : n >= 1000 ? `${short(n / 1000)}k` : String(n));
const short = (n: number) => n.toFixed(n < 100 ? 1 : 0).replace(/\.0$/, '');
const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`;

/** Read again when the window is come back to, and once a minute while it is looked at: an admin's page left open said
 *  what had been true that morning. */
function useFresh(load: () => void) {
  useEffect(() => {
    load();
    const again = () => document.visibilityState === 'visible' && load();
    const t = setInterval(again, 60_000);
    window.addEventListener('focus', again);
    return () => {
      clearInterval(t);
      window.removeEventListener('focus', again);
    };
  }, [load]);
}

/** What is being done, said where it was asked for: most changes wait for OpenRouter, a few seconds. */
function Doing({ text }: { text: string | null }) {
  const s = useStyles();
  return text ? (
    <div className={s.actions} role="status">
      <GooSpinner size="tiny" />
      <Caption1>{text}</Caption1>
    </div>
  ) : null;
}

/** Taking a role away ends their AI credits at once, and it was one slip in a menu away. */
function TakeRole({ email, onYes, onClose }: { email: string | null; onYes: (email: string) => void; onClose: () => void }) {
  const last = useRef('');
  if (email) last.current = email; // still said while the dialog goes
  return (
    <Dialog open={!!email} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>Remove their role?</DialogTitle>
          <DialogContent>
            <Body1 as="p" block>
              {last.current} loses their AI credits, on the web and on their PC, and any limits set for them. Their account and their chats stay.
            </Body1>
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button
              appearance="primary"
              onClick={() => {
                onClose();
                onYes(last.current);
              }}
            >
              Remove role
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

function Tile({ label, value, note }: { label: string; value: string; note?: string }) {
  const s = useStyles();
  return (
    <div className={s.tile}>
      <Caption1 className={s.dim}>{label}</Caption1>
      <span className={s.tileValue}>{value}</span>
      {note && <Caption1 className={s.dim}>{note}</Caption1>}
    </div>
  );
}

function Problem({ text }: { text: string | null }) {
  return text ? (
    <MessageBar intent="error" layout="multiline">
      <MessageBarBody>{text}</MessageBarBody>
    </MessageBar>
  ) : null;
}

// ── Overview ────────────────────────────────────────────────────────────────

function OverviewTab() {
  const s = useStyles();
  const [o, setO] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    setError(null);
    call<Overview>('GET', '/overview').then(setO, (e: Error) => setError(e.message));
  }, []);
  useFresh(load);
  if (error && !o) return <Problem text={error} />;
  if (!o) return <Caption1 className={s.dim}>Loading…</Caption1>;
  const r = o.replies_7d;
  const daily = everyDay(o.daily);
  const peak = Math.max(1, ...daily.map((d) => d.turns));
  return (
    <>
      <Problem text={error} />
      <div className={s.head}>
        <Subtitle1>People</Subtitle1>
        <span className={s.grow} />
        <Button appearance="subtle" icon={<PnxSync />} onClick={load}>
          Refresh
        </Button>
      </div>
      <div className={s.tiles}>
        <Tile label="Accounts" value={String(o.people.accounts)} note={`${o.people.confirmed} confirmed`} />
        {o.people.used_7d === undefined ? (
          <Tile label="Signed in this week" value={String(o.people.signed_in_7d)} />
        ) : (
          <Tile label="Used it this week" value={String(o.people.used_7d)} note={`${o.people.web_7d ?? 0} on the web · ${o.people.pc_7d ?? 0} on a PC`} />
        )}
        <Tile label="Chatting this week" value={String(o.people.chatting_7d)} note="on AI credits" />
        <Tile label="With a role" value={String(o.people.testers + o.people.managers + o.people.admins)} note={[many(o.people.testers, 'tester'), many(o.people.managers, 'manager'), many(o.people.admins, 'admin')].join(' · ')} />
        <Tile label="Waiting to sign up" value={String(o.people.waiting)} />
        <Tile label="Paused now" note="limit reached, or by an admin" value={String(o.people.paused_now)} />
      </div>

      <Subtitle1>AI credits spent</Subtitle1>
      <div className={s.tiles}>
        <Tile label="Today (UTC)" value={usd(o.spend.today_usd)} />
        <Tile label="Last 7 days" value={usd(o.spend.week_usd)} />
        <Tile label="This month" value={usd(o.spend.month_usd)} />
      </div>

      <Subtitle1>Replies, last 7 days</Subtitle1>
      <div className={s.tiles}>
        <Tile label="Replies" value={big(r.turns)} note={r.turns ? `${Math.round((100 * r.failed) / r.turns)}% failed` : undefined} />
        <Tile label="First word after" value={secs(r.first_token_ms)} note="on average" />
        <Tile label="Whole reply" value={secs(r.total_ms)} note="on average" />
        <Tile label="Tokens" value={`${big(r.input_tokens)} in`} note={`${big(r.output_tokens)} out`} />
      </div>

      {o.daily.length > 0 && (
        <div className={s.section}>
          <Caption1 className={s.dim}>Replies a day, last 14 days (red: failed)</Caption1>
          <div className={s.chart} role="img" aria-label="Replies a day for the last 14 days">
            {daily.map((d) => (
              <div key={d.day} className={s.barCol} title={`${d.day}: ${d.turns} replies, ${d.failed} failed`}>
                {d.failed > 0 && <div className={mergeClasses(s.bar, s.barFail)} style={{ height: `${(100 * d.failed) / peak}%` }} />}
                {d.turns > d.failed && <div className={s.bar} style={{ height: `${(100 * (d.turns - d.failed)) / peak}%` }} />}
                <Caption1 className={s.dim}>{d.day.slice(8)}</Caption1>
              </div>
            ))}
          </div>
        </div>
      )}

      {o.models.length > 0 && (
        <div className={s.tableWrap}>
          <Table size="small" aria-label="Models used">
            <TableHeader>
              <TableRow>
                <TableHeaderCell className={s.wide}>Model</TableHeaderCell>
                <TableHeaderCell>Replies</TableHeaderCell>
                <TableHeaderCell>Failed</TableHeaderCell>
                <TableHeaderCell>First word after</TableHeaderCell>
                <TableHeaderCell>Tokens out</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {o.models.map((m) => (
                <TableRow key={m.model}>
                  <TableCell className={s.words} title={m.model}>{shortModel(m.model)}</TableCell>
                  <TableCell>{m.turns}</TableCell>
                  <TableCell>{m.failed}</TableCell>
                  <TableCell>{secs(m.first_token_ms)}</TableCell>
                  <TableCell>{big(m.output_tokens)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {r.turns === 0 && <Body1 className={s.dim}>No replies on AI credits this week yet.</Body1>}

      {!!o.incognito_7d?.length && (
        <div className={s.section}>
          <Subtitle1>Incognito, last 7 days</Subtitle1>
          <Caption1 className={s.dim}>Added up over everybody. No account, chat or word is kept with it.</Caption1>
          <div className={s.tableWrap}>
            <Table size="small" aria-label="Incognito replies by model">
              <TableHeader>
                <TableRow>
                  <TableHeaderCell className={s.wide}>Model</TableHeaderCell>
                  <TableHeaderCell>Chats</TableHeaderCell>
                  <TableHeaderCell>Replies</TableHeaderCell>
                  <TableHeaderCell>Failed</TableHeaderCell>
                  <TableHeaderCell>First word after</TableHeaderCell>
                  <TableHeaderCell>Whole reply</TableHeaderCell>
                </TableRow>
              </TableHeader>
              <TableBody>
                {o.incognito_7d.map((m) => (
                  <TableRow key={m.model}>
                    <TableCell className={s.words} title={m.model}>{m.model === 'local' ? 'On their own PC' : m.model === 'other' ? 'Somewhere of their own' : shortModel(m.model)}</TableCell>
                    <TableCell>{m.chats}</TableCell>
                    <TableCell>{m.replies}</TableCell>
                    <TableCell>{m.failed}</TableCell>
                    <TableCell>{secs(m.first_token_ms)}</TableCell>
                    <TableCell>{secs(m.total_ms)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </div>
      )}

      {!!o.builds?.length && (
        <div className={s.section}>
          <Subtitle1>On people&rsquo;s PCs, last 30 days</Subtitle1>
          <div className={s.tableWrap}>
            <Table size="small" aria-label="Versions on people’s PCs">
              <TableHeader>
                <TableRow>
                  <TableHeaderCell className={s.buildName}>Version</TableHeaderCell>
                  <TableHeaderCell>PCs</TableHeaderCell>
                </TableRow>
              </TableHeader>
              <TableBody>
                {o.builds.map((b) => (
                  <TableRow key={b.label}>
                    <TableCell>{b.label}</TableCell>
                    <TableCell>{b.pcs}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </div>
      )}
    </>
  );
}

// ── Requests ─────────────────────────────────────────────────────────────────
function RequestsTab({ me, asked, error, reload }: { me: Role; asked: AdminRequest[] | null; error: string | null; reload: () => Promise<void> }) {
  const s = useStyles();
  const [busy, setBusy] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const answer = async (q: AdminRequest, approve: boolean) => {
    setBusy(q.id);
    setFailed(null);
    try {
      await call('POST', `/requests/${encodeURIComponent(q.id)}`, { approve });
    } catch (e) {
      setFailed((e as Error).message);
    }
    await reload();
    setBusy(null);
  };
  if (!asked) return error ? <Problem text={error} /> : <Caption1 className={s.dim}>Loading…</Caption1>;
  const open = asked.filter((q) => q.state === 'pending');
  const done = asked.filter((q) => q.state !== 'pending');
  return (
    <>
      <Problem text={error} />
      <Problem text={failed} />
      <div className={s.section}>
        <Subtitle1>Waiting for an answer</Subtitle1>
        <Caption1 className={s.dim}>Yes gives them the beta tester role, and Primnox pays for their replies up to the usual limits. Yes to “more” doubles that person’s limits.</Caption1>
        {open.length === 0 && <Body1>Nobody is waiting.</Body1>}
        {open.map((q) => (
          <div key={q.id} className={s.tile} role="group" aria-label={`Request from ${q.email}`}>
            <div className={s.head}>
              <Subtitle2>{q.email}</Subtitle2>
              {q.kind === 'more' && <Badge appearance="tint">Asking for more</Badge>}
              <span className={s.grow} />
              <Button disabled={busy !== null} onClick={() => void answer(q, false)}>No</Button>
              <Button appearance="primary" disabled={busy !== null || (q.kind === 'more' && me !== 'admin')} onClick={() => void answer(q, true)}>
                {busy === q.id ? 'Saving…' : q.kind === 'more' ? 'Yes, double their limits' : 'Yes, give credits'}
              </Button>
            </div>
            {q.note && <Body1 className={s.a}>{q.note}</Body1>}
            <Caption1 className={s.dim}>
              Asked {when(q.at)}
              {q.joined_at && ` · joined ${when(q.joined_at)}`}
              {q.kind === 'more' && me !== 'admin' && ' · only admins can give more'}
            </Caption1>
          </div>
        ))}
      </div>
      {done.length > 0 && (
        <div className={s.section}>
          <Subtitle1>Answered in the last 30 days</Subtitle1>
          {done.map((q) => (
            <Caption1 key={q.id} className={s.dim}>
              {q.email}: {q.state === 'approved' ? 'yes' : 'no'}, by {q.answered_by ?? 'someone'} {when(q.answered_at)}
            </Caption1>
          ))}
        </div>
      )}
    </>
  );
}

// ── People ──────────────────────────────────────────────────────────────────

function PeopleTab({ me, myEmail }: { me: Role; myEmail: string | null }) {
  const s = useStyles();
  const [people, setPeople] = useState<Person[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<Role>('beta_tester');
  const [sendLink, setSendLink] = useState(true);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [saving, setSaving] = useState<string | null>(null);
  /** Why the list couldn't be read. Apart from what went wrong with a change, which reading it again doesn't undo. */
  const [unread, setUnread] = useState<string | null>(null);
  const [taking, setTaking] = useState<string | null>(null);

  const load = useCallback(() => {
    call<{ people: Person[] }>('GET', '/people').then(
      (r) => {
        setPeople(r.people);
        setUnread(null);
      },
      (e: Error) => setUnread(e.message),
    );
  }, []);
  useFresh(load);

  const assignable: Role[] = me === 'admin' ? ['beta_tester', 'manager', 'admin'] : ['beta_tester'];
  const canEdit = (p: Person) => p.email !== myEmail && (me === 'admin' || p.role === null || p.role === 'beta_tester');

  const invite = async (e: FormEvent) => {
    e.preventDefault();
    const target = email.trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(target)) return setError('That doesn’t look like an email address.');
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const r = await call<{ sent: boolean }>('POST', '/invite', { email: target, role, send_link: sendLink });
      setNotice(
        r.sent
          ? `${target} is ${LABEL[role].toLowerCase()} now, and a sign-in link is on its way to them.`
          : `${target} will be ${LABEL[role].toLowerCase()} when they sign up at tester.primnox.tech.`,
      );
      setEmail('');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
      load();
    }
  };

  const setRoleOf = async (target: string, next: Role | null) => {
    setError(null);
    setNotice(null);
    setSaving(target);
    try {
      await call('PUT', who(target), { role: next });
      setNotice(next === null ? `${target} has no role now. Their AI credits are switched off.` : `${target} is ${LABEL[next].toLowerCase()} now.`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(null);
    }
    load();
  };

  const shown = useMemo(() => (people ?? []).filter((p) => !q.trim() || p.email.includes(q.trim().toLowerCase())), [people, q]);

  return (
    <>
      <form className={s.form} onSubmit={invite}>
        <Field label="Invite or give a role" className={s.email}>
          <Input type="email" placeholder="someone@example.com" value={email} onChange={(_, d) => setEmail(d.value)} />
        </Field>
        <Field label="Role">
          <Dropdown value={LABEL[role]} selectedOptions={[role]} onOptionSelect={(_, d) => d.optionValue && setRole(d.optionValue as Role)}>
            {assignable.map((r) => (
              <Option key={r} value={r}>
                {LABEL[r]}
              </Option>
            ))}
          </Dropdown>
        </Field>
        <Checkbox checked={sendLink} onChange={(_, d) => setSendLink(!!d.checked)} label="Email them a sign-in link" />
        <Button type="submit" appearance="primary" icon={<PnxAdd />} disabled={busy || !email.trim()}>
          {busy ? 'Inviting…' : 'Invite'}
        </Button>
      </form>
      <Caption1 className={s.dim}>
        Primnox&rsquo;s mail sender allows only a few emails an hour for now. If one doesn&rsquo;t send, the role still waits for them: they can make an account at tester.primnox.tech.
      </Caption1>
      <Problem text={error} />
      <Problem text={unread} />
      {notice && (
        <MessageBar intent="success" layout="multiline">
          <MessageBarBody>{notice}</MessageBarBody>
        </MessageBar>
      )}

      <div className={s.head}>
        <Input contentBefore={<PnxSearch />} placeholder="Find by email" value={q} onChange={(_, d) => setQ(d.value)} aria-label="Find a person by email" />
        <span className={s.grow} />
        <Button appearance="subtle" icon={<PnxSync />} onClick={load}>
          Refresh
        </Button>
      </div>

      <Doing text={saving && `Changing the role of ${saving}…`} />
      {!people ? (
        !unread && <Caption1 className={s.dim}>Loading…</Caption1>
      ) : shown.length === 0 ? (
        <Body1 className={s.dim}>Nobody has that in their email address.</Body1>
      ) : (
        <div className={s.tableWrap}>
          <Table size="small" aria-label="People" className={s.peopleTable}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell className={s.emails}>Email</TableHeaderCell>
                <TableHeaderCell className={s.roles}>Role</TableHeaderCell>
                <TableHeaderCell className={s.account}>Account</TableHeaderCell>
                <TableHeaderCell className={s.used}>Last used</TableHeaderCell>
                <TableHeaderCell className={s.account}>This month</TableHeaderCell>
                <TableHeaderCell className={s.narrow}>Replies (7 days)</TableHeaderCell>
                <TableHeaderCell>AI credits</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {shown.map((p) => (
                <TableRow key={p.email} className={s.row} onClick={() => setOpen(p.email)}>
                  <TableCell>
                    {/* A row can't be reached with the keyboard; this can. */}
                    <Link as="button" className={s.name} onClick={(e) => (e.stopPropagation(), setOpen(p.email))}>
                      {p.email}
                    </Link>
                  </TableCell>
                  <TableCell onClick={(e) => e.stopPropagation()}>
                    {canEdit(p) ? (
                      <Dropdown
                        size="small"
                        className={s.roleMenu}
                        aria-label={`Role for ${p.email}`}
                        disabled={saving !== null}
                        value={p.role ? LABEL[p.role] : 'No role'}
                        selectedOptions={[p.role ?? 'none']}
                        onOptionSelect={(_, d) => {
                          const next = d.optionValue === 'none' ? null : (d.optionValue as Role);
                          if (next === p.role) return;
                          if (next === null) setTaking(p.email);
                          else void setRoleOf(p.email, next);
                        }}
                      >
                        <Option value="none">No role</Option>
                        {assignable.map((r) => (
                          <Option key={r} value={r}>
                            {LABEL[r]}
                          </Option>
                        ))}
                      </Dropdown>
                    ) : (
                      <Badge appearance="tint" color={p.role === 'admin' ? 'brand' : 'informative'}>
                        {p.role ? LABEL[p.role] : 'No role'}
                      </Badge>
                    )}
                  </TableCell>
                  <TableCell>
                    {p.joined_at ? (
                      <>
                        Joined {when(p.joined_at)}
                        {!p.confirmed && <span className={s.dim}> · not confirmed</span>}
                      </>
                    ) : (
                      <span className={s.dim}>Hasn&rsquo;t signed up</span>
                    )}
                  </TableCell>
                  <TableCell>
                    <LastUsed p={p} />
                  </TableCell>
                  <TableCell>{p.credit ? `${usd(p.credit.month_usd)} of ${usd(p.limits.month_usd ?? p.credit.limit_usd)}` : '—'}</TableCell>
                  <TableCell>{p.turns_7d || '—'}</TableCell>
                  <TableCell>
                    {p.paused ? (
                      <Badge color="danger" appearance="tint">
                        Paused by an admin
                      </Badge>
                    ) : p.credit?.paused_until && new Date(p.credit.paused_until).getTime() > Date.now() ? (
                      <Badge color="warning" appearance="tint">
                        Limit reached
                      </Badge>
                    ) : p.credit ? (
                      <Badge color="success" appearance="tint">
                        On
                      </Badge>
                    ) : (
                      <span className={s.dim}>{p.role ? 'Not claimed yet' : '—'}</span>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      <TakeRole email={taking} onYes={(e) => void setRoleOf(e, null)} onClose={() => setTaking(null)} />
      <PersonPanel
        email={open}
        me={me}
        myEmail={myEmail}
        onClose={() => setOpen(null)}
        onChanged={(failed) => {
          if (failed) setError(failed);
          load();
        }}
      />
    </>
  );
}

function LastUsed({ p }: { p: Person }) {
  const s = useStyles();
  const at = lastUsed(p);
  if (!at) return <>—</>;
  return (
    <>
      {when(at.at)}
      {at.where && <span className={s.dim}> · {at.where}</span>}
    </>
  );
}

function Meter({ label, used, limit, note }: { label: string; used: number | null; limit: number; note?: string }) {
  const s = useStyles();
  const value = used === null || limit <= 0 ? 0 : Math.min(1, used / limit);
  return (
    <div className={s.meter}>
      <div className={s.meterHead}>
        <Caption1>{label}</Caption1>
        <Caption1 className={s.dim}>
          {usd(used)} of {usd(limit)}
          {note ? ` · ${note}` : ''}
        </Caption1>
      </div>
      <ProgressBar value={value} color={value >= 1 ? 'error' : value > 0.8 ? 'warning' : 'brand'} thickness="large" />
    </div>
  );
}

type PanelProps = { me: Role; myEmail: string | null; onChanged: (failed?: string) => void };

/** What is in it is one person's from the start (`key`). It was one panel for all of them: with Sam's closed and Ana's opened
 *  before the server had answered for Sam, Sam's page stood under Ana's address, and "Give a fresh key" went to Sam. */
function PersonPanel({ email, onClose, ...rest }: PanelProps & { email: string | null; onClose: () => void }) {
  const s = useStyles();
  return (
    <OverlayDrawer open={!!email} position="end" onOpenChange={(_, v) => !v.open && onClose()} className={s.drawer}>
      <DrawerHeader>
        <DrawerHeaderTitle action={<Button appearance="subtle" aria-label="Close" icon={<PnxDismiss />} onClick={onClose} />}>
          <span className={s.words}>{email}</span>
        </DrawerHeaderTitle>
      </DrawerHeader>
      <DrawerBody>{email && <OnePerson key={email} email={email} {...rest} />}</DrawerBody>
    </OverlayDrawer>
  );
}

function OnePerson({ email, me, myEmail, onChanged }: PanelProps & { email: string }) {
  const s = useStyles();
  const [d, setD] = useState<PersonDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [limits, setLimits] = useState({ five_hour_usd: '', week_usd: '', month_usd: '' });
  /** What is being done, in words. */
  const [doing, setDoing] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [taking, setTaking] = useState<string | null>(null);
  const busy = doing !== null;
  const [chats, setChats] = useState<OpenedChat[] | null>(null);
  const [chat, setChat] = useState<OpenedChat | null>(null);
  const admin = me === 'admin';

  const load = useCallback(() => {
    setError(null);
    call<PersonDetail>('GET', who(email)).then(
      (r) => {
        setD(r);
        const v = (n: number | null) => (n === null ? '' : String(n));
        setLimits({ five_hour_usd: v(r.person.limits.five_hour_usd), week_usd: v(r.person.limits.week_usd), month_usd: v(r.person.limits.month_usd) });
      },
      (e: Error) => setError(e.message),
    );
  }, [email]);
  useEffect(load, [load]);
  const here = useRef(true);
  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
    };
  }, []);

  const act = async (now: string, fn: () => Promise<unknown>, done: string | null) => {
    setDoing(now);
    setFailed(null);
    setNotice(null);
    let why: string | undefined;
    try {
      await fn();
      setNotice(done);
      if (here.current) load();
    } catch (e) {
      why = (e as Error).message;
      setFailed(why);
    }
    setDoing(null);
    // Closed before the answer came: a no is said beside the list, or nobody would hear of it.
    onChanged(here.current ? undefined : why && `${email}: ${why}`);
  };

  const p = d?.person;
  const u = d?.usage;
  return (
        <div className={s.panel}>
          <Problem text={error} />
          {!p ? (
            !error && <Caption1 className={s.dim}>Loading…</Caption1>
          ) : (
            <>
              <div className={s.actions}>
                <Badge appearance="tint" color={p.role === 'admin' ? 'brand' : 'informative'}>
                  {p.role ? LABEL[p.role] : 'No role'}
                </Badge>
                <Caption1 className={s.dim}>
                  {p.joined_at ? `Joined ${when(p.joined_at)}` : 'Hasn’t signed up yet'}
                  {p.joined_at && p.web_seen_at === undefined && ` · last signed in ${when(p.last_sign_in_at)}`}
                </Caption1>
              </div>

              {p.joined_at && p.web_seen_at !== undefined && (
                <div className={s.section}>
                  <Subtitle2>Where they use it</Subtitle2>
                  <Caption1>
                    On the web: {p.web_seen_at ? `last used ${when(p.web_seen_at)}` : 'not yet'}
                    {p.places?.includes('web') && ', with AI credits'}
                  </Caption1>
                  {d!.pcs?.length ? (
                    d!.pcs.map((c, i) => (
                      <Caption1 key={`${c.label}-${i}`}>
                        On a PC: {c.label ?? 'version unknown'}, last used {when(c.last_seen_at)}
                        {i === 0 && p.places?.includes('desktop') && ', with AI credits'}
                      </Caption1>
                    ))
                  ) : (
                    <Caption1>On a PC: {p.places?.includes('desktop') ? 'yes, with AI credits, but its check-in is switched off or hasn’t come yet' : 'not seen'}</Caption1>
                  )}
                  {(p.places?.length ?? 0) > 1 && <Caption1 className={s.dim}>AI credits in both places are spent from the same limits.</Caption1>}
                </div>
              )}

              <div className={s.section}>
                <Subtitle2>AI credits</Subtitle2>
                {u ? (
                  <>
                    <Meter label="Last 5 hours" used={u.fiveHour.usedUsd} limit={u.fiveHour.limitUsd} />
                    <Meter label="Last 7 days" used={u.week.usedUsd} limit={u.week.limitUsd} />
                    <Meter
                      label="This month"
                      used={u.month.usedUsd}
                      limit={u.month.limitUsd}
                      note={`resets ${new Date(u.month.resetsAt).toLocaleDateString(undefined, { day: 'numeric', month: 'short', timeZone: 'UTC' })}`}
                    />
                    {u.pausedUntil !== null && (
                      <Caption1>
                        {u.pausedWindow === 'manual'
                          ? 'Paused by an admin until they turn it back on.'
                          : `Paused: the ${u.pausedWindow === 'five_hour' ? '5-hour' : u.pausedWindow === 'week' ? 'weekly' : 'monthly'} limit is reached. It frees up ${when(new Date(u.pausedUntil).toISOString()) === 'just now' ? 'soon' : new Date(u.pausedUntil).toLocaleString(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' })}.`}
                      </Caption1>
                    )}
                  </>
                ) : (
                  <Caption1 className={s.dim}>{p.role ? 'They have no key yet. One is made when they use their AI credits.' : 'No role, so no AI credits.'}</Caption1>
                )}
              </div>

              {admin && p.role && (
                <div className={s.section}>
                  <Subtitle2>Change their AI credits</Subtitle2>
                  <Switch
                    checked={!p.paused}
                    disabled={busy}
                    label={p.paused ? 'AI credits paused by an admin' : 'AI credits on'}
                    onChange={(_, v) =>
                      void act(
                        v.checked ? 'Switching them back on…' : 'Pausing them, on the web and on their PC…',
                        () => call('PUT', `${who(p.email)}/credit`, { paused: !v.checked }),
                        v.checked ? 'Their AI credits are back on.' : 'Their AI credits are paused.',
                      )
                    }
                  />
                  <Caption1 className={s.dim}>Their own limits, in dollars. Leave a box empty for the default.</Caption1>
                  <div className={s.limits}>
                    <Field label="5 hours">
                      <Input className={s.limit} input={{ className: s.limit }} inputMode="decimal" placeholder="0.15" value={limits.five_hour_usd} onChange={(_, v) => setLimits({ ...limits, five_hour_usd: v.value })} />
                    </Field>
                    <Field label="7 days">
                      <Input className={s.limit} input={{ className: s.limit }} inputMode="decimal" placeholder="0.40" value={limits.week_usd} onChange={(_, v) => setLimits({ ...limits, week_usd: v.value })} />
                    </Field>
                    <Field label="Month">
                      <Input className={s.limit} input={{ className: s.limit }} inputMode="decimal" placeholder="1.00" value={limits.month_usd} onChange={(_, v) => setLimits({ ...limits, month_usd: v.value })} />
                    </Field>
                  </div>
                  <div className={s.actions}>
                    <Button
                      disabled={busy}
                      onClick={() =>
                        void act(
                          'Saving their limits…',
                          async () =>
                            call('PUT', `${who(p.email)}/credit`, {
                              limits: { five_hour_usd: amount(limits.five_hour_usd), week_usd: amount(limits.week_usd), month_usd: amount(limits.month_usd) },
                            }),
                          'Their limits are saved.',
                        )
                      }
                    >
                      Save limits
                    </Button>
                    <Button
                      disabled={busy}
                      onClick={() =>
                        void act(
                          'Switching the old key off…',
                          () => call('POST', `${who(p.email)}/fresh-key`, {}),
                          'Their old key is off. A fresh one arrives by itself the next time they use Primnox; their limits carry on.',
                        )
                      }
                    >
                      Give a fresh key
                    </Button>
                    {p.email !== myEmail && (
                      <Button
                        appearance="subtle"
                        icon={<PnxDelete />}
                        disabled={busy}
                        onClick={() => setTaking(p.email)}
                      >
                        Remove role
                      </Button>
                    )}
                  </div>
                </div>
              )}
              {/* Below the buttons that ask for it: at the top of a long panel it was out of sight. */}
              <Doing text={doing} />
              <Problem text={failed} />
              {notice && (
                <MessageBar intent="success" layout="multiline">
                  <MessageBarBody>{notice}</MessageBarBody>
                </MessageBar>
              )}
              <TakeRole
                email={taking}
                onYes={(e) => void act('Removing their role…', () => call('PUT', who(e), { role: null }), `${e} has no role now. Their AI credits are switched off.`)}
                onClose={() => setTaking(null)}
              />

              <div className={s.section}>
                <Subtitle2>Recent replies</Subtitle2>
                {d!.turns.length === 0 ? (
                  <Caption1 className={s.dim}>
                    None on AI credits yet.
                    {(p.pc || p.places?.includes('desktop')) && ' Those in their desktop app show up here once it is up to date and has told them so.'}
                  </Caption1>
                ) : (
                  <div className={s.tableWrap}>
                    <Table size="extra-small" aria-label="Recent replies" className={s.repliesTable}>
                      <TableHeader>
                        <TableRow>
                          <TableHeaderCell>When</TableHeaderCell>
                          <TableHeaderCell className={s.wide}>Model</TableHeaderCell>
                          <TableHeaderCell>Tokens</TableHeaderCell>
                          <TableHeaderCell>First word</TableHeaderCell>
                          <TableHeaderCell>How it ended</TableHeaderCell>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {d!.turns.map((t, i) => (
                          <TableRow key={`${t.at}-${i}`}>
                            <TableCell>{when(t.at)}</TableCell>
                            {/* Who answered. What was asked for, when it says something else, is under the pointer. */}
                            <TableCell className={s.words} title={[t.model, t.reason].filter(Boolean).join(' · ')}>
                              {shortModel(t.served_model ?? t.model)}
                              {t.rerouted ? ' (switched: the first choice couldn’t take it)' : ''}
                            </TableCell>
                            <TableCell>
                              {t.input_tokens ?? '?'} / {t.output_tokens ?? '?'}
                            </TableCell>
                            <TableCell>{secs(t.first_token_ms)}</TableCell>
                            <TableCell className={s.words}>{howItEnded(t)}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                )}
              </div>

              {admin && (
                <div className={s.section}>
                  <Subtitle2>Chats on the web</Subtitle2>
                  {(p.pc || p.places?.includes('desktop')) && (
                    <Caption1 className={s.dim}>What they write in the desktop app stays on their PC, so it isn&rsquo;t here.</Caption1>
                  )}
                  {!d!.can_read_chats ? (
                    <Caption1 className={s.dim}>
                      {p.joined_at
                        ? 'Closed: they haven’t been shown the beta condition yet. It appears the next time they open Primnox on the web.'
                        : 'They haven’t signed up yet.'}
                    </Caption1>
                  ) : chat ? (
                    <>
                      <div className={s.actions}>
                        <Button appearance="subtle" onClick={() => setChat(null)}>
                          All chats
                        </Button>
                        <Subtitle2>{chat.title}</Subtitle2>
                      </div>
                      {chat.turns.map((t) => (
                        <div key={t.id} className={s.turn}>
                          <Caption1 className={s.dim}>
                            {new Date(t.at).toLocaleString()}
                            {t.model ? ` · ${t.model}` : ''}
                            {t.status !== 'completed' ? ` · ${t.status}` : ''}
                          </Caption1>
                          <Body1 className={s.q}>{t.question}</Body1>
                          <Body1 className={s.a}>{t.answer || t.error || '(no reply)'}</Body1>
                        </div>
                      ))}
                    </>
                  ) : chats ? (
                    chats.length === 0 ? (
                      <Caption1 className={s.dim}>No chats.</Caption1>
                    ) : (
                      <div className={s.chatList}>
                        {chats.map((c) => (
                          <button key={c.id} type="button" className={s.chatItem} onClick={() => setChat(c)}>
                            <Body1 block>{c.title}</Body1>
                            <Caption1 className={s.dim}>
                              {c.turns.length} messages · {new Date(c.turns[c.turns.length - 1]?.at ?? c.created_at).toLocaleDateString()}
                            </Caption1>
                          </button>
                        ))}
                      </div>
                    )
                  ) : (
                    <>
                      <Caption1 className={s.dim}>Opening them is recorded in Activity, where other admins and managers can see it.</Caption1>
                      <div className={s.actions}>
                        <Button
                          disabled={busy}
                          onClick={() =>
                            void act(
                              'Opening their chats…',
                              async () => {
                                const r = await call<{ chats?: OpenedChat[]; sealed?: SealedChats }>('GET', `${who(p.email)}/chats`);
                                // Primnox Web's engine opens them; the desktop hands them over sealed, so they are opened here. For
                                // somebody with a passphrase of their own that says no, which nothing on a PC showed.
                                setChats(r.chats ?? (r.sealed ? await openChats(r.sealed) : []));
                              },
                              null,
                            )
                          }
                        >
                          Open their chats
                        </Button>
                      </div>
                    </>
                  )}
                </div>
              )}

              {d!.log.length > 0 && (
                <div className={s.section}>
                  <Subtitle2>History</Subtitle2>
                  {d!.log.map((l) => (
                    <Caption1 key={l.id}>
                      {when(l.at)}: {l.actor} {didWhat(l)}
                    </Caption1>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
  );
}

// ── Activity ────────────────────────────────────────────────────────────────

function ActivityTab() {
  const s = useStyles();
  const [log, setLog] = useState<LogEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [more, setMore] = useState(true);
  const load = useCallback((before?: number) => {
    call<{ log: LogEntry[] }>('GET', `/log${before ? `?before=${before}` : ''}`).then(
      (r) => {
        setError(null);
        setLog((had) => {
          const all = [...(had ?? []), ...r.log.filter((l) => !had?.some((h) => h.id === l.id))];
          return all.sort((a, b) => b.id - a.id);
        });
        // Reading the newest again says nothing about what is older than the oldest here.
        setMore((was) => (before || r.log.length < 100 ? r.log.length >= 100 : was));
      },
      (e: Error) => setError(e.message),
    );
  }, []);
  useFresh(load);
  if (!log) return error ? <Problem text={error} /> : <Caption1 className={s.dim}>Loading…</Caption1>;
  if (!log.length) return <Body1 className={s.dim}>Nothing yet. Role changes, AI credits, invitations and opened chats appear here.</Body1>;
  return (
    <>
      <Problem text={error} />
      <div className={s.tableWrap}>
        <Table size="small" aria-label="Activity">
          <TableHeader>
            <TableRow>
              <TableHeaderCell>When</TableHeaderCell>
              <TableHeaderCell>Who</TableHeaderCell>
              <TableHeaderCell>What</TableHeaderCell>
              <TableHeaderCell>Whom</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {log.map((l) => (
              <TableRow key={l.id}>
                <TableCell>{new Date(l.at).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })}</TableCell>
                <TableCell>{l.actor}</TableCell>
                <TableCell>{didWhat(l)}</TableCell>
                <TableCell>{l.target ?? '—'}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {more && (
        <div>
          <Button onClick={() => load(log[log.length - 1]?.id)}>Older</Button>
        </div>
      )}
    </>
  );
}

// ── the page ────────────────────────────────────────────────────────────────

/** Opens the docs, which only admins and managers may read (web/server/src/docs.ts). In a
 * browser the tab opens on the click itself, before the server answers, or a popup blocker would
 * stop it. The desktop app has no popup blocker: its shell hands the address to the system browser
 * (src-tauri/src/links.rs) and window.open returns null by design. Either way the app's own window
 * is never sent to the docs: it has no back button there (reported 2026-12-20). */
export async function openDocs(desktop: boolean = inTauri()): Promise<string | null> {
  const w = desktop ? null : window.open('', '_blank');
  if (w) w.opener = null;
  try {
    const { url } = await call<{ url: string }>('POST', '/docs');
    if (w) w.location.href = url;
    else if (desktop) window.open(url, '_blank', 'noopener,noreferrer');
    // A browser that blocked the tab still has its own back button.
    else window.location.assign(url);
    return null;
  } catch (e) {
    w?.close();
    return e instanceof Error ? e.message : 'The docs didn’t open. Try again.';
  }
}

export function AdminView() {
  const s = useStyles();
  const [tab, setTab] = useState<'overview' | 'requests' | 'people' | 'server' | 'activity'>('overview');
  const [docsError, setDocsError] = useState<string | null>(null);
  const [me, setMe] = useState<{ role: Role | null; email: string | null } | null>(null);
  /** Why it isn't known who this is. That was said as "Only admins and managers can open this", to admins too. */
  const [unknown, setUnknown] = useState<string | null>(null);
  const askMe = useCallback(() => {
    call<{ role: Role | null; email: string | null }>('GET', '/me').then(
      (r) => {
        setMe(r);
        setUnknown(null);
      },
      (e: Error) => setUnknown(e.message),
    );
  }, []);
  useFresh(askMe);
  const [asked, setAsked] = useState<AdminRequest[] | null>(null);
  const [askedError, setAskedError] = useState<string | null>(null);
  const loadAsked = useCallback(
    () =>
      call<{ requests: AdminRequest[] }>('GET', '/requests').then(
        (r) => {
          setAsked(r.requests);
          setAskedError(null);
        },
        (e: Error) => setAskedError(e.message),
      ),
    [],
  );
  const staff = me?.role === 'admin' || me?.role === 'manager';
  useFresh(useCallback(() => void (staff && loadAsked()), [staff, loadAsked, tab])); // eslint-disable-line react-hooks/exhaustive-deps
  const waiting = asked?.filter((q) => q.state === 'pending').length ?? 0;
  if (!me)
    return unknown ? (
      <div className={s.page}>
        <Title2>Admin</Title2>
        <Problem text={unknown} />
        <div>
          <Button onClick={askMe}>Try again</Button>
        </div>
      </div>
    ) : null;
  if (me.role !== 'admin' && me.role !== 'manager')
    return (
      <div className={s.page}>
        <Title2>Admin</Title2>
        <Body1>Only admins and managers can open this.</Body1>
      </div>
    );
  return (
    <div className={s.page}>
      <div className={s.head}>
        <Title2>Admin</Title2>
        <Badge appearance="tint" color={me.role === 'admin' ? 'brand' : 'informative'}>
          {LABEL[me.role]}
        </Badge>
        <span className={s.grow} />
        <Button appearance="subtle" icon={<PnxBook />} onClick={() => void openDocs().then(setDocsError)}>
          Docs
        </Button>
      </div>
      <Problem text={docsError} />
      <TabList selectedValue={tab} onTabSelect={(_, d) => setTab(d.value as typeof tab)} aria-label="Admin">
        <Tab value="overview">Overview</Tab>
        <Tab value="requests">{waiting ? `Requests (${waiting})` : 'Requests'}</Tab>
        <Tab value="people">People</Tab>
        <Tab value="server">Server</Tab>
        <Tab value="activity">Activity</Tab>
      </TabList>
      {tab === 'overview' && <OverviewTab />}
      {tab === 'requests' && <RequestsTab me={me.role} asked={asked} error={askedError} reload={loadAsked} />}
      {tab === 'people' && <PeopleTab me={me.role} myEmail={me.email} />}
      {tab === 'server' && <ServerTab role={me.role} call={call} />}
      {tab === 'activity' && <ActivityTab />}
    </div>
  );
}
