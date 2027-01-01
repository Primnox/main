/* The charts of Admin › Overview: one value for each day. Pointed at, or walked through with the arrow keys, a day says its numbers; the same numbers are
 * a table for whoever would rather read them (AdminOverview.tsx). Two colours, tried for colour-blind eyes on the app's own cards, dark and light
 * (2027-01-01); red is only ever "failed", and is named beside it. */
import { useContext, useId, useRef, useState } from 'react';
import { Caption1, Subtitle2, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxArrowDown12, PnxArrowUp12, ThemeModeContext } from '@primnox/ui';
import { useElementWidth } from '../app/useWidth';
import { dayName, namedDays, ticks } from './adminTrends';

export const CHART_COLOURS = { dark: { main: '#8e95e1', failed: '#e5484d' }, light: { main: '#5b61c9', failed: '#c5302f' } } as const;

const useStyles = makeStyles({
  card: {
    display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, padding: '16px 18px 12px', minWidth: 0, boxSizing: 'border-box',
    borderRadius: tokens.borderRadiusXLarge, backgroundColor: tokens.colorNeutralBackground2, border: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  head: { display: 'flex', alignItems: 'baseline', gap: tokens.spacingHorizontalM, flexWrap: 'wrap' },
  grow: { flex: 1 },
  dim: { color: tokens.colorNeutralForeground3 },
  legend: { display: 'flex', gap: tokens.spacingHorizontalM, color: tokens.colorNeutralForeground3 },
  key: { display: 'inline-flex', alignItems: 'center', gap: '6px' },
  swatch: { width: '10px', height: '10px', borderRadius: '3px' },
  plot: { position: 'relative', width: '100%', borderRadius: tokens.borderRadiusMedium, outlineStyle: 'none', ':focus-visible': { boxShadow: `0 0 0 2px ${tokens.colorStrokeFocus2}` } },
  svg: { display: 'block', width: '100%', overflow: 'visible' },
  axis: { fill: tokens.colorNeutralForeground3, fontSize: '11px', fontVariantNumeric: 'tabular-nums' },
  tip: {
    position: 'absolute', top: '0px', zIndex: 2, pointerEvents: 'none', display: 'flex', flexDirection: 'column', gap: '2px', padding: '8px 10px', whiteSpace: 'nowrap',
    borderRadius: tokens.borderRadiusLarge, backgroundColor: tokens.colorNeutralBackground1, border: `1px solid ${tokens.colorNeutralStroke1}`, boxShadow: tokens.shadow8, fontSize: tokens.fontSizeBase200,
  },
  tipValue: { fontWeight: tokens.fontWeightSemibold, fontSize: tokens.fontSizeBase300 },
  tableWrap: { maxHeight: '216px', overflowY: 'auto' },
  number: { fontVariantNumeric: 'tabular-nums' },
  // ── a number with where it is going ──
  value: { fontSize: '30px', lineHeight: '36px', fontWeight: tokens.fontWeightSemibold, letterSpacing: '-0.02em' },
  figureRow: { display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', gap: tokens.spacingHorizontalS },
  change: { display: 'inline-flex', alignItems: 'center', gap: '4px', color: tokens.colorNeutralForeground3 },
  good: { color: tokens.colorPaletteGreenForeground1 },
  bad: { color: tokens.colorPaletteRedForeground1 },
});

export const useChartColours = () => CHART_COLOURS[useContext(ThemeModeContext)?.effectiveMode ?? 'dark'];

/** `of` null: not known for that day. `failed` is a part of it. */
export type Point = { day: string; value: number | null; failed?: number };

const H = 168;
const TOP = 10;
const FOOT = 22;
const SIDE = 40;

export function DayChart({ title, note, points, form, say, one, asTable, whole = true }: {
  title: string;
  note?: string;
  points: Point[];
  /** Amounts stand as bars; how many there are runs as a line. */
  form: 'bars' | 'line';
  say: (n: number) => string;
  /** What is counted, for the tooltip and the table: "replies". */
  one: string;
  asTable: boolean;
  whole?: boolean;
}) {
  const s = useStyles();
  const c = useChartColours();
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const measured = useElementWidth(box);
  const W = Number.isFinite(measured) ? measured : 480;
  const [at, setAt] = useState<number | null>(null);
  const failures = points.some((p) => (p.failed ?? 0) > 0);
  const most = Math.max(0, ...points.map((p) => p.value ?? 0));
  const marks = ticks(most, whole);
  const top = marks[marks.length - 1]!;
  const band = (W - SIDE - 8) / points.length;
  const x = (i: number) => SIDE + band * (i + 0.5);
  const y = (v: number) => TOP + (H - TOP - FOOT) * (1 - v / top);
  const thick = Math.max(2, Math.min(24, band - 2));
  const named = namedDays(points.length, W - SIDE);
  const spoken = (p: Point) => (p.value === null ? 'not known' : `${say(p.value)} ${one}${p.failed ? `, ${p.failed} failed` : ''}`);
  const sum = points.reduce((n, p) => n + (p.value ?? 0), 0);
  const near = (clientX: number) => {
    const r = box.current!.getBoundingClientRect();
    setAt(Math.max(0, Math.min(points.length - 1, Math.floor(((clientX - r.left) * (W / r.width) - SIDE) / band))));
  };
  const onKey = (e: React.KeyboardEvent) => {
    const to = { ArrowLeft: (at ?? points.length) - 1, ArrowRight: (at ?? -1) + 1, Home: 0, End: points.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    setAt(Math.max(0, Math.min(points.length - 1, to)));
  };
  const known = points.map((p, i) => ({ ...p, i })).filter((p): p is Point & { value: number; i: number } => p.value !== null);
  const line = known.map((p, n) => `${n ? 'L' : 'M'}${x(p.i).toFixed(1)} ${y(p.value).toFixed(1)}`).join('');
  /** Square at the foot, round at the top. */
  const column = (cx: number, from: number, to: number, round: boolean) => {
    const [l, r, h] = [cx - thick / 2, cx + thick / 2, from - to];
    const k = round ? Math.min(4, thick / 2, h) : 0;
    return `M${l} ${from}V${to + k}Q${l} ${to} ${l + k} ${to}H${r - k}Q${r} ${to} ${r} ${to + k}V${from}Z`;
  };
  const p = at === null ? null : points[at]!;
  return (
    <section className={s.card} aria-labelledby={id}>
      <div className={s.head}>
        <Subtitle2 id={id}>{title}</Subtitle2>
        {note && <Caption1 className={s.dim}>{note}</Caption1>}
        <span className={s.grow} />
        {failures && !asTable && (
          <Caption1 className={s.legend}>
            <span className={s.key}><i className={s.swatch} style={{ backgroundColor: c.main }} />Finished</span>
            <span className={s.key}><i className={s.swatch} style={{ backgroundColor: c.failed }} />Failed</span>
          </Caption1>
        )}
      </div>
      {asTable ? (
        <div className={s.tableWrap}>
          <Table size="extra-small" aria-label={title}>
            <TableHeader><TableRow><TableHeaderCell>Day</TableHeaderCell><TableHeaderCell>{one[0]!.toUpperCase() + one.slice(1)}</TableHeaderCell>{failures && <TableHeaderCell>Failed</TableHeaderCell>}</TableRow></TableHeader>
            <TableBody>
              {[...points].reverse().map((d) => (
                <TableRow key={d.day}><TableCell>{dayName(d.day)}</TableCell><TableCell className={s.number}>{d.value === null ? 'Not known' : say(d.value)}</TableCell>{failures && <TableCell className={s.number}>{d.failed ?? 0}</TableCell>}</TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : (
        <div
          ref={box}
          className={s.plot}
          tabIndex={0}
          role="group"
          aria-label={`${title}: ${say(sum)} ${one} in ${points.length} days. The arrow keys go from day to day.`}
          onPointerMove={(e) => near(e.clientX)}
          onPointerDown={(e) => near(e.clientX)}
          onPointerLeave={() => setAt(null)}
          onKeyDown={onKey}
          onBlur={() => setAt(null)}
        >
          <svg className={s.svg} height={H} viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
            {marks.map((m) => (
              <g key={m}>
                <line x1={SIDE} x2={W} y1={y(m)} y2={y(m)} stroke={tokens.colorNeutralStroke2} strokeWidth={1} />
                <text className={s.axis} x={SIDE - 8} y={y(m) + 4} textAnchor="end">{say(m)}</text>
              </g>
            ))}
            {points.map((d, i) => named.has(i) && <text key={d.day} className={s.axis} x={x(i)} y={H - 4} textAnchor={i === points.length - 1 && band < 44 ? 'end' : 'middle'} dx={i === points.length - 1 && band < 44 ? band / 2 + 4 : 0}>{dayName(d.day)}</text>)}
            {form === 'line' && at !== null && <line x1={x(at)} x2={x(at)} y1={TOP} y2={H - FOOT} stroke={tokens.colorNeutralStroke1} strokeWidth={1} />}
            {form === 'bars' && known.map((d) => {
              const bad = d.failed ?? 0;
              const good = d.value - bad;
              const quiet = at !== null && at !== d.i;
              // 2px of the card between the two parts of a day.
              const split = bad && good ? 2 : 0;
              return (
                <g key={d.day} opacity={quiet ? 0.45 : 1}>
                  {good > 0 && <path d={column(x(d.i), y(0), Math.min(y(0) - 1, y(good)), !bad)} fill={c.main} />}
                  {bad > 0 && <path d={column(x(d.i), y(good) - split, Math.min(y(good) - split - 2, y(d.value)), true)} fill={c.failed} />}
                </g>
              );
            })}
            {form === 'line' && known.length > 0 && (
              <>
                <path d={`${line}L${x(known[known.length - 1]!.i)} ${y(0)}L${x(known[0]!.i)} ${y(0)}Z`} fill={c.main} opacity={0.1} />
                <path d={line} fill="none" stroke={c.main} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
                {[at !== null && points[at]!.value !== null ? at : known[known.length - 1]!.i].map((i) => <circle key="dot" cx={x(i)} cy={y(points[i]!.value!)} r={4} fill={c.main} stroke={tokens.colorNeutralBackground2} strokeWidth={2} />)}
              </>
            )}
          </svg>
          {p && at !== null && (
            <div className={s.tip} style={x(at) > W / 2 ? { right: `${W - x(at) + 12}px` } : { left: `${x(at) + 12}px` }}>
              <span className={s.tipValue}>{p.value === null ? 'Not known' : `${say(p.value)} ${one}`}</span>
              {!!p.failed && <span>{p.failed} failed</span>}
              <span className={s.dim}>{dayName(p.day, true)}</span>
            </div>
          )}
          <span role="status" style={{ position: 'absolute', width: 1, height: 1, overflow: 'hidden', clipPath: 'inset(50%)' }}>{p ? `${dayName(p.day, true)}: ${spoken(p)}` : ''}</span>
        </div>
      )}
    </section>
  );
}

/** One number, against as many days before (which the heading above them says), with how it went. `better`: which way is good; without it neither is. */
export function Figure({ label, value, change, better, values }: {
  label: string;
  value: string;
  change: { by: number; words: string } | null;
  better?: 'more' | 'less';
  values: (number | null)[];
}) {
  const s = useStyles();
  const c = useChartColours();
  const up = change && change.by > 0;
  const tone = !change || change.by === 0 || !better ? undefined : (better === 'more') === !!up ? s.good : s.bad;
  const had = values.filter((v): v is number => v !== null);
  const most = Math.max(1e-9, ...had);
  const [W, h] = [76, 28];
  const at = (v: number, i: number) => `${((i / Math.max(1, had.length - 1)) * (W - 8) + 4).toFixed(1)} ${(h - 4 - (v / most) * (h - 8)).toFixed(1)}`;
  return (
    <div className={s.card} role="group" aria-label={label}>
      <Caption1 className={s.dim}>{label}</Caption1>
      <div className={s.figureRow}>
        <span className={s.value}>{value}</span>
        {had.length > 1 && had.some((v) => v > 0) && (
          <svg width={W} height={h} aria-hidden="true">
            <polyline points={had.map(at).join(' ')} fill="none" stroke={tokens.colorNeutralForeground4} strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
            <circle cx={at(had[had.length - 1]!, had.length - 1).split(' ')[0]} cy={at(had[had.length - 1]!, had.length - 1).split(' ')[1]} r={3} fill={c.main} />
          </svg>
        )}
      </div>
      {change ? (
        <Caption1 className={mergeClasses(s.change, tone)}>
          {change.by > 0 ? <PnxArrowUp12 /> : change.by < 0 ? <PnxArrowDown12 /> : null}
          <span>{change.words}</span>
        </Caption1>
      ) : (
        <Caption1 className={s.change}>{had.length ? 'Nothing to compare with yet' : ' '}</Caption1>
      )}
    </div>
  );
}
