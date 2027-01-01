/* Admin › Server: how Primnox's server is, and what every copy of Primnox is told (web/server/src/health.ts, controls.ts). */
import { useCallback, useEffect, useState } from 'react';
import {
  Body1, Button, Caption1, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Dropdown, Field, MessageBar, MessageBarBody, Option, Subtitle1, Switch,
  Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, Textarea, makeStyles, tokens,
} from '@fluentui/react-components';
import { PnxSync } from '@primnox/ui';
import { Dialog } from '../app/Dialog';
import { WEB_APP } from '../lib/shareChat';
import type { Controls, FilesToday, NewControls, ReportedShare, Role, ServerHealth } from './admin';

const useStyles = makeStyles({
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM },
  grow: { flex: 1 },
  tiles: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: tokens.spacingHorizontalM },
  tile: { display: 'flex', flexDirection: 'column', gap: '4px', padding: '14px 16px', borderRadius: tokens.borderRadiusXLarge, backgroundColor: tokens.colorNeutralBackground2, border: `1px solid ${tokens.colorNeutralStroke2}` },
  value: { fontSize: '26px', lineHeight: '32px', fontWeight: tokens.fontWeightSemibold },
  dim: { color: tokens.colorNeutralForeground3 },
  bad: { color: tokens.colorPaletteRedForeground1 },
  section: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  wrap: { overflowX: 'auto', borderRadius: tokens.borderRadiusXLarge, border: `1px solid ${tokens.colorNeutralStroke2}` },
  words: { overflowWrap: 'anywhere' },
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, maxWidth: '640px' },
  row: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalM, alignItems: 'end' },
});

export const lasted = (s: number): string => (s < 90 ? `${Math.round(s)} s` : s < 5400 ? `${Math.round(s / 60)} min` : s < 172_800 ? `${Math.round(s / 3600)} h` : `${Math.round(s / 86_400)} days`);
const at = (iso: string) => new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
/** Render's Starter has 512 MB; past this it is close. */
const FULL_MB = 430;
/** What is said before a part is paused, and before it goes on. */
const RESTS: Record<string, [string, string]> = {
  sync: ['Chats stop going between PCs and the web, and catch up later.', 'Chats go between PCs and the web again.'],
  credits: ['Nobody gets replies on AI credits.', 'AI credits work again.'],
  files: ['Files that web chats ask for are made in each person’s browser.', 'Files that web chats ask for are made on Primnox’s computer again.'],
  pages: ['Web chats can’t open web pages.', 'Web chats can open web pages again.'],
};
const HOURS: [number, string][] = [[1, '1 hour'], [6, '6 hours'], [24, '1 day'], [72, '3 days'], [168, '1 week']];

/** How a start ended, and why that is likely. */
export function howItEnded(r: ServerHealth['runs'][number]): string {
  if (r.how === 'running') return 'Running now';
  if (r.how === 'stopped') return 'Stopped for an update, or by hand';
  return r.peak_mb >= FULL_MB ? 'Broke off, most likely out of memory' : 'Broke off without a word: a crash, or Render moved it';
}

export function ServerTab({ role, call }: { role: Role; call: <T>(method: string, path: string, body?: unknown) => Promise<T> }) {
  const s = useStyles();
  const [d, setD] = useState<{ health: ServerHealth | null; controls: Controls; reported?: ReportedShare[]; files?: FilesToday | null } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    call<{ health: ServerHealth | null; controls: Controls; reported?: ReportedShare[]; files?: FilesToday | null }>('GET', '/server').then((r) => (setD(r), setError(null)), (e: Error) => setError(e.message));
  }, [call]);
  useEffect(load, [load]);
  const settle = (id: string, down: boolean) => void call('PUT', `/shares/${id}`, { down }).then(load, (e: Error) => setError(e.message));
  const h = d?.health;
  const broke = h?.runs.filter((r) => r.how === 'broke_off' && Date.now() - Date.parse(r.last_seen_at) < 7 * 86_400_000).length ?? 0;
  return (
    <>
      {error && <MessageBar intent="error" layout="multiline"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
      <div className={s.head}>
        <Subtitle1>The server now</Subtitle1>
        <span className={s.grow} />
        <Button appearance="subtle" icon={<PnxSync />} onClick={load}>Refresh</Button>
      </div>
      {!d && !error && <Caption1 className={s.dim}>Loading…</Caption1>}
      {d && !h && <Body1 className={s.dim}>This server doesn’t say how it is. It is an older version.</Body1>}
      {h && (
        <>
          <div className={s.tiles}>
            <Tile label="Up for" value={lasted(h.up_s)} note={broke ? `broke off ${broke === 1 ? 'once' : `${broke} times`} this week` : 'no break this week'} bad={broke > 0} />
            <Tile label="Memory" value={`${h.memory_mb} MB`} note={`${h.peak_mb} MB at most, of 512`} bad={h.peak_mb >= FULL_MB} />
            <Tile label="Database answers in" value={h.database_ms === null ? 'No answer' : `${h.database_ms} ms`} bad={h.database_ms === null || h.database_ms > 1000} />
            <Tile label="Longest hold-up" value={`${h.waits_ms} ms`} note="since the last look" bad={h.waits_ms > 1000} />
            <Tile label={`Requests, last ${h.last_minutes.minutes} min`} value={String(h.last_minutes.requests)} note={`${h.last_minutes.failed} failed · ${h.last_minutes.slow} over 3 s`} bad={h.last_minutes.failed > 0} />
            {d.files && <Tile label="Files made on Lambda" value={d.files.today.toLocaleString()} note={d.files.on ? `in 24 hours, of ${d.files.most} at most` : 'paused'} />}
          </div>
          {h.runs.length > 0 && (
            <div className={s.section}>
              <Subtitle1>Each time it started</Subtitle1>
              <div className={s.wrap}>
                <Table size="small" aria-label="Each time the server started">
                  <TableHeader><TableRow><TableHeaderCell>Started</TableHeaderCell><TableHeaderCell>Ran for</TableHeaderCell><TableHeaderCell>How it ended</TableHeaderCell><TableHeaderCell>Most memory</TableHeaderCell><TableHeaderCell>Requests</TableHeaderCell><TableHeaderCell>Failed</TableHeaderCell></TableRow></TableHeader>
                  <TableBody>
                    {h.runs.map((r) => (
                      <TableRow key={r.started_at}>
                        <TableCell title={r.version ?? undefined}>{at(r.started_at)}</TableCell>
                        <TableCell>{lasted((Date.parse(r.last_seen_at) - Date.parse(r.started_at)) / 1000)}</TableCell>
                        <TableCell className={r.how === 'broke_off' ? s.bad : undefined}>{howItEnded(r)}</TableCell>
                        <TableCell>{r.peak_mb} MB</TableCell>
                        <TableCell>{r.requests.toLocaleString()}</TableCell>
                        <TableCell>{r.failed.toLocaleString()}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </div>
          )}
          <div className={s.section}>
            <Subtitle1>What went wrong since it started</Subtitle1>
            {h.errors.length === 0 ? <Body1 className={s.dim}>Nothing.</Body1> : (
              <div className={s.wrap}>
                <Table size="small" aria-label="What went wrong">
                  <TableHeader><TableRow><TableHeaderCell>When</TableHeaderCell><TableHeaderCell>Where</TableHeaderCell><TableHeaderCell>What</TableHeaderCell></TableRow></TableHeader>
                  <TableBody>
                    {h.errors.map((e, i) => (
                      <TableRow key={`${e.at}${i}`}><TableCell>{at(e.at)}</TableCell><TableCell className={s.words}>{e.route}</TableCell><TableCell className={s.words}>{e.status} {e.what}</TableCell></TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </div>
        </>
      )}
      {!!d?.reported?.length && (
        <div className={s.section}>
          <Subtitle1>Reported shared chats</Subtitle1>
          <Body1 className={s.dim}>Somebody who has the link asked Primnox to look at it.</Body1>
          {d.reported.map((r) => (
            <div key={r.id} className={s.head}>
              <Body1>{r.reports === 1 ? 'Reported once' : `Reported ${r.reports} times`}{r.reported_at ? `, last ${at(r.reported_at)}` : ''}</Body1>
              <span className={s.grow} />
              {r.key && <Button size="small" as="a" href={`${WEB_APP}?share=${r.id}#${r.key}`} target="_blank" rel="noreferrer">Read it</Button>}
              <Button size="small" onClick={() => settle(r.id, false)}>Leave it</Button>
              <Button size="small" appearance="primary" onClick={() => settle(r.id, true)}>Take it down</Button>
            </div>
          ))}
        </div>
      )}
      {d && <ForEverybody key={d.controls.notice?.id ?? 'none'} now={d.controls} may={role === 'admin'} call={call} onDone={load} />}
    </>
  );
}

function Tile({ label, value, note, bad }: { label: string; value: string; note?: string; bad?: boolean }) {
  const s = useStyles();
  return (
    <div className={s.tile}>
      <Caption1 className={s.dim}>{label}</Caption1>
      {/* The number itself only where nothing under it says what is the matter with it. */}
      <span className={`${s.value} ${bad && !note ? s.bad : ''}`}>{value}</span>
      {note && <Caption1 className={bad ? s.bad : s.dim}>{note}</Caption1>}
    </div>
  );
}

function ForEverybody({ now, may, call, onDone }: { now: Controls; may: boolean; call: <T>(method: string, path: string, body?: unknown) => Promise<T>; onDone: () => void }) {
  const s = useStyles();
  const [text, setText] = useState(now.notice?.text ?? '');
  const [kind, setKind] = useState<'info' | 'warning'>(now.notice?.kind ?? 'info');
  const [hours, setHours] = useState(24);
  const [off, setOff] = useState<string[]>(now.off);
  const [ask, setAsk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const said = text.trim();
  const same = said === (now.notice?.text ?? '') && kind === (now.notice?.kind ?? kind) && [...off].sort().join() === [...now.off].sort().join();
  const rest = (part: string, on: boolean) => setOff((o) => (on ? [...o.filter((x) => x !== part), part] : o.filter((x) => x !== part)));
  const go = async () => {
    setBusy(true);
    setError(null);
    const next: NewControls = { notice: said ? { text: said, kind, hours } : null, off };
    try {
      await call('PUT', '/controls', next);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
    setBusy(false);
    setAsk(false);
  };
  const doing = [said ? `Everybody sees: “${said}”` : now.notice ? 'The message is taken away.' : '', ...off.map((p) => RESTS[p]?.[0] ?? p), ...now.off.filter((p) => !off.includes(p)).map((p) => RESTS[p]?.[1] ?? p)].filter(Boolean);
  return (
    <div className={s.section}>
      <Subtitle1>For everybody</Subtitle1>
      <Body1 className={s.dim}>In the app and on the web, within five minutes, on the sign-in screen too. It can’t open a chat or change anybody’s settings.</Body1>
      {error && <MessageBar intent="error" layout="multiline"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
      <div className={s.form}>
        <Field label="Message" hint={`${said.length} of 300 characters. No web addresses.`}>
          <Textarea value={text} disabled={!may} maxLength={300} resize="vertical" placeholder="We’re fixing a problem with Primnox Web. Your chats are safe." onChange={(_, v) => setText(v.value)} />
        </Field>
        <div className={s.row}>
          <Field label="Looks like">
            <Dropdown disabled={!may} value={kind === 'warning' ? 'A warning' : 'News'} selectedOptions={[kind]} onOptionSelect={(_, v) => setKind(v.optionValue === 'warning' ? 'warning' : 'info')}>
              <Option value="info">News</Option>
              <Option value="warning">A warning</Option>
            </Dropdown>
          </Field>
          <Field label="Goes away after">
            <Dropdown disabled={!may} value={HOURS.find(([h]) => h === hours)![1]} selectedOptions={[String(hours)]} onOptionSelect={(_, v) => setHours(Number(v.optionValue))}>
              {HOURS.map(([h, name]) => <Option key={h} value={String(h)}>{name}</Option>)}
            </Dropdown>
          </Field>
        </div>
        <Switch disabled={!may} checked={off.includes('sync')} onChange={(_, v) => rest('sync', v.checked)} label="Pause chats going between PCs and the web" />
        <Switch disabled={!may} checked={off.includes('credits')} onChange={(_, v) => rest('credits', v.checked)} label="Pause AI credits" />
        <Switch disabled={!may} checked={off.includes('files')} onChange={(_, v) => rest('files', v.checked)} label="Pause making files on Primnox’s computer" />
        <Switch disabled={!may} checked={off.includes('pages')} onChange={(_, v) => rest('pages', v.checked)} label="Pause looking at web pages in web chats" />
        <div><Button appearance="primary" disabled={!may || busy || same} onClick={() => setAsk(true)}>Change it for everybody</Button></div>
        {!may && <Caption1 className={s.dim}>Only admins can change this.</Caption1>}
      </div>
      <Dialog open={ask} onOpenChange={(_, v) => setAsk(v.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Change this for everybody?</DialogTitle>
            <DialogContent>{doing.map((line) => <p key={line}>{line}</p>)}</DialogContent>
            <DialogActions>
              <Button onClick={() => setAsk(false)}>Cancel</Button>
              <Button appearance="primary" disabled={busy} onClick={() => void go()}>Yes, for everybody</Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </div>
  );
}
