import { useMemo, useState, type CSSProperties } from 'react';
import { Caption1, SearchBox, Tab, TabList, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { ChartView, type ChartData } from './ChartView';

type Cell = { t?: string; f?: string; n?: 1; b?: 1; i?: 1; s?: number; c?: string; bg?: string; a?: string; w?: 1; top?: 1; u?: 1; span?: [number, number] };
export type Grid = { rows: (Cell | null)[][]; widths: number[]; heights?: Record<string, number>; freeze: [number, number]; lines: boolean; charts: ChartData[]; cut: boolean; total: [number, number] };
export type Sheet = { name: string; header: string[]; rows: string[][]; total_rows: number; truncated: boolean; grid?: Grid };

const HEAD = 24;
const GUTTER = 44;

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0, gap: tokens.spacingVerticalS },
  bar: { flex: 'none', display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, minHeight: '32px' },
  cell: {
    flex: 1, minWidth: 0, display: 'flex', gap: tokens.spacingHorizontalS, alignItems: 'center', height: '30px', padding: '0 12px', borderRadius: '8px', backgroundColor: tokens.colorNeutralBackground3,
    '& span': { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  },
  where: { color: tokens.colorNeutralForeground3, minWidth: '34px', fontVariantNumeric: 'tabular-nums' },
  find: { width: '180px', flex: 'none' },
  // A workbook is ink on white paper whatever the app's theme, as its own colours expect.
  paper: { flex: '1 1 50%', minHeight: 0, overflow: 'auto', backgroundColor: '#fff', color: '#1b1f24', borderRadius: '8px', border: `1px solid ${tokens.colorNeutralStroke2}`, colorScheme: 'light' },
  table: { borderCollapse: 'separate', borderSpacing: 0, tableLayout: 'fixed', fontFamily: '"Segoe UI", system-ui, sans-serif', fontSize: '13px' },
  edge: {
    position: 'sticky', zIndex: 2, backgroundColor: '#f3f4f5', color: '#5b6370', fontWeight: 400, fontSize: '11px', textAlign: 'center', padding: 0, userSelect: 'none',
    borderRight: '1px solid #dfe2e5', borderBottom: '1px solid #dfe2e5',
  },
  edgeOn: { backgroundColor: '#dfe3f7', color: '#23274d' },
  td: { position: 'relative', height: '22px', padding: '1px 6px', whiteSpace: 'nowrap', overflow: 'hidden', cursor: 'cell', backgroundColor: '#fff', verticalAlign: 'middle', outlineStyle: 'none' },
  lines: { borderRight: '1px solid #e9ebed', borderBottom: '1px solid #e9ebed' },
  rule: { borderBottom: '1px solid #dfe2e5' },
  on: { boxShadow: 'inset 0 0 0 2px #5b64c9' },
  hit: { backgroundColor: '#fff3b8 !important' },
  // The grid keeps at least half: a sheet is read first, its charts beside or below it.
  charts: { flex: '0 1 230px', minHeight: '150px', maxHeight: '42%', display: 'flex', gap: tokens.spacingHorizontalM, overflowX: 'auto', paddingBottom: '2px' },
  chart: { flex: '1 0 300px', maxWidth: '560px', padding: '8px', boxSizing: 'border-box', borderRadius: '8px', backgroundColor: '#fff', border: `1px solid ${tokens.colorNeutralStroke2}` },
  tabs: { flex: 'none', overflowX: 'auto' },
  note: { flex: 'none', color: tokens.colorNeutralForeground3 },
});

/** 1 → A, 27 → AA. */
export function letter(n: number): string {
  let out = '';
  for (let v = n; v > 0; v = Math.floor((v - 1) / 26)) out = String.fromCharCode(65 + ((v - 1) % 26)) + out;
  return out;
}

const NUMBER = /^\s*[-–(]?\s*[^\w\s.,-]{0,3}\s*-?\d[\d,.]*\s*%?\)?\s*$/;

/** A CSV or a large workbook carries only its words: the first row is the header, number columns line up. */
export function gridOf(sheet: Sheet): Grid {
  if (sheet.grid) return sheet.grid;
  const all = sheet.header?.length ? [sheet.header, ...sheet.rows] : sheet.rows;
  const cols = Math.max(0, ...all.map((r) => r.length));
  const right = Array.from({ length: cols }, (_, c) => {
    const have = sheet.rows.map((r) => r[c] ?? '').filter((v) => v !== '');
    return have.length > 0 && have.every((v) => NUMBER.test(v));
  });
  const widths = Array.from({ length: cols }, (_, c) => Math.max(64, Math.min(320, Math.max(...all.slice(0, 100).map((r) => (r[c] ?? '').length)) * 7.4 + 18)));
  return {
    rows: all.map((r, i) => Array.from({ length: cols }, (_, c) => ({ t: r[c] ?? '', ...(right[c] ? { a: 'right', n: 1 as const } : {}), ...(i === 0 && sheet.header?.length ? { b: 1 as const, bg: '#f3f4f5' } : {}) }))),
    widths, freeze: sheet.header?.length ? [1, 0] : [0, 0], lines: true, charts: [], cut: sheet.truncated, total: [sheet.total_rows + 1, cols],
  };
}

/** A workbook as Excel shows it: column letters, its own formats, frozen headers, its charts. */
export function SheetViewer({ sheets }: { sheets: Sheet[] }) {
  const s = useStyles();
  const [which, setWhich] = useState(0);
  const [at, setAt] = useState<[number, number] | null>(null);
  const [find, setFind] = useState('');
  const sheet = sheets[Math.min(which, sheets.length - 1)]!;
  const g = useMemo(() => gridOf(sheet), [sheet]);
  const needle = find.trim().toLowerCase();
  const found = useMemo(() => (needle ? g.rows.reduce((n, r) => n + r.filter((c) => c?.t?.toLowerCase().includes(needle)).length, 0) : 0), [g, needle]);
  const picked = at ? g.rows[at[0]]?.[at[1]] : null;

  // Frozen rows and columns stack under the letters and numbers.
  const [fr, fc] = g.freeze;
  const tall = (r: number) => Math.max(g.heights?.[r + 1] ?? 22, ...(g.rows[r] ?? []).map((c) => (c?.s ? c.s * 1.7 : 22)));
  const heights = g.rows.slice(0, fr).map((_, r) => tall(r));
  const tops = heights.map((_, i) => HEAD + heights.slice(0, i).reduce((a, b) => a + b, 0));
  const lefts = g.widths.slice(0, fc).map((_, i) => GUTTER + g.widths.slice(0, i).reduce((a, b) => a + b, 0));

  const move = (r: number, c: number) => {
    const row = Math.max(0, Math.min(g.rows.length - 1, r));
    const col = Math.max(0, Math.min(g.widths.length - 1, c));
    setAt([row, col]);
  };
  return (
    <div className={s.root}>
      {sheets.length > 1 && (
        <TabList size="small" className={s.tabs} selectedValue={which} onTabSelect={(_, d) => { setWhich(d.value as number); setAt(null); }} aria-label="Sheets">
          {sheets.map((x, i) => <Tab key={`${x.name}-${i}`} value={i}>{x.name}</Tab>)}
        </TabList>
      )}
      <div className={s.bar}>
        <Caption1 className={s.cell} aria-live="polite">
          <span className={s.where}>{at ? `${letter(at[1] + 1)}${at[0] + 1}` : ''}</span>
          <span>{at ? picked?.f ?? picked?.t ?? '' : 'Press a cell'}</span>
        </Caption1>
        <SearchBox size="small" className={s.find} placeholder="Find in this sheet" value={find} onChange={(_, d) => setFind(d.value)} aria-label="Find in this sheet" />
        {needle && <Caption1 role="status">{found === 0 ? 'None' : `${found} found`}</Caption1>}
      </div>
      <div
        className={s.paper}
        tabIndex={0}
        role="region"
        aria-label={`Sheet ${sheet.name}`}
        onKeyDown={(e) => {
          const by = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[e.key];
          if (!by || !at) return;
          e.preventDefault();
          e.stopPropagation();
          move(at[0] + by[0]!, at[1] + by[1]!);
          e.currentTarget.querySelector(`[data-at="${at[0] + by[0]!}-${at[1] + by[1]!}"]`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
        }}
      >
        <table className={s.table} style={{ width: GUTTER + g.widths.reduce((a, b) => a + b, 0) }}>
          <colgroup>
            <col style={{ width: GUTTER }} />
            {g.widths.map((w, i) => <col key={i} style={{ width: w }} />)}
          </colgroup>
          <thead>
            <tr style={{ height: HEAD }}>
              <th className={s.edge} style={{ top: 0, left: 0, zIndex: 4 }} aria-hidden="true" />
              {g.widths.map((_, c) => (
                <th key={c} scope="col" className={mergeClasses(s.edge, at?.[1] === c && s.edgeOn)} style={{ top: 0, left: lefts[c], zIndex: c < fc ? 4 : 3 }}>{letter(c + 1)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {g.rows.map((row, r) => (
              <tr key={r} style={{ height: tall(r) }}>
                <th scope="row" className={mergeClasses(s.edge, at?.[0] === r && s.edgeOn)} style={{ left: 0, top: tops[r], zIndex: r < fr ? 4 : 2 }}>{r + 1}</th>
                {row.map((c, k) => {
                  if (!c) return null;
                  // Words run on over an empty neighbour, as they do in Excel.
                  const spill = !!c.t && !c.n && !c.w && !c.span && !row[k + 1]?.t;
                  const look: CSSProperties = {
                    textAlign: (c.a as CSSProperties['textAlign']) ?? (c.n ? 'right' : 'left'), fontWeight: c.b ? 600 : undefined, fontStyle: c.i ? 'italic' : undefined,
                    fontSize: c.s ? `${c.s * 1.18}px` : undefined, color: c.c, backgroundColor: c.bg, whiteSpace: c.w ? 'normal' : undefined,
                    overflow: spill ? 'visible' : undefined, zIndex: r < fr || k < fc ? 1 + Number(r < fr) + Number(k < fc) : spill ? 1 : undefined,
                    position: r < fr || k < fc ? 'sticky' : undefined, top: r < fr ? tops[r] : undefined, left: k < fc ? lefts[k] : undefined,
                    borderTop: c.top ? '2px solid #9aa1aa' : undefined, fontVariantNumeric: c.n ? 'tabular-nums' : undefined,
                  };
                  return (
                    <td
                      key={k}
                      data-at={`${r}-${k}`}
                      rowSpan={c.span?.[0]}
                      colSpan={c.span?.[1]}
                      title={c.t && c.t.length * 7.4 > (g.widths[k] ?? 0) ? c.t : undefined}
                      className={mergeClasses(s.td, g.lines ? s.lines : undefined, !!c.u && s.rule, at?.[0] === r && at[1] === k && s.on, !!needle && !!c.t?.toLowerCase().includes(needle) && s.hit)}
                      style={look}
                      onClick={() => setAt([r, k])}
                    >
                      {c.t}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
        {g.rows.length === 0 && <Caption1 style={{ display: 'block', padding: 16 }}>This sheet is empty.</Caption1>}
      </div>
      {g.charts.length > 0 && (
        <div className={s.charts} role="group" aria-label="Charts in this sheet">
          {g.charts.map((c, i) => <div key={i} className={s.chart}><ChartView chart={c} ink="#1b1f24" w={520} h={270} /></div>)}
        </div>
      )}
      {g.cut && <Caption1 className={s.note}>Showing {g.rows.length} of {g.total[0]} rows. Download the file to see them all.</Caption1>}
    </div>
  );
}
