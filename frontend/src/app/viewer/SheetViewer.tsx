import { useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { Caption1, Tab, TabList, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { ChartView, type ChartData } from './ChartView';
import { Editing } from './EditText';
import { FindBox, findKey } from './FindBox';

/** `t` what is shown, `v` the number behind it, `f` the formula behind that. */
export type Cell = { t?: string; v?: number; f?: string; /** What to type to get it, where that isn't `t`. */ e?: string; n?: 1; b?: 1; i?: 1; x?: 1; s?: number; c?: string; bg?: string; a?: string; w?: 1; top?: 1; u?: 1; span?: [number, number] };
export type Grid = { rows: (Cell | null)[][]; widths: number[]; heights?: Record<string, number>; freeze: [number, number]; lines: boolean; charts: ChartData[]; cut: boolean; total: [number, number]; tab?: string };
export type Sheet = { name: string; header: string[]; rows: string[][]; total_rows: number; truncated: boolean; grid?: Grid };
type Spot = [number, number];

const HEAD = 24;
/** Rows drawn above and below the ones in view. */
const SPARE = 16;

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0, gap: tokens.spacingVerticalS },
  bar: { flex: 'none', display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS, minHeight: '32px' },
  cell: {
    flex: '1 1 150px', minWidth: 0, display: 'flex', gap: tokens.spacingHorizontalS, alignItems: 'center', height: '30px', padding: '0 12px', borderRadius: '8px', backgroundColor: tokens.colorNeutralBackground3,
    '& span': { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  },
  where: { color: tokens.colorNeutralForeground3, minWidth: '34px', flex: 'none', fontVariantNumeric: 'tabular-nums' },
  said: { userSelect: 'text' },
  // What is typed is the whole width of its cell, in the cell's own type.
  type: { position: 'absolute', inset: 0, width: '100%', height: '100%', boxSizing: 'border-box', padding: '0 5px', border: 'none', outline: '2px solid #5b64c9', outlineOffset: '-2px', backgroundColor: '#fff', color: '#1b1f24', font: 'inherit', zIndex: 6 },
  // Typing a formula in half a phone's width showed six letters of it.
  wide: { '@container (max-width: 480px)': { flexBasis: '100%' } },
  formula: { flex: 1, minWidth: 0, height: '28px', padding: 0, border: 'none', outlineStyle: 'none', backgroundColor: 'transparent', color: 'inherit', font: 'inherit', fontSize: tokens.fontSizeBase300 },
  // A workbook is ink on white paper whatever the app's theme, as its own colours expect.
  paper: {
    flex: '1 1 50%', minHeight: 0, overflow: 'auto', backgroundColor: '#fff', color: '#1b1f24', borderRadius: '8px', border: `1px solid ${tokens.colorNeutralStroke2}`, colorScheme: 'light', userSelect: 'none', overscrollBehavior: 'contain',
    ':focus-visible': { outline: '2px solid var(--pnx-main, #8e95e1)', outlineOffset: '1px' },
  },
  table: { borderCollapse: 'separate', borderSpacing: 0, tableLayout: 'fixed', fontFamily: '"Segoe UI", system-ui, sans-serif', fontSize: '13px' },
  edge: {
    position: 'sticky', zIndex: 2, backgroundColor: '#f3f4f5', color: '#5b6370', fontWeight: 400, fontSize: '11px', lineHeight: 1.25, textAlign: 'center', padding: 0, boxSizing: 'border-box', cursor: 'pointer',
    borderRight: '1px solid #dfe2e5', borderBottom: '1px solid #dfe2e5',
  },
  edgeOn: { backgroundColor: '#dfe3f7', color: '#23274d' },
  td: { position: 'relative', boxSizing: 'border-box', padding: '0 6px', lineHeight: 1.25, whiteSpace: 'nowrap', overflow: 'hidden', cursor: 'cell', backgroundColor: '#fff', verticalAlign: 'middle', outlineStyle: 'none' },
  lines: { borderRight: '1px solid #e9ebed', borderBottom: '1px solid #e9ebed' },
  rule: { borderBottom: '1px solid #dfe2e5' },
  // Where frozen rows or columns end, so what slides under them has an edge to slide under.
  foot: { borderBottom: '1px solid #b9bfc7' },
  side: { borderRight: '1px solid #b9bfc7' },
  hit: { backgroundColor: '#fff3b8 !important' },
  hitOn: { backgroundColor: '#ffbe6b !important' },
  in: { '::after': { content: '""', position: 'absolute', inset: 0, backgroundColor: 'rgba(91,100,201,.14)', pointerEvents: 'none' } },
  on: { '::before': { content: '""', position: 'absolute', inset: 0, boxShadow: 'inset 0 0 0 2px #5b64c9', pointerEvents: 'none' } },
  // The grid keeps at least half: a sheet is read first, its charts beside or below it.
  charts: { flex: '0 1 230px', minHeight: '150px', maxHeight: '42%', display: 'flex', gap: tokens.spacingHorizontalM, overflowX: 'auto', paddingBottom: '2px' },
  chart: { flex: '1 0 300px', maxWidth: '560px', padding: '8px', boxSizing: 'border-box', borderRadius: '8px', backgroundColor: '#fff', border: `1px solid ${tokens.colorNeutralStroke2}` },
  tabs: { flex: 'none', overflowX: 'auto', scrollbarWidth: 'thin' },
  dot: { display: 'inline-block', width: '8px', height: '8px', marginRight: '6px', borderRadius: '50%' },
  foot2: { flex: 'none', display: 'flex', flexWrap: 'wrap', columnGap: tokens.spacingHorizontalL, color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums' },
  sums: { display: 'flex', flexWrap: 'wrap', columnGap: tokens.spacingHorizontalM, marginLeft: 'auto', color: tokens.colorNeutralForeground1 },
});

/** 1 → A, 27 → AA. */
export function letter(n: number): string {
  let out = '';
  for (let v = n; v > 0; v = Math.floor((v - 1) / 26)) out = String.fromCharCode(65 + ((v - 1) % 26)) + out;
  return out;
}

// Tried only on what could be one: a cell padded with thousands of spaces held the window still.
const LONGEST_NUMBER = 100;
const NUMBER = /^\s*[-–(]?\s*[^\w\s.,-]{0,3}\s*-?\d[\d,.]*\s*%?\)?\s*$/;

/** A CSV or a large workbook carries only its words: the first row is the header, number columns line up. */
export function gridOf(sheet: Sheet): Grid {
  if (sheet.grid) return sheet.grid;
  const all = sheet.header?.length ? [sheet.header, ...sheet.rows] : sheet.rows;
  const cols = all.reduce((n, r) => Math.max(n, r.length), 0);
  const right = Array.from({ length: cols }, (_, c) => {
    const have = sheet.rows.map((r) => r[c] ?? '').filter((v) => v !== '');
    return have.length > 0 && have.every((v) => v.length <= LONGEST_NUMBER && NUMBER.test(v));
  });
  const widths = Array.from({ length: cols }, (_, c) => Math.max(64, Math.min(320, Math.max(...all.slice(0, 100).map((r) => (r[c] ?? '').length)) * 7.4 + 18)));
  return {
    rows: all.map((r, i) => Array.from({ length: cols }, (_, c) => ({ t: r[c] ?? '', ...(right[c] ? { a: 'right', n: 1 as const } : {}), ...(i === 0 && sheet.header?.length ? { b: 1 as const, bg: '#f3f4f5' } : {}) }))),
    widths, freeze: sheet.header?.length ? [1, 0] : [0, 0], lines: true, charts: [], cut: sheet.truncated, total: [sheet.total_rows + (sheet.header?.length ? 1 : 0), cols],
  };
}

/** The number in a cell; a CSV has only its words, so those are read. */
function valueOf(c: Cell | null | undefined): number | null {
  if (typeof c?.v === 'number') return c.v;
  if (!c?.t || !c.n || c.t.length > LONGEST_NUMBER || !NUMBER.test(c.t)) return null;
  const n = Number(c.t.replace(/[^\d.]/g, ''));
  return Number.isFinite(n) ? (/^\s*[-–(]|-\d/.test(c.t) ? -n : n) / (c.t.includes('%') ? 100 : 1) : null;
}

/** What Excel says under a selection, in the money or percent its cells are in. */
export function sumOf(cells: (Cell | null | undefined)[]): { sum: string; average: string; count: number } | null {
  const have = cells.filter((c): c is Cell => !!c?.t);
  const numbers = have.map(valueOf).filter((v): v is number => v !== null);
  if (numbers.length < 2) return null;
  const texts = have.filter((c) => valueOf(c) !== null).map((c) => c.t!);
  const sign = (t: string) => /^[-–(]?\s*([^\d\s.,()–-]{1,3})/.exec(t)?.[1] ?? '';
  const money = texts.every((t) => sign(t) === sign(texts[0]!)) ? sign(texts[0]!) : '';
  const percent = texts.every((t) => t.includes('%'));
  const say = (v: number) => `${v < 0 ? '-' : ''}${money}${Math.abs(percent ? v * 100 : v).toLocaleString(undefined, { maximumFractionDigits: 2 })}${percent ? '%' : ''}`;
  const sum = numbers.reduce((a, b) => a + b, 0);
  return { sum: say(sum), average: say(sum / numbers.length), count: have.length };
}

/** A workbook as Excel shows it: column letters, its own formats, frozen headers, its charts. */
export function SheetViewer({ sheets, onRefused }: { sheets: Sheet[]; /** Runs a change and says why when it can't be made. */ onRefused?: (go: () => Promise<unknown>) => void }) {
  const s = useStyles();
  const edit = useContext(Editing);
  const [which, setWhich] = useState(0);
  // Where a selection starts and where it reaches.
  const [at, setAt] = useState<Spot | null>(null);
  const [to, setTo] = useState<Spot | null>(null);
  const [find, setFind] = useState('');
  const [hit, setHit] = useState(0);
  const paper = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLInputElement>(null);
  const sheet = sheets[Math.min(which, sheets.length - 1)]!;
  const g = useMemo(() => gridOf(sheet), [sheet]);
  const [fr, fc] = g.freeze;
  const last: Spot = [g.rows.length - 1, g.widths.length - 1];
  const gutter = Math.max(44, String(g.rows.length).length * 8 + 14);

  // Every row's height is known before it is drawn, so only those in view are.
  const { tall, top, owner } = useMemo(() => {
    const tall = g.rows.map((row, r) => {
      const set = g.heights?.[r + 1];
      if (set === 0) return 0;
      return Math.round(row.reduce((n, c, k) => {
        if (!c?.t) return n;
        const size = (c.s ?? 11) * 1.18;
        // Wrapped words need their lines, where the file didn't say how tall the row is.
        const room = Math.max(20, (g.widths[k] ?? 64) - 12);
        const lines = !set && c.w && !c.span ? c.t.split('\n').reduce((t, l) => t + Math.max(1, Math.ceil((l.length * size * 0.52) / room)), 0) : 1;
        return Math.max(n, lines * size * 1.25 + 4);
      }, set ?? 22));
    });
    const top = [0];
    for (const h of tall) top.push(top[top.length - 1]! + h);
    // A merged cell belongs to its first row: that one is drawn for as long as any of it shows.
    const owner = g.rows.map((_, r) => r);
    g.rows.forEach((row, r) => row.forEach((c) => { for (let k = 1; k < (c?.span?.[0] ?? 1); k++) if (owner[r + k] !== undefined) owner[r + k] = Math.min(owner[r + k]!, r); }));
    return { tall, top, owner };
  }, [g]);
  const [seen, setSeen] = useState<Spot>([0, 60]);
  const look = () => {
    const el = paper.current;
    if (!el) return;
    const row = (y: number) => {
      let [a, b] = [0, tall.length];
      while (a < b) {
        const m = (a + b) >> 1;
        if (top[m + 1]! <= y) a = m + 1;
        else b = m;
      }
      return a;
    };
    const a = Math.max(0, row(el.scrollTop) - SPARE);
    const b = Math.min(tall.length, row(el.scrollTop + (el.clientHeight || 1200)) + SPARE);
    setSeen((was) => (Math.abs(was[0] - a) < SPARE / 2 && Math.abs(was[1] - b) < SPARE / 2 && (b < tall.length || was[1] === b) && (a > 0 || was[0] === 0) ? was : [a, b]));
  };
  useLayoutEffect(() => {
    if (paper.current) paper.current.scrollTop = paper.current.scrollLeft = 0;
    const start: Spot | null = g.rows.length ? [0, 0] : null;
    setAt(start);
    setTo(start);
    setHit(0);
    setSeen([0, 60]);
    look();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- another sheet, not this one with a cell changed
  }, [which, edit ? null : g]);

  const needle = find.trim().toLowerCase();
  const hits = useMemo(() => {
    const out: Spot[] = [];
    if (needle) g.rows.forEach((r, i) => r.forEach((c, k) => c?.t && tall[i] && g.widths[k] && c.t.toLowerCase().includes(needle) && out.push([i, k])));
    return out;
  }, [g, needle, tall]);
  const now = hits[Math.min(hit, hits.length - 1)];

  const lefts = useMemo(() => g.widths.map((_, i) => gutter + g.widths.slice(0, i).reduce((a, b) => a + b, 0)), [g, gutter]);
  /** Bring a cell into view, clear of the frozen rows and columns lying over it. */
  const reveal = ([r, c]: Spot, middle = false) => {
    const el = paper.current;
    if (!el) return;
    if (r >= fr) {
      const under = HEAD + top[fr]!;
      const y = HEAD + top[r]!;
      if (middle && (y < el.scrollTop + under || y + tall[r]! > el.scrollTop + el.clientHeight)) el.scrollTop = y - Math.max(under, el.clientHeight * 0.4);
      else if (y < el.scrollTop + under) el.scrollTop = y - under;
      else if (y + tall[r]! > el.scrollTop + el.clientHeight) el.scrollTop = y + tall[r]! - el.clientHeight + 8;
    }
    if (c >= fc) {
      const beside = lefts[fc] ?? gutter;
      const x = lefts[c]!;
      if (x < el.scrollLeft + beside) el.scrollLeft = x - beside;
      else if (x + g.widths[c]! > el.scrollLeft + el.clientWidth) el.scrollLeft = Math.min(x - beside, x + g.widths[c]! - el.clientWidth + 8);
    }
    look();
  };
  useEffect(() => {
    if (now) reveal(now, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the match changes
  }, [now]);

  const area: [number, number, number, number] | null = at && to ? [Math.min(at[0], to[0]), Math.min(at[1], to[1]), Math.max(at[0], to[0]), Math.max(at[1], to[1])] : null;
  const within = (r: number, c: number) => !!area && r >= area[0] && r <= area[2] && c >= area[1] && c <= area[3];
  const many = !!area && (area[0] !== area[2] || area[1] !== area[3]);
  const chosen = useMemo(() => (area && many ? g.rows.slice(area[0], area[2] + 1).map((r) => r.slice(area[1], area[3] + 1)) : []), [g, at, to]); // eslint-disable-line react-hooks/exhaustive-deps
  const sums = useMemo(() => sumOf(chosen.flat()), [chosen]);
  const picked = at ? g.rows[at[0]]?.[at[1]] : null;

  const choose = (a: Spot, b: Spot = a) => {
    setAt(a);
    setTo(b);
  };
  // ── typing in a cell ─────────────────────────────────────────────────────
  /** What is being typed, and where: in the cell, or in the line above the sheet. */
  const [draft, setDraft] = useState<{ text: string; spot: Spot; bar: boolean } | null>(null);
  const draftNow = useRef(draft);
  draftNow.current = draft;
  const typedIn = (c: Cell | null | undefined) => c?.e ?? c?.t ?? '';
  const change = async (list: { r: number; c: number; text: string }[]): Promise<boolean> => {
    let ok = false;
    await new Promise<void>((done) => onRefused!(async () => {
      try {
        await edit!.setCells(sheet.name, list);
        ok = true;
      } finally {
        done();
      }
    }));
    return ok;
  };
  const begin = (spot: Spot, text: string, bar = false) => {
    if (!edit || !g.rows[spot[0]]?.[spot[1]]) return;
    setDraft({ text, spot, bar });
  };
  /** Step on at once, and keep what was typed behind that: someone filling a column types on
   *  without waiting for the totals. What can't be kept is opened again to be put right. */
  const commit = async (by?: Spot): Promise<boolean> => {
    const d = draftNow.current;
    if (!d) return true;
    draftNow.current = null;
    setDraft(null);
    const [r, c] = d.spot;
    if (by) {
      const next: Spot = [Math.max(0, Math.min(last[0], r + by[0])), Math.max(0, Math.min(last[1], c + by[1]))];
      choose(next);
      reveal(next);
      paper.current?.focus({ preventScroll: true });
    }
    if (d.text === typedIn(g.rows[r]?.[c]) || (await change([{ r: r + 1, c: c + 1, text: d.text }]))) return true;
    choose(d.spot);
    setDraft(d);
    return false;
  };
  useEffect(() => {
    if (!edit) return undefined;
    edit.settle = () => commit();
    return () => { edit.settle = null; };
  });
  const clear = () => {
    if (!area) return;
    const list: { r: number; c: number; text: string }[] = [];
    for (let r = area[0]; r <= area[2]; r++) for (let c = area[1]; c <= area[3]; c++) if (typedIn(g.rows[r]?.[c])) list.push({ r: r + 1, c: c + 1, text: '' });
    if (list.length) void change(list);
  };
  const typing = (e: React.KeyboardEvent<HTMLInputElement>) => {
    e.stopPropagation();
    if (e.nativeEvent.isComposing) return;
    const step = e.key === 'Enter' ? [e.shiftKey ? -1 : 1, 0] : e.key === 'Tab' ? [0, e.shiftKey ? -1 : 1] : null;
    if (step) void commit(step as Spot);
    else if (e.key === 'Escape') {
      draftNow.current = null;
      setDraft(null);
      paper.current?.focus({ preventScroll: true });
    } else {
      // Ctrl+S is the editor's.
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') void commit().then((ok) => ok && e.target instanceof HTMLElement && e.currentTarget?.blur());
      return;
    }
    e.preventDefault();
  };
  const left = () => void commit();
  /** Writing a formula, a click on a cell puts its name in. */
  const points = (d: typeof draft) => !!d && d.text.startsWith('=') && /[=(,;+\-*/^&<>:]\s*$/.test(d.text);
  const byMouse = useRef(false);
  const press = (e: React.PointerEvent, spot: Spot) => {
    // A finger that lands on a cell may only be scrolling: it chooses when it lifts (onClick).
    byMouse.current = e.pointerType === 'mouse';
    if (e.button === 0 && draft && points(draft)) {
      e.preventDefault();
      setDraft({ ...draft, text: `${draft.text}${letter(spot[1] + 1)}${spot[0] + 1}` });
      return;
    }
    if (e.button !== 0 || !byMouse.current) return;
    if (e.shiftKey && at) setTo(spot);
    else choose(spot);
  };
  const keys = (e: React.KeyboardEvent) => {
    const by = ({ ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1], PageDown: [20, 0], PageUp: [-20, 0] } as Record<string, Spot>)[e.key];
    const ctrl = e.ctrlKey || e.metaKey;
    if (ctrl && e.key.toLowerCase() === 'a') choose([0, 0], last);
    else if (by && at && to) {
      // Past rows and columns the author hid, and all the way with Ctrl.
      let [r, c] = e.shiftKey ? to : at;
      do {
        r = ctrl && by[0] ? (by[0] < 0 ? 0 : last[0]) : r + by[0];
        c = ctrl && by[1] ? (by[1] < 0 ? 0 : last[1]) : c + by[1];
      } while (!ctrl && r >= 0 && r <= last[0] && c >= 0 && c <= last[1] && (!tall[r] || !g.widths[c]));
      const next: Spot = [Math.max(0, Math.min(last[0], r)), Math.max(0, Math.min(last[1], c))];
      if (e.shiftKey) setTo(next);
      else choose(next);
      reveal(next);
    } else if (e.key === 'Escape' && many) choose(at!);
    else if (edit && at && (e.key === 'Enter' || e.key === 'F2')) begin(at, typedIn(g.rows[at[0]]?.[at[1]]));
    else if (edit && (e.key === 'Delete' || e.key === 'Backspace')) clear();
    else if (edit && at && e.key.length === 1 && !ctrl && !e.altKey) begin(at, e.key);
    else return;
    e.preventDefault();
    e.stopPropagation();
  };

  const first = Math.min(seen[0], ...owner.slice(seen[0], seen[0] + 1));
  const from = Math.max(fr, first);
  const until = Math.max(from, Math.min(g.rows.length, seen[1]));
  const line = (r: number) => {
    const row = g.rows[r]!;
    if (!tall[r]) return null;
    return (
      <tr key={r} style={{ height: tall[r] }}>
        <th scope="row" className={mergeClasses(s.edge, !!area && r >= area[0] && r <= area[2] && s.edgeOn)} style={{ left: 0, top: r < fr ? HEAD + top[r]! : undefined, zIndex: r < fr ? 4 : 2 }} onClick={() => choose([r, 0], [r, last[1]])}>{r + 1}</th>
        {row.map((c, k) => {
          if (!c || !g.widths[k]) return null;
          // Words run on over an empty neighbour, as they do in Excel.
          const spill = !!c.t && !c.n && !c.w && !c.span && !row[k + 1]?.t;
          const held = r < fr || k < fc;
          const look: CSSProperties = {
            textAlign: (c.a as CSSProperties['textAlign']) ?? (c.n ? 'right' : 'left'), fontWeight: c.b ? 600 : undefined, fontStyle: c.i ? 'italic' : undefined, textDecoration: c.x ? 'line-through' : undefined,
            fontSize: c.s ? `${c.s * 1.18}px` : undefined, color: c.c, backgroundColor: c.bg, whiteSpace: c.w ? 'normal' : undefined,
            overflow: spill ? 'visible' : undefined, zIndex: held ? 1 + Number(r < fr) + Number(k < fc) : spill ? 1 : undefined,
            position: held ? 'sticky' : undefined, top: r < fr ? HEAD + top[r]! : undefined, left: k < fc ? lefts[k] : undefined,
            borderTop: c.top ? '2px solid #9aa1aa' : undefined, fontVariantNumeric: c.n ? 'tabular-nums' : undefined,
          };
          const is = !!needle && !!c.t?.toLowerCase().includes(needle);
          return (
            <td
              key={k}
              data-at={`${r}-${k}`}
              rowSpan={c.span?.[0]}
              colSpan={c.span?.[1]}
              title={c.t && !spill && !c.w && c.t.length * 7.4 > (g.widths[k] ?? 0) ? c.t : undefined}
              className={mergeClasses(
                s.td, g.lines ? s.lines : undefined, !!c.u && s.rule, r === fr - 1 && s.foot, k === fc - 1 && s.side,
                is && s.hit, is && now?.[0] === r && now[1] === k && s.hitOn, many && within(r, k) && s.in, at?.[0] === r && at[1] === k && s.on,
              )}
              style={look}
              onPointerDown={(e) => press(e, [r, k])}
              onDoubleClick={() => begin([r, k], typedIn(c))}
              onClick={(e) => { if ((byMouse.current && e.detail) || points(draft)) return; if (e.shiftKey && at) setTo([r, k]); else choose([r, k]); }}
              onPointerEnter={(e) => e.buttons === 1 && e.pointerType === 'mouse' && at && setTo([r, k])}
            >
              {draft && !draft.bar && draft.spot[0] === r && draft.spot[1] === k ? (
                <input
                  autoFocus
                  aria-label={`${letter(k + 1)}${r + 1}`}
                  className={s.type}
                  style={{ textAlign: look.textAlign }}
                  value={draft.text}
                  onChange={(e) => setDraft({ ...draft, text: e.target.value })}
                  onKeyDown={typing}
                  onPointerDown={(e) => e.stopPropagation()}
                  onDoubleClick={(e) => e.stopPropagation()}
                  onCopy={(e) => e.stopPropagation()}
                  onCut={(e) => e.stopPropagation()}
                  onPaste={(e) => e.stopPropagation()}
                  onBlur={left}
                />
              ) : c.t}
            </td>
          );
        })}
      </tr>
    );
  };
  const gap = (h: number, key: string) => h > 0 && <tr key={key} aria-hidden="true" style={{ height: h }}><td colSpan={g.widths.length + 1} style={{ padding: 0, border: 0 }} /></tr>;

  return (
    <div className={s.root} onKeyDown={(e) => findKey(e, box)}>
      {sheets.length > 1 && (
        <TabList size="small" className={s.tabs} selectedValue={which} onTabSelect={(_, d) => setWhich(d.value as number)} aria-label="Sheets">
          {sheets.map((x, i) => (
            <Tab key={`${x.name}-${i}`} value={i}>
              {x.grid?.tab && <span aria-hidden="true" className={s.dot} style={{ backgroundColor: x.grid.tab }} />}
              {x.name}
            </Tab>
          ))}
        </TabList>
      )}
      <div className={s.bar}>
        <Caption1 className={mergeClasses(s.cell, !!edit && s.wide)} aria-live={edit ? undefined : 'polite'}>
          <span className={s.where}>{at ? `${letter(at[1] + 1)}${at[0] + 1}${many && area ? `:${letter(area[3] + 1)}${area[2] + 1}` : ''}` : ''}</span>
          {edit ? (
            <input
              className={s.formula}
              aria-label="What is in this cell"
              placeholder={at ? 'Type here, or = for a formula' : ''}
              disabled={!at}
              value={draft?.text ?? typedIn(picked)}
              onFocus={() => at && !draft && begin(at, typedIn(picked), true)}
              onChange={(e) => at && setDraft({ spot: draft?.spot ?? at, bar: true, text: e.target.value })}
              onKeyDown={typing}
              onBlur={left}
            />
          ) : <span className={s.said} title={picked?.f ?? picked?.t}>{at ? picked?.f ?? picked?.t ?? '' : ''}</span>}
        </Caption1>
        <FindBox label="Find in this sheet" value={find} onChange={(v) => { setFind(v); setHit(0); }} count={hits.length} at={Math.min(hit, hits.length - 1)} onStep={(by) => setHit((n) => (n + by + hits.length) % hits.length)} inputRef={box} />
      </div>
      <div
        ref={paper}
        className={s.paper}
        tabIndex={0}
        role="region"
        aria-label={`Sheet ${sheet.name}`}
        onScroll={look}
        onKeyDown={keys}
        onCopy={(e) => {
          if (!area) return;
          const cells = g.rows.slice(area[0], area[2] + 1).map((r) => r.slice(area[1], area[3] + 1).map((c) => (c?.t ?? '').replace(/[\t\n]+/g, ' ')).join('\t'));
          e.clipboardData.setData('text/plain', cells.join('\n'));
          e.preventDefault();
        }}
        onCut={edit ? (e) => {
          if (!area) return;
          e.clipboardData.setData('text/plain', g.rows.slice(area[0], area[2] + 1).map((r) => r.slice(area[1], area[3] + 1).map((c) => (c?.t ?? '').replace(/[\t\n]+/g, ' ')).join('\t')).join('\n'));
          e.preventDefault();
          clear();
        } : undefined}
        onPaste={edit ? (e) => {
          if (!area) return;
          e.preventDefault();
          const rows = e.clipboardData.getData('text/plain').replace(/\r\n?/g, '\n').replace(/\n$/, '').split('\n').map((l) => l.split('\t'));
          const list: { r: number; c: number; text: string }[] = [];
          // One value over many cells fills them all.
          if (rows.length === 1 && rows[0]!.length === 1) for (let r = area[0]; r <= area[2]; r++) for (let c = area[1]; c <= area[3]; c++) list.push({ r: r + 1, c: c + 1, text: rows[0]![0]! });
          else rows.forEach((row, i) => row.forEach((text, k) => list.push({ r: area[0] + i + 1, c: area[1] + k + 1, text })));
          void change(list.filter((x) => g.rows[x.r - 1]?.[x.c - 1] !== null));
        } : undefined}
      >
        <table className={s.table} style={{ width: gutter + g.widths.reduce((a, b) => a + b, 0) }}>
          <colgroup>
            <col style={{ width: gutter }} />
            {g.widths.map((w, i) => (w ? <col key={i} style={{ width: w }} /> : null))}
          </colgroup>
          <thead>
            <tr style={{ height: HEAD }}>
              <th className={s.edge} style={{ top: 0, left: 0, zIndex: 5 }} aria-hidden="true" onClick={() => choose([0, 0], last)} />
              {g.widths.map((w, c) => (w ? (
                <th key={c} scope="col" className={mergeClasses(s.edge, !!area && c >= area[1] && c <= area[3] && s.edgeOn)} style={{ top: 0, left: c < fc ? lefts[c] : undefined, zIndex: c < fc ? 5 : 3 }} onClick={() => choose([0, c], [last[0], c])}>{letter(c + 1)}</th>
              ) : null))}
            </tr>
          </thead>
          <tbody>
            {g.rows.slice(0, fr).map((_, r) => line(r))}
            {gap(top[from]! - top[Math.min(fr, g.rows.length)]!, 'above')}
            {g.rows.slice(from, until).map((_, i) => line(from + i))}
            {gap(top[g.rows.length]! - top[until]!, 'below')}
          </tbody>
        </table>
        {g.rows.length === 0 && <Caption1 style={{ display: 'block', padding: 16 }}>This sheet is empty.</Caption1>}
      </div>
      {(sums || g.cut) && (
        <div className={s.foot2}>
          {g.cut && <Caption1>Showing {g.rows.length.toLocaleString()} of {g.total[0].toLocaleString()} rows{g.total[1] > g.widths.length ? ` and ${g.widths.length} of ${g.total[1]} columns` : ''}. Download the file to see them all.</Caption1>}
          {sums && <Caption1 className={s.sums} role="status"><span>Sum {sums.sum}</span><span>Average {sums.average}</span><span>Count {sums.count.toLocaleString()}</span></Caption1>}
        </div>
      )}
      {g.charts.length > 0 && (
        <div className={s.charts} role="group" aria-label="Charts in this sheet">
          {g.charts.map((c, i) => <div key={i} className={s.chart}><ChartView chart={c} ink="#1b1f24" w={520} h={270} /></div>)}
        </div>
      )}
    </div>
  );
}
