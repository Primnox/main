/* Settings › Account on the web, for admins and managers: who uses Primnox Web,
 * their roles, and their beta credit. Answered by WebBackend's /web/admin/*
 * (admin.ts), which calls Primnox's server (web/server/src/admin.ts).
 *
 *   admin        sees everyone; gives or removes any role
 *   manager      sees everyone; gives or removes beta tester only
 *   beta tester  gets beta credit
 *
 * A role can be given before someone signs up; it waits for them.
 *
 * Not in settingsIndex: only admins and managers ever see it, so for everyone
 * else (and on desktop) a search result would land on nothing. */
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import {
  Badge,
  Button,
  Caption1,
  Dropdown,
  Input,
  MessageBar,
  MessageBarBody,
  Option,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { PnxAdd, PnxDelete } from '@primnox/ui';
import { API, friendlyError } from '../lib/crs';
import { Section } from '../app/settings/shared';
import type { Person, Role } from './admin';

const LABEL: Record<Role, string> = { admin: 'Admin', manager: 'Manager', beta_tester: 'Beta tester' };

const useStyles = makeStyles({
  add: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap', alignItems: 'center', maxWidth: '640px' },
  email: { flex: '1 1 240px', minWidth: '200px' },
  role: { minWidth: '150px' },
  tableWrap: { overflowX: 'auto', borderRadius: tokens.borderRadiusLarge, border: `1px solid ${tokens.colorNeutralStroke2}` },
  sub: { color: tokens.colorNeutralForeground3 },
  rowRole: { minWidth: '140px' },
  stats: { display: 'flex', gap: tokens.spacingHorizontalL, flexWrap: 'wrap', color: tokens.colorNeutralForeground3 },
});

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await fetch(`${API}/web/admin${path}`, {
    method,
    ...(body !== undefined ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}),
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j?.detail === 'string' ? j.detail : (j?.detail?.message ?? 'That didn’t work. Try again.'));
  return j as T;
}

const day = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
const time = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });

function creditText(p: Person): string {
  const c = p.credit;
  if (!c) return p.role ? 'Not claimed yet' : '—';
  const used = c.month_usd === null ? '?' : `$${c.month_usd.toFixed(2)}`;
  const paused = c.paused_until ? ` · paused until ${time.format(new Date(c.paused_until))}` : '';
  return `${used} of $${c.limit_usd} this month${paused}`;
}

/** Shown only to admins and managers (the server checks too). */
export function AdminSection() {
  const styles = useStyles();
  const [me, setMe] = useState<Role | null | undefined>(undefined);
  const [myEmail, setMyEmail] = useState<string | null>(null);
  const [people, setPeople] = useState<Person[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<Role>('beta_tester');
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setPeople((await call<{ people: Person[] }>('GET', '/people')).people);
    } catch (e) {
      setError(friendlyError(e));
    }
  }, []);

  useEffect(() => {
    call<{ role: Role | null; email: string | null }>('GET', '/me')
      .then((r) => {
        setMe(r.role);
        setMyEmail(r.email);
        if (r.role === 'admin' || r.role === 'manager') void load();
      })
      .catch(() => setMe(null));
  }, [load]);

  // Managers give and take only the beta tester role.
  const assignable: Role[] = me === 'admin' ? ['beta_tester', 'manager', 'admin'] : ['beta_tester'];
  // Not your own row: the server refuses that change, so don't offer it.
  const canEdit = (p: Person) => p.email !== myEmail && (me === 'admin' || p.role === null || p.role === 'beta_tester');

  const change = async (target: string, next: Role | null, done?: string) => {
    setBusy(target);
    setError(null);
    setNotice(null);
    try {
      await call('PUT', `/people/${encodeURIComponent(target)}`, { role: next });
      setNotice(done ?? null);
      await load();
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setBusy(null);
    }
  };

  const add = async (e: FormEvent) => {
    e.preventDefault();
    const target = email.trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(target)) return setError('That doesn’t look like an email address.');
    const joined = people?.some((p) => p.email === target && p.joined_at);
    await change(
      target,
      role,
      joined
        ? `${target} is now ${LABEL[role].toLowerCase()}.`
        : `${target} will be ${LABEL[role].toLowerCase()} when they sign up at tester.primnox.tech.`,
    );
    setEmail('');
  };

  const counts = useMemo(() => {
    const list = people ?? [];
    return {
      accounts: list.filter((p) => p.joined_at).length,
      testers: list.filter((p) => p.role).length,
      waiting: list.filter((p) => p.role && !p.joined_at).length,
    };
  }, [people]);

  if (me !== 'admin' && me !== 'manager') return null;
  return (
    <Section
      title="People"
      lead={
        me === 'admin'
          ? 'Everyone with a Primnox Web account, and their roles. Every role gets beta credit. Managers can add and remove beta testers; admins can change any role. A role given before someone signs up waits for them.'
          : 'Everyone with a Primnox Web account. As a manager you can add and remove beta testers; ask an admin to change admins and managers.'
      }
    >
      {people && (
        <div className={styles.stats}>
          <Caption1>{counts.accounts} accounts</Caption1>
          <Caption1>{counts.testers} with a role</Caption1>
          {counts.waiting > 0 && <Caption1>{counts.waiting} waiting to sign up</Caption1>}
        </div>
      )}

      <form className={styles.add} onSubmit={add}>
        <Input
          className={styles.email}
          type="email"
          placeholder="someone@example.com"
          aria-label="Email to give a role"
          value={email}
          onChange={(_, d) => setEmail(d.value)}
        />
        <Dropdown
          className={styles.role}
          aria-label="Role to give"
          value={LABEL[role]}
          selectedOptions={[role]}
          onOptionSelect={(_, d) => d.optionValue && setRole(d.optionValue as Role)}
        >
          {assignable.map((r) => (
            <Option key={r} value={r}>
              {LABEL[r]}
            </Option>
          ))}
        </Dropdown>
        <Button type="submit" appearance="primary" icon={<PnxAdd />} disabled={!email.trim() || busy !== null}>
          Add
        </Button>
      </form>

      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      {notice && (
        <MessageBar intent="success" layout="multiline">
          <MessageBarBody>{notice}</MessageBarBody>
        </MessageBar>
      )}

      {people && (
        <div className={styles.tableWrap}>
          <Table size="small" aria-label="People and roles">
            <TableHeader>
              <TableRow>
                <TableHeaderCell>Email</TableHeaderCell>
                <TableHeaderCell>Role</TableHeaderCell>
                <TableHeaderCell>Account</TableHeaderCell>
                <TableHeaderCell>Beta credit</TableHeaderCell>
                <TableHeaderCell aria-label="Remove" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {people.map((p) => (
                <TableRow key={p.email}>
                  <TableCell>{p.email}</TableCell>
                  <TableCell>
                    {canEdit(p) ? (
                      <Dropdown
                        className={styles.rowRole}
                        size="small"
                        aria-label={`Role for ${p.email}`}
                        disabled={busy !== null}
                        value={p.role ? LABEL[p.role] : 'No role'}
                        selectedOptions={[p.role ?? 'none']}
                        onOptionSelect={(_, d) => {
                          const next = d.optionValue === 'none' ? null : (d.optionValue as Role);
                          if (next !== p.role) void change(p.email, next);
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
                      <span>
                        Joined {day.format(new Date(p.joined_at))}
                        {!p.confirmed && <span className={styles.sub}> · email not confirmed</span>}
                      </span>
                    ) : (
                      <span className={styles.sub}>Hasn&rsquo;t signed up</span>
                    )}
                  </TableCell>
                  <TableCell>{creditText(p)}</TableCell>
                  <TableCell>
                    {p.role && canEdit(p) && (
                      <Button
                        appearance="subtle"
                        size="small"
                        icon={<PnxDelete />}
                        aria-label={`Remove ${p.email}'s role`}
                        disabled={busy !== null}
                        onClick={() => void change(p.email, null, `${p.email} has no role now. Their beta credit is switched off.`)}
                      />
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </Section>
  );
}
