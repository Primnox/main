/* Admin › Overview: what needs somebody, how it goes against the days before, and what stands behind it. Only numbers, and never what anybody wrote. */
import { useCallback, useEffect, useState } from 'react';
import {
  Body1, Button, Caption1, MessageBar, MessageBarBody, Subtitle1, Switch, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, ToggleButton, makeStyles, mergeClasses, tokens,
} from '@fluentui/react-components';
import { PnxCheckCircle20, PnxChevronRight, PnxSync, PnxWarning20 } from '@primnox/ui';
import { DayChart, Figure, useChartColours } from './AdminCharts';
import type { AdminRequest, Controls, Overview, ReportedShare, ServerHealth } from './admin';
import { everyDay, shortModel, usd } from './adminWords';
import { RANGES, change, needs, type Need, type Range, type Trends } from './adminTrends';

const useStyles = makeStyles({
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, flexWrap: 'wrap' },
  grow: { flex: 1 },
  dim: { color: tokens.colorNeutralForeground3 },
  section: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  // ── what needs somebody ──
  needs: { display: 'flex', flexDirection: 'column', borderRadius: tokens.borderRadiusXLarge, backgroundColor: tokens.colorNeutralBackground2, border: `1px solid ${tokens.colorNeutralStroke2}`, overflow: 'hidden' },
  need: {
    display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, width: '100%', minHeight: '48px', padding: '8px 16px', boxSizing: 'border-box', textAlign: 'left', cursor: 'pointer',
    color: tokens.colorNeutralForeground1, fontSize: tokens.fontSizeBase300, ':hover': { backgroundColor: tokens.colorNeutralBackground2Hover },
    ':not(:first-child)': { borderTop: `1px solid ${tokens.colorNeutralStroke2}` }, ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px' },
  },
  needWords: { flex: 1, minWidth: 0 },
  needGo: { display: 'inline-flex', alignItems: 'center', gap: '4px', color: tokens.colorNeutralForeground2, whiteSpace: 'nowrap' },
  urgent: { color: tokens.colorPaletteRedForeground1 },
  mild: { color: tokens.colorPaletteYellowForeground2 },
  fine: { color: tokens.colorPaletteGreenForeground1 },
  quiet: { cursor: 'default', ':hover': { backgroundColor: 'transparent' } },
  // ── numbers and charts ──
  figures: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: tokens.spacingHorizontalM },
  charts: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 400px), 1fr))', gap: tokens.spacingHorizontalM },
  faded: { opacity: 0.5, transitionProperty: 'opacity', transitionDuration: '160ms' },
  ranges: { display: 'flex', gap: '4px' },
  facts: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: tokens.spacingHorizontalM },
  fact: { display: 'flex', flexDirection: 'column', gap: '2px' },
  factValue: { fontSize: tokens.fontSizeBase500, lineHeight: tokens.lineHeightBase500, fontWeight: tokens.fontWeightSemibold },
  factsCard: { padding: '16px 18px', borderRadius: tokens.borderRadiusXLarge, backgroundColor: tokens.colorNeutralBackground2, border: `1px solid ${tokens.colorNeutralStroke2}` },
  tableWrap: { overflowX: 'auto', borderRadius: tokens.borderRadiusXLarge, border: `1px solid ${tokens.colorNeutralStroke2}` },
  table: { minWidth: '640px' },
  words: { overflowWrap: 'anywhere' },
  name: { width: '30%' },
  share: { width: '26%' },
  number: { fontVariantNumeric: 'tabular-nums' },
  bar: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  track: { flex: 1, height: '8px' },
  fill: { height: '100%', borderRadius: '0 4px 4px 0', minWidth: '2px' },
  barNumber: { minWidth: '44px', textAlign: 'right' },
});

type Call = <T>(method: string, path: string, body?: unknown) => Promise<T>;
type Server = { health: ServerHealth | null; controls: Controls; reported?: ReportedShare[] };

const secs = (ms: number | null | undefined) => (ms === null || ms === undefined ? '—' : `${(ms / 1000).toFixed(1)} s`);
const short = (n: number) => n.toFixed(n < 100 ? 1 : 0).replace(/\.0$/, '');
const big = (n: number) => (n >= 1_000_000 ? `${short(n / 1_000_000)}M` : n >= 10_000 ? `${short(n / 1000)}k` : n.toLocaleString());
const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`;
const money = (n: number) => (n === 0 ? '$0' : usd(n));
/** Too few to say anything about: one failed reply of two is not "50% failed". */
const ENOUGH = 20;
/** For a share, where "119% more" says nothing anybody can picture. */
const from = (now: number, before: number) => ({ by: now - before, words: now === before ? 'the same as before' : `${now > before ? 'up' : 'down'} from ${before}%` });
const share = (part: number, all: number) => (all ? Math.round((1000 * part) / all) / 10 : 0);

export function OverviewTab({ call, asked, go }: { call: Call; asked: AdminRequest[] | null; go: (n: Pick<Need, 'to' | 'filter'>) => void }) {
  const s = useStyles();
  const c = useChartColours();
  const [o, setO] = useState<Overview | null>(null);
  const [server, setServer] = useState<Server | null>(null);
  const [range, setRange] = useState<Range>(30);
  const [t, setT] = useState<Trends | null>(null);
  /** An older server has no trends: then the fourteen days it does give are shown. */
  const [old, setOld] = useState(false);
  const [asTable, setAsTable] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    call<Overview>('GET', '/overview').then((r) => (setO(r), setError(null)), (e: Error) => setError(e.message));
    call<Server>('GET', '/server').then(setServer, () => undefined);
  }, [call]);
  const loadTrends = useCallback(() => {
    let live = true;
    call<Trends>('GET', `/trends?days=${range}`).then(
      (r) => live && (Array.isArray(r.daily) ? (setT(r), setOld(false)) : setOld(true)),
      () => live && setOld(true),
    );
    return () => void (live = false);
  }, [call, range]);
  useEffect(() => {
    load();
    const again = () => document.visibilityState === 'visible' && load();
    const timer = setInterval(again, 60_000);
    window.addEventListener('focus', again);
    return () => (clearInterval(timer), window.removeEventListener('focus', again));
  }, [load]);
  useEffect(loadTrends, [loadTrends]);

  const problem = error && <MessageBar intent="error" layout="multiline"><MessageBarBody>{error}</MessageBarBody></MessageBar>;
  if (!o) return error ? <>{problem}</> : <Caption1 className={s.dim}>Loading…</Caption1>;
  const todo = needs({ asked, overview: o, server });
  const failedNow = t ? share(t.now.failed, t.now.replies) : 0;
  const modelMost = Math.max(1, ...o.models.map((m) => m.turns));
  return (
    <>
      {problem}
      <section className={s.section} aria-label="What needs you">
        <div className={s.head}>
          <Subtitle1>{todo.length ? 'Needs you' : 'Nothing needs you'}</Subtitle1>
          <span className={s.grow} />
          <Button appearance="subtle" icon={<PnxSync />} onClick={() => (load(), loadTrends())}>Refresh</Button>
        </div>
        <div className={s.needs}>
          {todo.length === 0 && (
            <div className={mergeClasses(s.need, s.quiet)}>
              <PnxCheckCircle20 className={s.fine} />
              <span className={s.needWords}>No requests, no reports, and the server is well.</span>
            </div>
          )}
          {todo.map((n) => (
            <button key={n.id} type="button" className={s.need} onClick={() => go(n)}>
              <PnxWarning20 className={n.urgent ? s.urgent : s.mild} />
              <span className={s.needWords}>{n.words}</span>
              <span className={s.needGo}>{n.go} <PnxChevronRight /></span>
            </button>
          ))}
        </div>
      </section>

      <section className={s.section} aria-label="How it goes">
        <div className={s.head}>
          <Subtitle1>How it goes</Subtitle1>
          {!old && <Caption1 className={s.dim}>against the {range} days before</Caption1>}
          {!old && (
            <div className={s.ranges} role="group" aria-label="Days shown">
              {RANGES.map((d) => (
                <ToggleButton key={d} size="small" appearance="subtle" checked={range === d} onClick={() => setRange(d)}>{d} days</ToggleButton>
              ))}
            </div>
          )}
          <span className={s.grow} />
          <Switch label="As tables" checked={asTable} onChange={(_, v) => setAsTable(v.checked)} />
        </div>
        {old && (
          <DayChart title="Replies a day" note="On AI credits" form="bars" one="replies" say={big} asTable={asTable} points={everyDay(o.daily).map((d) => ({ day: d.day, value: d.turns, failed: d.failed }))} />
        )}
        {!old && !t && <Caption1 className={s.dim}>Loading…</Caption1>}
        {!old && t && (
          <div className={mergeClasses(s.section, t.days !== range && s.faded)}>
            <div className={s.figures}>
              <Figure label="People who chatted" value={big(t.now.people)} change={change(t.now.people, t.before.people)} better="more" values={t.daily.map((d) => d.people)} />
              <Figure label="Replies" value={big(t.now.replies)} change={change(t.now.replies, t.before.replies)} better="more" values={t.daily.map((d) => d.replies)} />
              <Figure
                label="Replies that failed"
                value={t.now.replies ? `${failedNow}%` : '—'}
                change={t.now.replies >= ENOUGH && t.before.replies >= ENOUGH ? from(failedNow, share(t.before.failed, t.before.replies)) : null}
               
                better="less"
                values={t.daily.map((d) => d.failed)}
              />
              <Figure label="Spent on AI credits" value={money(t.now.spend_usd ?? 0)} change={change(t.now.spend_usd ?? 0, t.before.spend_usd)} values={t.daily.map((d) => d.spend_usd)} />
            </div>
            <div className={s.charts}>
              <DayChart title="Replies a day" note="On AI credits" form="bars" one="replies" say={big} asTable={asTable} points={t.daily.map((d) => ({ day: d.day, value: d.replies, failed: d.failed }))} />
              <DayChart title="People a day" note="Who got a reply on AI credits" form="line" one="people" say={big} asTable={asTable} points={t.daily.map((d) => ({ day: d.day, value: d.people }))} />
              <DayChart title="Spent a day" note={t.daily.some((d) => d.spend_usd === null) ? 'Known for the last 31 days' : 'What OpenRouter counted'} form="bars" one="spent" say={money} whole={false} asTable={asTable} points={t.daily.map((d) => ({ day: d.day, value: d.spend_usd }))} />
              <DayChart title="New accounts a day" form="bars" one="new accounts" say={big} asTable={asTable} points={t.daily.map((d) => ({ day: d.day, value: d.joined }))} />
            </div>
          </div>
        )}
      </section>

      <section className={s.section} aria-label="Everybody now">
        <Subtitle1>Everybody now</Subtitle1>
        <div className={mergeClasses(s.factsCard, s.facts)}>
          <Fact label="Accounts" value={big(o.people.accounts)} note={`${o.people.confirmed} confirmed`} />
          {o.people.used_7d === undefined ? (
            <Fact label="Signed in this week" value={big(o.people.signed_in_7d)} />
          ) : (
            <Fact label="Used it this week" value={big(o.people.used_7d)} note={`${o.people.web_7d ?? 0} on the web · ${o.people.pc_7d ?? 0} on a PC`} />
          )}
          <Fact label="With a role" value={String(o.people.testers + o.people.managers + o.people.admins)} note={[many(o.people.testers, 'tester'), many(o.people.managers, 'manager'), many(o.people.admins, 'admin')].join(' · ')} />
          <Fact label="Invited, not signed up" value={String(o.people.waiting)} />
          <Fact label="Spent today" value={money(o.spend.today_usd)} note="since midnight UTC" />
          <Fact label="Spent this month" value={money(o.spend.month_usd)} />
        </div>
      </section>

      <section className={s.section} aria-label="Models, last 7 days">
        <div className={s.head}>
          <Subtitle1>Models, last 7 days</Subtitle1>
          {o.replies_7d.turns > 0 && <Caption1 className={s.dim}>First word after {secs(o.replies_7d.first_token_ms)}, whole reply {secs(o.replies_7d.total_ms)} on average · {big(o.replies_7d.input_tokens)} tokens in, {big(o.replies_7d.output_tokens)} out</Caption1>}
        </div>
        {o.models.length === 0 ? (
          <Body1 className={s.dim}>No replies on AI credits this week yet.</Body1>
        ) : (
          <div className={s.tableWrap}>
            <Table size="small" aria-label="Models used" className={s.table}>
              <TableHeader>
                <TableRow>
                  <TableHeaderCell className={s.name}>Model</TableHeaderCell><TableHeaderCell className={s.share}>Replies</TableHeaderCell><TableHeaderCell>Failed</TableHeaderCell><TableHeaderCell>First word after</TableHeaderCell><TableHeaderCell>Tokens out</TableHeaderCell>
                </TableRow>
              </TableHeader>
              <TableBody>
                {o.models.map((m) => (
                  <TableRow key={m.model}>
                    <TableCell className={s.words} title={m.model}>{shortModel(m.model)}</TableCell>
                    <TableCell>
                      <span className={s.bar}>
                        <span className={mergeClasses(s.number, s.barNumber)}>{big(m.turns)}</span>
                        <span className={s.track} aria-hidden="true"><i className={s.fill} style={{ display: 'block', width: `${(100 * m.turns) / modelMost}%`, backgroundColor: c.main }} /></span>
                      </span>
                    </TableCell>
                    <TableCell className={s.number}>{m.failed ? `${m.failed} (${share(m.failed, m.turns)}%)` : '0'}</TableCell>
                    <TableCell className={s.number}>{secs(m.first_token_ms)}</TableCell>
                    <TableCell className={s.number}>{big(m.output_tokens)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </section>

      {!!o.incognito_7d?.length && (
        <section className={s.section} aria-label="Incognito, last 7 days">
          <Subtitle1>Incognito, last 7 days</Subtitle1>
          <Caption1 className={s.dim}>Added up over everybody. No account, chat or word is kept with it.</Caption1>
          <div className={s.tableWrap}>
            <Table size="small" aria-label="Incognito replies by model" className={s.table}>
              <TableHeader>
                <TableRow>
                  <TableHeaderCell className={s.name}>Model</TableHeaderCell><TableHeaderCell>Chats</TableHeaderCell><TableHeaderCell>Replies</TableHeaderCell><TableHeaderCell>Failed</TableHeaderCell><TableHeaderCell>First word after</TableHeaderCell><TableHeaderCell>Whole reply</TableHeaderCell>
                </TableRow>
              </TableHeader>
              <TableBody>
                {o.incognito_7d.map((m) => (
                  <TableRow key={m.model}>
                    <TableCell className={s.words} title={m.model}>{m.model === 'local' ? 'On their own PC' : m.model === 'other' ? 'Somewhere of their own' : shortModel(m.model)}</TableCell>
                    <TableCell className={s.number}>{m.chats}</TableCell><TableCell className={s.number}>{m.replies}</TableCell><TableCell className={s.number}>{m.failed}</TableCell><TableCell className={s.number}>{secs(m.first_token_ms)}</TableCell><TableCell className={s.number}>{secs(m.total_ms)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </section>
      )}

      {!!o.builds?.length && (
        <section className={s.section} aria-label="On people’s PCs, last 30 days">
          <Subtitle1>On people&rsquo;s PCs, last 30 days</Subtitle1>
          <div className={s.tableWrap}>
            <Table size="small" aria-label="Versions on people’s PCs">
              <TableHeader><TableRow><TableHeaderCell>Version</TableHeaderCell><TableHeaderCell className={s.share}>PCs</TableHeaderCell></TableRow></TableHeader>
              <TableBody>
                {o.builds.map((b) => (
                  <TableRow key={b.label}>
                    <TableCell>{b.label}</TableCell>
                    <TableCell>
                      <span className={s.bar}>
                        <span className={mergeClasses(s.number, s.barNumber)}>{b.pcs}</span>
                        <span className={s.track} aria-hidden="true"><i className={s.fill} style={{ display: 'block', width: `${(100 * b.pcs) / Math.max(1, ...o.builds!.map((x) => x.pcs))}%`, backgroundColor: c.main }} /></span>
                      </span>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </section>
      )}
    </>
  );
}

function Fact({ label, value, note }: { label: string; value: string; note?: string }) {
  const s = useStyles();
  return (
    <div className={s.fact}>
      <Caption1 className={s.dim}>{label}</Caption1>
      <span className={s.factValue}>{value}</span>
      {note && <Caption1 className={s.dim}>{note}</Caption1>}
    </div>
  );
}
