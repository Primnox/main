import { Fragment, useEffect, useState } from 'react';
import {
  Button,
  Caption1,
  Caption1Strong,
  ProgressBar,
  Dropdown,
  Option,
  Popover,
  PopoverSurface,
  PopoverTrigger,
  Text,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner, PnxThumbDown16, PnxThumbUp16, PnxUsage16 } from '@primnox/ui';
import { api, friendlyError, type Limits, type UsageCounts, type UsageLimit, type UsageModel, type UsageSummary } from '../lib/crs';

/* How much the models have been used: replies, tokens and what is known of
 * cost, by model and by chat. Read from what each finished reply stored
 * (backend chat/usage.py) — nothing here is an estimate. */

export const PERIODS = [
  { key: 'session', label: 'Since Primnox started' },
  { key: 'today', label: 'Today' },
  { key: 'week', label: 'Last 7 days' },
  { key: 'month', label: 'Last 30 days' },
  { key: 'all', label: 'All time' },
] as const;
export type Period = (typeof PERIODS)[number]['key'];

const DAY_MS = 24 * 60 * 60 * 1000;

export function sinceFor(period: Period, now = new Date()): { session?: boolean; since?: number } {
  switch (period) {
    case 'session':
      return { session: true };
    case 'today':
      return { since: new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() };
    case 'week':
      return { since: now.getTime() - 7 * DAY_MS };
    case 'month':
      return { since: now.getTime() - 30 * DAY_MS };
    case 'all':
      return {};
  }
}

/* 3.5k, 944.4k, 1.6M, 1.1B — the width of a column, not the precision of a ledger. */
export function compact(n: number): string {
  const units: [number, string][] = [
    [1e9, 'B'],
    [1e6, 'M'],
    [1e3, 'k'],
  ];
  for (const [size, suffix] of units) {
    if (Math.abs(n) >= size) return `${(n / size).toFixed(1).replace(/\.0$/, '')}${suffix}`;
  }
  return String(n);
}

export function money(counts: Pick<UsageCounts, 'cost_usd' | 'cost_known'>, local?: boolean | null): string {
  if (counts.cost_usd === null || (counts.cost_usd === 0 && !counts.cost_known)) return 'Unknown';
  if (local && counts.cost_usd === 0) return 'Free';
  const amount = counts.cost_usd > 0 && counts.cost_usd < 0.01 ? '<$0.01' : `$${counts.cost_usd.toFixed(2)}`;
  return counts.cost_known ? amount : `${amount}+`;
}

/** The price under one reply. Tenths of a cent are kept: many small replies are the whole bill. */
export function replyPrice(usd: number): string {
  if (usd <= 0) return 'Free';
  if (usd < 0.001) return '<$0.001';
  return `$${usd.toFixed(usd < 0.1 ? 3 : 2)}`;
}

/* "huihui_ai/qwen3.5-abliterated:9b" → "qwen3.5-abliterated:9b",
   "gemma4:26b-a4b-it-q4_K_M" → "gemma4:26b": the publisher and the build
   variant don't tell two models apart in a 96px column. The full name is the
   tooltip. */
export function shortModel(name: string): string {
  const bare = name.slice(name.lastIndexOf('/') + 1);
  const [base, tag] = bare.split(':', 2);
  return tag ? `${base}:${tag.split('-')[0]}` : bare;
}

const percent = (x: number) => `${Math.round(x * 100)}%`;
const tokensOf = (c: UsageCounts) => c.input + c.output + c.cache_read + c.cache_write;

/** "in 3 h 58 min", "in 6 days", or the date when it is further off. */
export function refillsIn(at: string, now = Date.now()): string {
  const ms = new Date(at).getTime() - now;
  if (!Number.isFinite(ms)) return '';
  if (ms <= 60_000) return 'any moment now';
  const mins = Math.round(ms / 60_000);
  if (mins < 60) return `in ${mins} min`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `in ${hours} h${mins % 60 ? ` ${mins % 60} min` : ''}`;
  const days = Math.round(hours / 24);
  if (days <= 7) return `in ${days} day${days === 1 ? '' : 's'}`;
  return `on ${new Date(at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}`;
}

const barColour = (left: number) => (left < 0.1 ? 'error' : left < 0.25 ? 'warning' : 'brand');
const dollars = (n: number) => '$' + n.toFixed(2);

/* The limits on what can be sent. A subscription's weekly and five-hour limits
   (Antigravity says what is left) and today's limit for paid models were shown
   nowhere in the usage panel: hitting one was the first anyone heard of it. */
export function LimitsView({ limits }: { limits: Limits }) {
  const styles = useStyles();
  const rows: { key: string; title: string; left: number; line: string }[] = [];
  for (const q of limits.quotas)
    for (const l of q.limits as UsageLimit[])
      rows.push({
        key: `${q.profile}:${l.group}:${l.window}`,
        title: `${q.profile} · ${l.name}`,
        left: l.remaining,
        line: `${Math.round(l.remaining * 100)}% left${l.resets_at ? ` · refills ${refillsIn(l.resets_at)}` : ''}`,
      });
  const s = limits.spend;
  if (s && s.limit > 0) {
    const left = s.allowed > 0 ? Math.max(0, 1 - s.spent / s.allowed) : 0;
    rows.push({
      key: 'spend',
      title: 'Paid models today',
      left,
      line: `${dollars(s.spent)} of ${dollars(s.allowed)}${s.reached ? ' · used up until tomorrow' : ''}`,
    });
  }
  if (!rows.length) return null;
  return (
    <div className={styles.limits} role="group" aria-label="Limits">
      {rows.map((r) => (
        <div key={r.key} className={styles.limit}>
          <div className={styles.limitHead}>
            <Caption1Strong>{r.title}</Caption1Strong>
            <Caption1 className={styles.label}>{r.line}</Caption1>
          </div>
          <ProgressBar value={1 - r.left} max={1} thickness="medium" color={barColour(r.left)} aria-label={`${r.title}: ${r.line}`} />
        </div>
      ))}
    </div>
  );
}

const useStyles = makeStyles({
  surface: { width: 'min(380px, calc(100vw - 32px))', padding: tokens.spacingHorizontalL },
  limits: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, marginTop: tokens.spacingVerticalM },
  limit: { display: 'flex', flexDirection: 'column', gap: '4px' },
  limitHead: { display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  head: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: tokens.spacingHorizontalS },
  period: { minWidth: '168px' },
  heading: { display: 'block', marginTop: tokens.spacingVerticalL, marginBottom: tokens.spacingVerticalXS },
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
    columnGap: tokens.spacingHorizontalM,
  },
  shares: {
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1fr) auto',
    columnGap: tokens.spacingHorizontalM,
  },
  cell: {
    display: 'flex',
    gap: tokens.spacingHorizontalXS,
    alignItems: 'baseline',
    minWidth: 0,
    paddingBlock: tokens.spacingVerticalXXS,
    borderBottom: `1px solid ${tokens.colorNeutralStroke2}`,
    whiteSpace: 'nowrap',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
  },
  label: { color: tokens.colorNeutralForeground3 },
  table: { width: '100%', borderCollapse: 'collapse', fontVariantNumeric: 'tabular-nums' },
  th: {
    textAlign: 'right',
    fontWeight: tokens.fontWeightRegular,
    color: tokens.colorNeutralForeground3,
    paddingBlock: tokens.spacingVerticalXXS,
    paddingLeft: tokens.spacingHorizontalM,
    maxWidth: '120px',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
  rowHead: { textAlign: 'left', fontWeight: tokens.fontWeightSemibold, color: tokens.colorNeutralForeground1 },
  td: { textAlign: 'right', paddingBlock: tokens.spacingVerticalXXS, borderTop: `1px solid ${tokens.colorNeutralStroke2}` },
  tdLabel: { textAlign: 'left' },
  chat: {
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1fr) 96px 36px',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    width: '100%',
    justifyContent: 'stretch',
    minWidth: 0,
    paddingInline: tokens.spacingHorizontalXS,
  },
  chatTitle: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', textAlign: 'left' },
  track: { height: '4px', borderRadius: tokens.borderRadiusCircular, backgroundColor: tokens.colorNeutralBackground5 },
  fill: { height: '100%', borderRadius: tokens.borderRadiusCircular, backgroundColor: tokens.colorBrandBackground },
  thumbs: { display: 'inline-flex', alignItems: 'center', gap: '3px', marginLeft: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3, '& svg': { width: '12px', height: '12px' } },
  share: { textAlign: 'right', color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums' },
  note: { display: 'block', color: tokens.colorNeutralForeground3, marginTop: tokens.spacingVerticalL },
  empty: { display: 'block', color: tokens.colorNeutralForeground3, marginTop: tokens.spacingVerticalL },
});

function Stat({ label, value }: { label: string; value: string }) {
  const styles = useStyles();
  return (
    <div className={styles.cell}>
      <Text size={200} className={styles.label}>
        {label}
      </Text>
      <Text size={200}>{value}</Text>
    </div>
  );
}

const ROWS: { label: string; value: (c: UsageCounts, local?: boolean | null) => string }[] = [
  { label: 'Input', value: (c) => compact(c.input) },
  { label: 'Output', value: (c) => compact(c.output) },
  { label: 'Cache read', value: (c) => compact(c.cache_read) },
  { label: 'Cache write', value: (c) => compact(c.cache_write) },
  { label: 'Cost', value: (c, local) => money(c, local) },
];

/* The two models used most get a column each, like the totals beside them. */
const COLUMNS = 2;

export function UsageView({ summary, onOpenConversation }: { summary: UsageSummary; onOpenConversation?: (id: string) => void }) {
  const styles = useStyles();
  const { totals, models, conversations } = summary;
  if (totals.replies === 0) {
    return <Caption1 className={styles.empty}>No replies in this period.</Caption1>;
  }
  const shown: UsageModel[] = models.slice(0, COLUMNS);

  return (
    <>
      <Text weight="semibold" className={styles.heading}>
        This period
      </Text>
      <div className={styles.grid}>
        <Stat label="Cost" value={money(totals, models.every((m) => m.local))} />
        <Stat label="Replies" value={compact(totals.replies)} />
        <Stat label="Model calls" value={compact(totals.model_calls)} />
        <Stat label="Tool calls" value={compact(totals.tool_calls)} />
        <Stat label="Cache hit" value={summary.cache_hit === null ? '—' : percent(summary.cache_hit)} />
        <Stat label="Tokens" value={compact(tokensOf(totals))} />
      </div>
      <div className={styles.shares}>
        {models.slice(0, 3).map((m) => (
          <Fragment key={m.model}>
            <Text size={200} className={mergeClasses(styles.cell, styles.label)} title={m.model}>
              {shortModel(m.model)}
              {m.local ? ' · on this machine' : ''}
              {(m.liked || m.disliked) ? (
                <span className={styles.thumbs} title="Your thumbs on this model's replies">
                  <PnxThumbUp16 aria-label="liked" /> {m.liked ?? 0}
                  <PnxThumbDown16 aria-label="disliked" /> {m.disliked ?? 0}
                </span>
              ) : null}
            </Text>
            <Text size={200} className={mergeClasses(styles.cell, styles.share)}>
              {percent(m.share)}
            </Text>
          </Fragment>
        ))}
      </div>

      <Text weight="semibold" className={styles.heading}>
        Breakdown
      </Text>
      <table className={styles.table}>
        <thead>
          <tr>
            <th className={mergeClasses(styles.th, styles.rowHead)} scope="col">
              <Text size={200} weight="semibold">
                Tokens
              </Text>
            </th>
            {shown.map((m) => (
              <th key={m.model} className={styles.th} scope="col" title={m.model}>
                <Text size={200}>{shortModel(m.model)}</Text>
              </th>
            ))}
            <th className={styles.th} scope="col">
              <Text size={200}>Total</Text>
            </th>
          </tr>
        </thead>
        <tbody>
          {ROWS.map((row) => (
            <tr key={row.label}>
              <th scope="row" className={mergeClasses(styles.td, styles.tdLabel)}>
                <Text size={200} weight="regular">
                  {row.label}
                </Text>
              </th>
              {shown.map((m) => (
                <td key={m.model} className={styles.td}>
                  <Text size={200}>{row.value(m, m.local)}</Text>
                </td>
              ))}
              <td className={styles.td}>
                <Text size={200}>{row.value(totals, models.every((m) => m.local))}</Text>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {conversations.length > 0 && (
        <>
          <Text weight="semibold" className={styles.heading}>
            What's using it
          </Text>
          {conversations.map((c) => (
            <Button
              key={c.id}
              appearance="transparent"
              className={styles.chat}
              onClick={() => onOpenConversation?.(c.id)}
              aria-label={`${c.title}: ${percent(c.share)} of tokens`}
            >
              <Text size={200} className={styles.chatTitle}>
                {c.title}
              </Text>
              <div className={styles.track} aria-hidden="true">
                <div className={styles.fill} style={{ width: `${Math.max(2, c.share * 100)}%` }} />
              </div>
              <Text size={200} className={styles.share}>
                {percent(c.share)}
              </Text>
            </Button>
          ))}
        </>
      )}

      <Caption1 className={styles.note}>
        Cost is what providers reported with each reply; models on this machine are free. A “+” means some replies
        had no reported cost. Incognito and deleted chats aren't counted.
      </Caption1>
    </>
  );
}

export function UsageButton({ onOpenConversation }: { onOpenConversation?: (id: string) => void }) {
  const styles = useStyles();
  const [open, setOpen] = useState(false);
  const [period, setPeriod] = useState<Period>('session');
  const [summary, setSummary] = useState<UsageSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [limits, setLimits] = useState<Limits | null>(null);

  useEffect(() => {
    if (!open) return;
    let live = true;
    // Its own request: a limit that can't be read must not hide the usage.
    api.limits().then((l) => live && setLimits(l), () => undefined);
    return () => {
      live = false;
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setError(null);
    api
      .usage(sinceFor(period))
      .then((s) => !cancelled && setSummary(s))
      .catch((e) => {
        if (cancelled) return;
        setSummary(null);
        setError(friendlyError(e));
      });
    return () => {
      cancelled = true;
    };
  }, [open, period]);

  return (
    <Popover open={open} onOpenChange={(_, d) => setOpen(d.open)} positioning="below-end" withArrow>
      <PopoverTrigger disableButtonEnhancement>
        <Tooltip content="Usage" relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxUsage16 />} />
        </Tooltip>
      </PopoverTrigger>
      <PopoverSurface className={styles.surface} aria-label="Usage">
        <div className={styles.head}>
          <Text weight="semibold" size={400}>
            Usage
          </Text>
          <Dropdown
            size="small"
            className={styles.period}
            aria-label="Period"
            value={PERIODS.find((p) => p.key === period)?.label}
            selectedOptions={[period]}
            onOptionSelect={(_, d) => d.optionValue && setPeriod(d.optionValue as Period)}
          >
            {PERIODS.map((p) => (
              <Option key={p.key} value={p.key}>
                {p.label}
              </Option>
            ))}
          </Dropdown>
        </div>
        {limits && <LimitsView limits={limits} />}
        {error ? (
          <Caption1 className={styles.empty}>{error}</Caption1>
        ) : summary === null ? (
          <GooSpinner size="tiny" className={styles.empty} />
        ) : (
          <UsageView
            summary={summary}
            onOpenConversation={(id) => {
              setOpen(false);
              onOpenConversation?.(id);
            }}
          />
        )}
      </PopoverSurface>
    </Popover>
  );
}
