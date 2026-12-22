/* A spreadsheet you work in. lib/sheetDoc.ts says what a cell comes to and how a sheet changes;
 * this draws the part in view, and turns keys and drags into those changes. */
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createPortal, flushSync } from 'react-dom';
import {
  Button, Caption1, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Field, Input, Menu, MenuDivider, MenuItem, MenuItemRadio, MenuList, MenuPopover, MenuTrigger,
  Popover, PopoverSurface, PopoverTrigger, Textarea, ToggleButton, Tooltip, makeStyles, mergeClasses, tokens,
} from '@fluentui/react-components';
import {
  PnxAdd, PnxAlignCenter, PnxAlignLeft, PnxAlignRight, PnxBold, PnxCalendar, PnxChart, PnxCheck, PnxCheckbox, PnxComment, PnxChevronDown, PnxDelete, PnxDismiss, PnxDropdown, PnxFill, PnxItalic, PnxList,
  PnxMore, PnxPerson, PnxRedo, PnxStrike, PnxTable, PnxTextFont, PnxUnderline, PnxUndo,
} from '@primnox/ui';
import { letters } from '../../web/office/sheet';
import {
  SHEET, addSheet, areaName, asText, at, chartData, fill, inkOn, moved, readArea, readSheet, renameSheet, setBorders, setCells, setLook, shift, size, sortRows, widthFor, worker, writeSheet,
  type Area, type CellLook, type SheetCell, type SheetChart, type SheetPage,
} from '../../lib/sheetDoc';
import { ChartView } from '../viewer/ChartView';
import { Dialog } from '../Dialog';
import { keyHint } from '../shortcuts';
import { LiveProblem, SavedNote } from './DocEditor';
import { useLive } from './useLive';
import { useSteps } from './useSteps';
import type { Marks } from './useWorkFile';
import './sheet.css';
import { isComposing } from '../../lib/keys';

const ROW = SHEET.row;
const HEAD = SHEET.head;
const NUMS = 46;
const WIDE = SHEET.wide;
export const INKS = ['#5b9bf0', '#e8804d', '#43a860', '#8e95e1', '#d6a92f', '#e5646a', '#3fa9a5', '#e070a8', '#8a93a6'];
const FILLS = ['#f6c9cb', '#f8d6c2', '#f5e6b0', '#c5e8cf', '#c2e6e4', '#cde0fb', '#d9dbf7', '#f6cfe2', '#d9dce3'];
const FORMATS: { label: string; f?: string; eg: string }[] = [
  { label: 'Automatic', eg: '' }, { label: 'Plain text', f: '@', eg: '0012' }, { label: 'Number', f: '#,##0.00', eg: '1,200.00' }, { label: 'Percent', f: '0.0%', eg: '12.5%' },
  { label: 'Rupees', f: '"₹"#,##0.00', eg: '₹1,200.00' }, { label: 'Dollars', f: '"$"#,##0.00', eg: '$1,200.00' }, { label: 'Euros', f: '"€"#,##0.00', eg: '€1,200.00' },
  { label: 'Date', f: 'd mmm yyyy', eg: '3 Apr 2026' }, { label: 'Time', f: 'h:mm', eg: '14:30' },
];
const CHARTS: { kind: SheetChart['kind']; label: string }[] = [{ kind: 'column', label: 'Columns' }, { kind: 'bar', label: 'Bars' }, { kind: 'line', label: 'Line' }, { kind: 'area', label: 'Area' }, { kind: 'pie', label: 'Pie' }];
const EMPTY: SheetCell = { t: undefined, s: undefined, k: undefined, o: undefined };

const useStyles = makeStyles({
  root: { flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' },
  line: { flex: 'none', display: 'flex', alignItems: 'center', height: '36px', borderTop: `1px solid ${tokens.colorNeutralStroke2}`, borderBottom: `1px solid ${tokens.colorNeutralStroke2}` },
  name: { width: '84px', height: '100%', border: 'none', outlineStyle: 'none', padding: '0 12px', backgroundColor: 'transparent', color: tokens.colorNeutralForeground2, font: 'inherit', boxSizing: 'border-box' },
  fx: { padding: '0 10px', color: tokens.colorNeutralForeground3, fontStyle: 'italic', borderLeft: `1px solid ${tokens.colorNeutralStroke2}` },
  words: { flex: 1, minWidth: 0, height: '100%', border: 'none', outlineStyle: 'none', padding: '0 8px 0 0', backgroundColor: 'transparent', color: 'inherit', font: 'inherit', '::placeholder': { color: tokens.colorNeutralForeground4 }, '@media (pointer: coarse)': { fontSize: '16px' } },
  foot: { flex: 'none', display: 'flex', alignItems: 'center', height: '38px', borderTop: `1px solid ${tokens.colorNeutralStroke2}`, paddingInline: '6px', gap: '2px' },
  tabs: { display: 'flex', alignItems: 'center', height: '100%', minWidth: 0, overflowX: 'auto', scrollbarWidth: 'none' },
  tab: { height: '100%', borderRadius: 0, fontWeight: 400, whiteSpace: 'nowrap', minWidth: 0 },
  tabOn: { fontWeight: tokens.fontWeightSemibold, backgroundColor: 'color-mix(in srgb, currentColor 8%, transparent)' },
  sum: { marginInlineStart: 'auto', paddingInline: '8px', color: tokens.colorNeutralForeground3, whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums' },
  swatches: { display: 'grid', gridTemplateColumns: 'repeat(5, 28px)', gap: '6px' },
  swatch: { width: '28px', height: '28px', borderRadius: '8px', border: `1px solid ${tokens.colorNeutralStroke1}`, cursor: 'pointer', padding: 0, color: tokens.colorNeutralForeground2, backgroundColor: 'transparent', ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '2px' } },
});

type Sel = { r: number; c: number; r2: number; c2: number };
const areaOf = (s: Sel): Area => ({ r1: Math.min(s.r, s.r2), r2: Math.max(s.r, s.r2), c1: Math.min(s.c, s.c2), c2: Math.max(s.c, s.c2) });
/** Follows the pointer until it is let go. */
function follow(move: (e: PointerEvent) => void, done?: () => void) {
  const end = () => {
    window.removeEventListener('pointermove', move);
    window.removeEventListener('pointerup', end);
    window.removeEventListener('pointercancel', end);
    done?.();
  };
  window.addEventListener('pointermove', move);
  window.addEventListener('pointerup', end);
  window.addEventListener('pointercancel', end);
}

export function SheetEditor({ id, title, content, version, newest, bar, note, problems, onSaved, noted, onPicked, onRemark, show }: Marks & {
  id: string;
  title: string;
  content: string;
  version: number;
  newest: () => Promise<{ version: number; content: string }>;
  bar: HTMLElement | null;
  note: HTMLElement | null;
  problems: HTMLElement | null;
  onSaved: (version: number, content: string) => void;
}) {
  const s = useStyles();
  const touch = useRef(() => {});
  const [first] = useState(() => readSheet(content));
  const steps = useSteps(first, useCallback(() => touch.current(), []));
  const file = steps.now;
  const live = useLive({ id, content, version, read: () => writeSheet(steps.ref.current), onSaved });
  touch.current = live.touch;
  useEffect(() => {
    if (!live.isNews(version, content)) return;
    if (live.busy()) {
      live.setMoved();
      return;
    }
    live.follow(version, content);
    steps.reset(readSheet(content));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version, content]);
  const settleIt = async (mine: boolean) => {
    const n = await newest();
    live.follow(n.version, n.content, mine);
    if (mine) return;
    steps.reset(readSheet(n.content));
    onSaved(n.version, n.content);
  };

  const [tab, setTab] = useState(0);
  const n = Math.min(tab, file.sheets.length - 1);
  const page = file.sheets[n]!;
  const setPage = (go: (p: SheetPage) => SheetPage, tag = '') => steps.set((f) => ({ ...f, sheets: f.sheets.map((p, i) => (i === n ? go(p) : p)) }), tag);
  const work = useMemo(() => worker(file), [file]);
  const [sel, setSel] = useState<Sel>({ r: 1, c: 1, r2: 1, c2: 1 });
  const [edit, setEdit] = useState<{ text: string; all: boolean; inBar?: boolean } | null>(null);
  const [copied, setCopied] = useState<{ n: number; a: Area; cut: boolean; text: string } | null>(null);
  const [menu, setMenu] = useState<{ x: number; y: number; pick?: boolean } | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);
  const [naming, setNaming] = useState<string | null>(null);
  const [choices, setChoices] = useState<string | null>(null);
  const [colouring, setColouring] = useState<string | null>(null);
  const [goTo, setGoTo] = useState<string | null>(null);
  const area = areaOf(sel);
  const single = area.r1 === area.r2 && area.c1 === area.c2;
  const cell = page.cells[at(sel.r, sel.c)];
  const grid = useRef<HTMLDivElement>(null);
  const said = useMemo(() => new Set((noted ?? []).flatMap((r) => (r.place?.k === 'cells' && !r.done && r.place.sheet === page.name ? [r.place.ref.split(':')[0]!] : []))), [noted, page.name]);
  // The cell it opens on was chosen by nobody.
  const opening = useRef(sel);
  const told = useRef(onPicked);
  told.current = onPicked;
  const where = areaName(area);
  useEffect(() => {
    if (opening.current === sel && !tab) return;
    told.current?.({ label: where, what: `${single ? 'cell' : 'cells'} ${where} of the sheet "${page.name}"`, place: { k: 'cells', sheet: page.name, ref: where } });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- when another place is chosen, not when a cell changes
  }, [where, page.name]);
  useEffect(() => () => told.current?.(null), []);
  const box = useRef<HTMLInputElement>(null);
  const [view, setView] = useState({ x: 0, y: 0, w: 600, h: 600 });

  // ── where things are ─────────────────────────────────────────────────────
  const lefts = useMemo(() => {
    const out = [0, 0];
    for (let c = 1; c <= page.cols; c++) out[c + 1] = out[c]! + (page.w?.[c] ?? WIDE);
    return out;
  }, [page.cols, page.w]);
  const widthOf = (c: number) => lefts[c + 1]! - lefts[c]!;
  const look = useCallback(() => {
    const g = grid.current;
    if (g) setView({ x: g.scrollLeft, y: g.scrollTop, w: g.clientWidth || 600, h: g.clientHeight || 600 });
  }, []);
  useLayoutEffect(() => {
    look();
    const o = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(look);
    if (grid.current) o?.observe(grid.current);
    return () => o?.disconnect();
  }, [look]);
  const frozen = page.freeze ?? 0;
  const top = HEAD + frozen * ROW;
  const rowA = Math.max(frozen + 1, Math.floor(view.y / ROW) + frozen - 3);
  const rowB = Math.min(page.rows, Math.ceil((view.y + view.h) / ROW) + 4);
  let colA = 1;
  while (colA < page.cols && lefts[colA + 1]! < view.x - 60) colA++;
  let colB = colA;
  while (colB < page.cols && lefts[colB]! < view.x + view.w + 60) colB++;
  const yOf = (r: number) => HEAD + (r - 1) * ROW;
  const full = lefts[page.cols + 1]! + NUMS;
  const spot = (e: { clientX: number; clientY: number }): [number, number] => {
    const g = grid.current!;
    const b = g.getBoundingClientRect();
    const y = e.clientY - b.top;
    const x = e.clientX - b.left + g.scrollLeft - NUMS;
    const r = Math.ceil(((y < top ? y : y + g.scrollTop) - HEAD) / ROW);
    let c = 1;
    while (c < page.cols && lefts[c + 1]! <= x) c++;
    return [Math.max(1, Math.min(page.rows, r)), c];
  };
  const reveal = (r: number, c: number) => {
    const g = grid.current;
    if (!g) return;
    const y = yOf(r);
    if (r > frozen) {
      if (y < g.scrollTop + top) g.scrollTop = y - top;
      // The tools float over the foot of the grid.
      else if (y + ROW > g.scrollTop + g.clientHeight - 60) g.scrollTop = y + ROW - g.clientHeight + 60;
    }
    const x = lefts[c] ?? 0;
    if (x < g.scrollLeft) g.scrollLeft = x;
    else if (x + widthOf(c) + NUMS > g.scrollLeft + g.clientWidth) g.scrollLeft = x + widthOf(c) + NUMS - g.clientWidth + 8;
  };
  const pick = (r: number, c: number, more = false) => {
    const y = Math.max(1, Math.min(page.rows, r));
    const x = Math.max(1, Math.min(page.cols, c));
    setSel((was) => (more ? { ...was, r2: y, c2: x } : { r: y, c: x, r2: y, c2: x }));
    setChosen(null);
    reveal(y, x);
  };
  const back = () => grid.current?.focus({ preventScroll: true });
  useEffect(() => {
    const p = show?.place;
    const a = p?.k === 'cells' ? readArea(p.ref) : null;
    const i = p?.k === 'cells' ? file.sheets.findIndex((x) => x.name === p.sheet) : -1;
    if (!a || i < 0) return;
    setTab(i);
    setSel({ r: a.r1, c: a.c1, r2: a.r2, c2: a.c2 });
    reveal(a.r1, a.c1);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once for each time it is asked for
  }, [show?.n]);
  // Something done from the tools: the keys go back to the sheet, or Ctrl+Z would be said to a button.
  const opened = useRef(file);
  useEffect(() => {
    if (opened.current === file) return undefined;
    opened.current = file;
    const t = window.setTimeout(() => {
      if (document.activeElement?.closest('[aria-label="Artifact tools"],[role="menu"]') || document.activeElement === document.body) back();
    }, 80);
    return () => window.clearTimeout(t);
  }, [file]);

  // ── typing ───────────────────────────────────────────────────────────────
  const start = (text: string | null) => {
    if (cell?.k === 'check') return;
    point.current = null;
    setEdit({ text: text ?? cell?.t ?? '', all: text === null });
    reveal(sel.r, sel.c);
  };
  useLayoutEffect(() => {
    const b = box.current;
    if (!edit || edit.inBar || !b || document.activeElement === b) return;
    b.focus({ preventScroll: true });
    b.setSelectionRange(b.value.length, b.value.length);
  }, [edit]);
  /** In a formula, a click on a cell writes its name: what was there before it. */
  const point = useRef<string | null>(null);
  const pointing = !!edit?.text.startsWith('=') && (point.current !== null || /[=(,+\-*/^&<>:]\s*$/.test(edit.text));
  const commit = (dr = 0, dc = 0) => {
    if (edit) {
      let { text } = edit;
      if (text.startsWith('=')) {
        text = text.replace(/("[^"]*")|[a-z]+(?=[\d(:])/g, (m, str) => (str ? m : m.toUpperCase()));
        // An unclosed bracket at the end is what everyone means to close.
        const bare = text.replace(/"[^"]*"/g, '');
        text += ')'.repeat(Math.max(0, bare.split('(').length - bare.split(')').length));
      }
      if (text !== (cell?.t ?? '')) {
        // ₹800 changed to 1000 is still money, as it is in Excel.
        const was = work.format(page.name, sel.r, sel.c);
        const keep = was && !cell?.s?.f && cell?.t && !cell.t.startsWith('=') && /^-?\d+(\.\d+)?$/.test(text.trim());
        steps.set((f) => setCells(f, n, [{ r: sel.r, c: sel.c, text, ...(keep ? { cell: { s: { ...cell.s, f: was } } } : {}) }]));
      }
      point.current = null;
      setEdit(null);
    }
    if (dr || dc) pick(sel.r + dr, sel.c + dc);
    back();
  };

  const inArea = () => Object.keys(page.cells).map((k) => readArea(k)!).filter((a) => a.r1 >= area.r1 && a.r1 <= area.r2 && a.c1 >= area.c1 && a.c1 <= area.c2);
  const clear = () => {
    const out = inArea().map((a) => ({ r: a.r1, c: a.c1, text: page.cells[at(a.r1, a.c1)]?.k === 'check' ? 'FALSE' : '' }));
    if (out.length) steps.set((f) => setCells(f, n, out));
  };
  /** A whole column is styled as far as there is anything in it, and a little further. */
  const reach = (): Area => ({ ...area, r2: area.r1 === 1 && area.r2 === page.rows ? Math.max(40, size(page)[0] + 5) : area.r2 });
  const styled = (l: Partial<CellLook>) => steps.set((f) => setLook(f, n, reach(), l));
  const flip = (k: 'b' | 'i' | 'u' | 'x') => styled({ [k]: cell?.s?.[k] ? undefined : 1 });
  const tickAll = () => {
    const text = cell?.t === 'TRUE' ? 'FALSE' : 'TRUE';
    steps.set((f) => setCells(f, n, inArea().filter((a) => page.cells[at(a.r1, a.c1)]?.k === 'check').map((a) => ({ r: a.r1, c: a.c1, text }))));
  };
  const make = (k: SheetCell['k'], o?: string[]) => steps.set((f) => {
    const a = reach();
    const off = cell?.k === k && !o;
    const out: Parameters<typeof setCells>[2] = [];
    for (let r = a.r1; r <= a.r2; r++) for (let c = a.c1; c <= a.c2; c++) {
      const was = f.sheets[n]!.cells[at(r, c)];
      out.push({
        r, c, cell: off ? { k: undefined, o: undefined }
          : { k, o, ...(k === 'check' ? { t: /^true$/i.test(was?.t ?? '') ? 'TRUE' : 'FALSE' } : {}), ...(k === 'date' ? { s: { ...was?.s, f: 'd mmm yyyy' } } : {}) },
      });
    }
    return setCells(f, n, out);
  });
  /** To the edge of what is filled in, as Ctrl+arrow goes. */
  const edge = (r: number, c: number, dr: number, dc: number): [number, number] => {
    const has = (y: number, x: number) => !!page.cells[at(y, x)]?.t;
    const inside = (y: number, x: number) => y >= 1 && x >= 1 && y <= page.rows && x <= page.cols;
    const run = has(r, c) && inside(r + dr, c + dc) && has(r + dr, c + dc);
    let [y, x] = [r + dr, c + dc];
    while (inside(y + dr, x + dc) && (run ? has(y + dr, x + dc) : !has(y, x))) [y, x] = [y + dr, x + dc];
    return [y, x];
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.target !== grid.current) return;
    // Hindi, Chinese, an accent: the letter is still being made, so the cell's box opens in time to take it.
    if (e.key === 'Process' || e.key === 'Dead' || e.nativeEvent.isComposing) {
      flushSync(() => start(''));
      return;
    }
    const ctrl = e.ctrlKey || e.metaKey;
    const k = e.key;
    const stop = () => { e.preventDefault(); e.stopPropagation(); };
    const move = ({ ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] } as Record<string, [number, number]>)[k];
    if (move) {
      stop();
      const [r, c] = e.shiftKey ? [sel.r2, sel.c2] : [sel.r, sel.c];
      const [y, x] = ctrl ? edge(r, c, ...move) : [r + move[0], c + move[1]];
      pick(y, x, e.shiftKey);
      return;
    }
    if (ctrl && !e.altKey) {
      const end = size(page).map((x) => Math.max(1, x)) as [number, number];
      const go: Record<string, () => void> = {
        z: () => (e.shiftKey ? steps.redo() : steps.undo()), y: steps.redo, b: () => flip('b'), i: () => flip('i'), u: () => flip('u'), s: () => void live.save(),
        a: () => setSel({ r: 1, c: 1, r2: end[0], c2: end[1] }), d: () => steps.set((f) => fill(f, n, { ...area, r2: area.r1 }, area)),
        home: () => pick(1, 1), end: () => pick(...end),
      };
      const act = go[k.toLowerCase()];
      if (act) { stop(); act(); }
      return;
    }
    if (e.altKey) return;
    if (k === 'Enter' || k === 'F2') {
      stop();
      if (cell?.k === 'check') tickAll();
      else if (cell?.k === 'list') setMenu({ x: 0, y: 0, pick: true });
      else if (e.shiftKey) pick(sel.r - 1, sel.c);
      else start(null);
    } else if (k === 'Tab') {
      // Tab walks the sheet, and leaves it from its first cell going back.
      if (e.shiftKey && sel.c === 1) return;
      stop();
      pick(sel.r, sel.c + (e.shiftKey ? -1 : 1));
    } else if (k === 'Delete' || k === 'Backspace') {
      stop();
      if (chosen) setChart(chosen, null);
      else clear();
    } else if (k === 'Home') {
      stop();
      pick(sel.r, 1, e.shiftKey);
    } else if (k === 'PageDown' || k === 'PageUp') {
      stop();
      pick(sel.r2 + (k === 'PageDown' ? 1 : -1) * Math.max(5, Math.floor(view.h / ROW) - 3), sel.c, e.shiftKey);
    } else if (k === 'Escape' && (copied || chosen)) {
      stop();
      setCopied(null);
      setChosen(null);
    } else if (k === ' ' && cell?.k === 'check') {
      stop();
      tickAll();
    } else if (k.length === 1) {
      stop();
      start(k);
    }
  };
  const onEditKey = (e: React.KeyboardEvent) => {
    if (e.nativeEvent.isComposing) return;
    const stop = () => { e.preventDefault(); e.stopPropagation(); };
    if (e.key === 'Enter' && !isComposing(e)) { stop(); commit(e.shiftKey ? -1 : 1, 0); }
    else if (e.key === 'Tab') { stop(); commit(0, e.shiftKey ? -1 : 1); }
    else if (e.key === 'Escape') { stop(); point.current = null; setEdit(null); back(); }
    // Typing over a cell, an arrow goes on to the next one; changing what is there, it moves in the words.
    else if (edit && !edit.all && !edit.text.startsWith('=') && /^Arrow/.test(e.key)) {
      stop();
      commit(e.key === 'ArrowDown' ? 1 : e.key === 'ArrowUp' ? -1 : 0, e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0);
    }
  };

  // ── pointer ──────────────────────────────────────────────────────────────
  const onDown = (e: React.PointerEvent) => {
    const t = e.target as HTMLElement;
    if (e.button || t.closest('.pnx-sheet-in,.pnx-sheet-chart,.h,b')) return;
    const [r, c] = spot(e);
    if (edit && pointing) {
      e.preventDefault();
      const before = point.current ?? edit.text;
      point.current = before;
      const write = (y: number, x: number) => setEdit((was) => was && { ...was, text: before + areaName(areaOf({ r, c, r2: y, c2: x })) });
      write(r, c);
      follow((m) => write(...spot(m)));
      return;
    }
    if (edit) commit();
    e.preventDefault();
    back();
    const again = single && sel.r === r && sel.c === c;
    const its = page.cells[at(r, c)];
    pick(r, c, e.shiftKey);
    if (its?.k === 'check' && t.closest('.tick')) {
      steps.set((f) => setCells(f, n, [{ r, c, text: its.t === 'TRUE' ? 'FALSE' : 'TRUE' }]));
      return;
    }
    if (its?.k === 'list' && t.closest('.pill')) {
      setMenu({ x: 0, y: 0, pick: true });
      return;
    }
    // With a finger, the sheet scrolls; a second tap on a cell types in it.
    if (e.pointerType === 'touch') {
      if (again) start(null);
      return;
    }
    follow((m) => { const [y, x] = spot(m); setSel((was) => (was.r2 === y && was.c2 === x ? was : { ...was, r2: y, c2: x })); });
  };
  const onFill = (e: React.PointerEvent) => {
    e.preventDefault();
    e.stopPropagation();
    const from = area;
    let to = from;
    follow((m) => {
      const [r, c] = spot(m);
      const [d, u, x, l] = [r - from.r2, from.r1 - r, c - from.c2, from.c1 - c];
      const most = Math.max(d, u, x, l);
      to = most <= 0 ? from : most === d ? { ...from, r2: r } : most === x ? { ...from, c2: c } : most === u ? { ...from, r1: r } : { ...from, c1: c };
      setSel({ r: to.r1, c: to.c1, r2: to.r2, c2: to.c2 });
    }, () => { if (to !== from) steps.set((f) => fill(f, n, from, to)); });
  };
  const setWidth = (c: number, w: number) => setPage((p) => ({ ...p, w: { ...p.w, [c]: Math.round(Math.max(36, Math.min(700, w))) } }), `w${c}`);
  const onSize = (e: React.PointerEvent, c: number) => {
    e.preventDefault();
    e.stopPropagation();
    const [x, w] = [e.clientX, widthOf(c)];
    follow((m) => setWidth(c, w + m.clientX - x));
  };
  const snug = (c: number) => {
    const g = document.createElement('canvas').getContext('2d');
    if (!g || !grid.current) return;
    g.font = getComputedStyle(grid.current).font;
    let w = 40;
    for (let r = 1; r <= size(page)[0]; r++) w = Math.max(w, g.measureText(work.show(page.name, r, c).text).width * 1.06 + 20);
    setWidth(c, w);
  };

  // ── copy and paste ───────────────────────────────────────────────────────
  const onCopy = (e: React.ClipboardEvent, cut: boolean) => {
    if (e.target !== grid.current) return;
    e.preventDefault();
    const text = asText(file, n, area, '\t');
    e.clipboardData.setData('text/plain', text);
    setCopied({ n, a: area, cut, text });
  };
  const onPaste = (e: React.ClipboardEvent) => {
    if (e.target !== grid.current) return;
    e.preventDefault();
    const text = e.clipboardData.getData('text/plain').replace(/\r\n?/g, '\n');
    const mine = copied && copied.text === text ? copied : null;
    const out: Parameters<typeof setCells>[2] = [];
    let [h, w] = [1, 1];
    if (mine) {
      const from = mine.a;
      const src = file.sheets[mine.n]!;
      const [h1, w1] = [from.r2 - from.r1 + 1, from.c2 - from.c1 + 1];
      // One cell pasted over many fills them all.
      h = h1 * Math.max(1, Math.floor((area.r2 - area.r1 + 1) / h1));
      w = w1 * Math.max(1, Math.floor((area.c2 - area.c1 + 1) / w1));
      if (mine.cut && mine.n === n) for (let r = from.r1; r <= from.r2; r++) for (let c = from.c1; c <= from.c2; c++) out.push({ r, c, cell: EMPTY });
      for (let r = 0; r < h; r++) for (let c = 0; c < w; c++) {
        const [y, x] = [from.r1 + (r % h1), from.c1 + (c % w1)];
        const was = src.cells[at(y, x)];
        out.push({ r: area.r1 + r, c: area.c1 + c, cell: { ...EMPTY, ...was, ...(was?.t && !mine.cut ? { t: moved(was.t, area.r1 + r - y, area.c1 + c - x) } : {}) } });
      }
    } else {
      const rows = text.replace(/\n$/, '').split('\n').map((l) => l.split('\t'));
      [h, w] = [rows.length, Math.max(...rows.map((r) => r.length))];
      rows.forEach((row, r) => row.forEach((t, c) => out.push({ r: area.r1 + r, c: area.c1 + c, text: t.replace(/^"([\s\S]*)"$/, (_, x: string) => x.replace(/""/g, '"')) })));
    }
    steps.set((f) => setCells(f, n, out));
    setSel({ r: area.r1, c: area.c1, r2: area.r1 + h - 1, c2: area.c1 + w - 1 });
    if (mine?.cut) setCopied(null);
  };

  /** A phone: the chart takes the width there is, or half of it was off the screen. */
  const tight = view.w < NUMS + SHEET.chart.w + 16;

  // ── charts ───────────────────────────────────────────────────────────────
  const setChart = (cid: string, c: Partial<SheetChart> | null, tag = '') => {
    setPage((p) => ({ ...p, charts: p.charts?.flatMap((x) => (x.id !== cid ? [x] : c ? [{ ...x, ...c }] : [])) }), tag);
    if (!c) { setChosen(null); back(); }
  };
  const addChart = (kind: SheetChart['kind']) => {
    const [h, w] = size(page);
    const a = single ? { r1: 1, c1: 1, r2: Math.max(2, h), c2: Math.max(2, w) } : area;
    const chart: SheetChart = {
      id: Math.random().toString(36).slice(2, 8), kind, range: areaName(a), title: '',
      x: Math.max(0, Math.min(lefts[Math.min(a.c2 + 1, page.cols)]! + 24, view.x + view.w - NUMS - 460)), y: Math.max(view.y + top + 12, yOf(Math.min(a.r2 + 2, rowB))),
    };
    setPage((p) => ({ ...p, charts: [...(p.charts ?? []), chart] }));
    setChosen(chart.id);
  };

  // ── drawing ──────────────────────────────────────────────────────────────
  const drawCell = (r: number, c: number) => {
    const its = page.cells[at(r, c)];
    const shows = its ? work.show(page.name, r, c) : null;
    const l = its?.s;
    const line = (side: string) => (l?.bd?.includes(side) ? '1px solid currentColor' : undefined);
    // Words too long for their cell run on over the empty ones to the right, as in any spreadsheet.
    let wide = widthOf(c);
    if (shows?.text && !shows.num && !its?.k && (!l?.a || l.a === 'l')) {
      const need = widthFor(shows.text);
      for (let n = c + 1; wide < need && n <= page.cols; n++) {
        const next = page.cells[at(r, n)];
        if (next && (next.t !== undefined || next.k || next.s?.bg || next.s?.bd)) break;
        wide += widthOf(n);
      }
    }
    return (
      <div
        key={c} role="gridcell" aria-colindex={c} aria-selected={r >= area.r1 && r <= area.r2 && c >= area.c1 && c <= area.c2}
        aria-label={its?.k === 'check' ? (its.t === 'TRUE' ? 'Ticked' : 'Not ticked') : undefined}
        className={`c${wide > widthOf(c) ? ' over' : ''}${shows?.num ? ' num' : ''}${shows?.bad ? ' bad' : ''}${said.has(at(r, c)) ? ' said' : ''}`} title={shows?.bad}
        style={{
          left: lefts[c]! + NUMS, width: wide, height: ROW, fontWeight: l?.b ? 650 : undefined, fontStyle: l?.i ? 'italic' : undefined,
          textDecoration: l?.u || l?.x ? `${l.u ? 'underline ' : ''}${l.x ? 'line-through' : ''}` : undefined, justifyContent: l?.a && { l: 'flex-start', c: 'center', r: 'flex-end' }[l.a],
          background: l?.bg, color: l?.fg ?? (l?.bg ? inkOn(l.bg) : undefined),
          ...(l?.bd ? { borderTop: line('t'), borderRight: line('r') ?? '1px solid var(--line)', borderBottom: line('b') ?? '1px solid var(--line)', borderLeft: line('l') } : {}),
        }}
      >
        {its?.k === 'check' ? <span className="tick" data-on={its.t === 'TRUE'}>{its.t === 'TRUE' && <PnxCheck fontSize={13} />}</span>
          : its?.k === 'list' ? <span className="pill"><span>{shows?.text || 'Choose'}</span><PnxChevronDown fontSize={11} /></span>
            : its?.k === 'person' && shows?.text ? <span className="pill"><PnxPerson fontSize={13} /><span>{shows.text}</span></span>
              : shows?.text ? <span>{shows.text}</span> : null}
      </div>
    );
  };
  const cols = Array.from({ length: colB - colA + 1 }, (_, i) => colA + i);
  const drawRow = (r: number) => (
    <div key={r} role="row" aria-rowindex={r} className="row" style={{ top: yOf(r), height: ROW, width: full }}>
      <div
        className={`h${r >= area.r1 && r <= area.r2 ? ' on' : ''}`} role="rowheader" style={{ width: NUMS, height: ROW }}
        onPointerDown={(e) => {
          if (e.button) return;
          if (edit) commit();
          back();
          const from = e.shiftKey ? sel.r : r;
          setSel({ r: from, c: 1, r2: r, c2: page.cols });
          follow((m) => setSel({ r: from, c: 1, r2: spot(m)[0], c2: page.cols }));
        }}
      >{r}</div>
      {cols.map((c) => drawCell(r, c))}
    </div>
  );
  /** A box round some cells, in two parts where the top rows are held still. */
  const ring = (a: Area, cls: string, handle: boolean) => {
    const part = (from: number, to: number) => from <= to && (
      <div className={`pnx-sheet-sel ${cls}`} style={{ left: lefts[a.c1]! + NUMS - 1, width: lefts[a.c2 + 1]! - lefts[a.c1]! + 1, height: (to - from + 1) * ROW + 1, top: yOf(from) - 1 }}>
        {handle && to === a.r2 && <b onPointerDown={onFill} />}
      </div>
    );
    return { top: part(a.r1, Math.min(a.r2, frozen)), body: part(Math.max(a.r1, frozen + 1), a.r2) };
  };
  const main = ring(area, single ? 'one' : '', !edit);
  const copy = copied && copied.n === n ? ring(copied.a, 'copying one', false) : null;
  const numbers = useMemo(() => {
    const all = single ? [] : inArea().map((a) => work.show(page.name, a.r1, a.c1)).filter((v) => v.text);
    return { filled: all.length, out: all.filter((v) => v.num).map((v) => v.v as number) };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [area.r1, area.r2, area.c1, area.c2, page, work]);
  const total = numbers.out.reduce((a, b) => a + b, 0);
  const brief = (x: number) => x.toLocaleString(undefined, { maximumFractionDigits: 2 });

  const hold = { onMouseDown: (e: React.MouseEvent) => e.preventDefault() };
  const toggle = (label: string, on: boolean, icon: JSX.Element, go: () => void) => (
    <Tooltip content={label} relationship="label">
      <ToggleButton appearance="subtle" size="small" icon={icon} checked={on} aria-label={label.replace(/ \(.*/, '')} {...hold} onClick={go} />
    </Tooltip>
  );
  const opener = (label: string, icon: JSX.Element) => (
    <MenuTrigger disableButtonEnhancement>
      <Tooltip content={label} relationship="label"><Button appearance="subtle" size="small" icon={icon} aria-label={label} /></Tooltip>
    </MenuTrigger>
  );
  const colours = (label: string, icon: JSX.Element, list: string[], now: string | undefined, set: (c: string | undefined) => void) => (
    <Popover positioning="above" trapFocus open={colouring === label} onOpenChange={(_, d) => setColouring(d.open ? label : null)}>
      <PopoverTrigger disableButtonEnhancement>
        <Button appearance="subtle" size="small" icon={
          <span style={{ display: 'grid', position: 'relative' }}>
            {icon}
            {/* The colour under the icon, not on it: a pale fill on a white bar left nothing to press. */}
            {now && <span style={{ position: 'absolute', left: 1, right: 1, bottom: -4, height: 4, borderRadius: 2, background: now, boxShadow: `0 0 0 1px ${tokens.colorNeutralStroke1}` }} />}
          </span>
        } aria-label={label} title={label} />
      </PopoverTrigger>
      <PopoverSurface>
        <div className={s.swatches} role="group" aria-label={label}>
          <button type="button" className={s.swatch} aria-label="None" title="None" onClick={() => paint(set, undefined)}>×</button>
          {list.map((c) => <button key={c} type="button" className={s.swatch} style={{ backgroundColor: c }} aria-label={c} aria-pressed={now === c} onClick={() => paint(set, c)} />)}
        </div>
      </PopoverSurface>
    </Popover>
  );
  const paint = (set: (c: string | undefined) => void, c: string | undefined) => {
    set(c);
    setColouring(null);
    requestAnimationFrame(back);
  };
  const rowsN = area.r2 - area.r1 + 1;
  const colsN = area.c2 - area.c1 + 1;
  const many = (x: number, one: string) => (x === 1 ? one : `${x} ${one}s`);
  const gridMenu = (
    <>
      {onRemark && <><MenuItem icon={<PnxComment />} onClick={onRemark}>Comment</MenuItem><MenuDivider /></>}
      <MenuItem icon={<PnxAdd />} onClick={() => steps.set((f) => shift(f, n, 'r', area.r1, rowsN))}>{`Insert ${many(rowsN, 'row')} above`}</MenuItem>
      <MenuItem icon={<PnxAdd />} onClick={() => steps.set((f) => shift(f, n, 'r', area.r2 + 1, rowsN))}>{`Insert ${many(rowsN, 'row')} below`}</MenuItem>
      <MenuItem icon={<PnxAdd />} onClick={() => steps.set((f) => shift(f, n, 'c', area.c1, colsN))}>{`Insert ${many(colsN, 'column')} before`}</MenuItem>
      <MenuItem icon={<PnxAdd />} onClick={() => steps.set((f) => shift(f, n, 'c', area.c2 + 1, colsN))}>{`Insert ${many(colsN, 'column')} after`}</MenuItem>
      <MenuDivider />
      <MenuItem icon={<PnxDelete />} onClick={() => { steps.set((f) => shift(f, n, 'r', area.r1, -rowsN)); pick(area.r1, sel.c); }}>{`Delete ${many(rowsN, 'row')}`}</MenuItem>
      <MenuItem icon={<PnxDelete />} onClick={() => { steps.set((f) => shift(f, n, 'c', area.c1, -colsN)); pick(sel.r, area.c1); }}>{`Delete ${many(colsN, 'column')}`}</MenuItem>
    </>
  );
  const sortIt = (down: boolean) => {
    const [h, w] = size(page);
    const whole = area.r1 === area.r2;
    // Words over numbers are a heading: it stays where it is.
    const headed = Array.from({ length: w }, (_, i) => i + 1).some((c) => { const a = work.show(page.name, 1, c); return !!a.text && !a.num && work.show(page.name, 2, c).num; });
    const a = whole ? { r1: (page.freeze ?? (headed ? 1 : 0)) + 1, r2: h, c1: 1, c2: w } : { ...area, r2: Math.min(h, area.r2), c2: Math.min(w, area.c2) };
    if (a.r2 > a.r1) steps.set((f) => sortRows(f, n, a, sel.c, down));
  };
  const tools = (
    <>
      {toggle(`Bold (${keyHint(['Ctrl', 'B'])})`, !!cell?.s?.b, <PnxBold />, () => flip('b'))}
      {toggle(`Italic (${keyHint(['Ctrl', 'I'])})`, !!cell?.s?.i, <PnxItalic />, () => flip('i'))}
      {toggle(`Underline (${keyHint(['Ctrl', 'U'])})`, !!cell?.s?.u, <PnxUnderline />, () => flip('u'))}
      <Menu positioning="above-start" checkedValues={{ a: [cell?.s?.a ?? ''] }}>
        {opener('Align', cell?.s?.a === 'c' ? <PnxAlignCenter /> : cell?.s?.a === 'r' ? <PnxAlignRight /> : <PnxAlignLeft />)}
        <MenuPopover><MenuList>
          {([['l', 'Left', <PnxAlignLeft key="l" />], ['c', 'Centre', <PnxAlignCenter key="c" />], ['r', 'Right', <PnxAlignRight key="r" />]] as const).map(([v, label, icon]) => (
            <MenuItemRadio key={v} name="a" value={v} icon={icon} onClick={() => styled({ a: cell?.s?.a === v ? undefined : v })}>{label}</MenuItemRadio>
          ))}
        </MenuList></MenuPopover>
      </Menu>
      {colours('Text colour', <PnxTextFont />, INKS, cell?.s?.fg, (c) => styled({ fg: c }))}
      {colours('Fill colour', <PnxFill />, FILLS, cell?.s?.bg, (c) => styled({ bg: c }))}
      <Menu positioning="above-start">
        {opener('Borders', <PnxTable />)}
        <MenuPopover><MenuList>
          {([['all', 'All'], ['box', 'Around'], ['none', 'None']] as const).map(([v, label]) => <MenuItem key={v} onClick={() => steps.set((f) => setBorders(f, n, reach(), v))}>{label}</MenuItem>)}
        </MenuList></MenuPopover>
      </Menu>
      <Menu positioning="above-start" checkedValues={{ f: [cell?.s?.f ?? ''] }}>
        {opener('Number format', <span style={{ fontSize: 12, fontWeight: 600 }}>123</span>)}
        <MenuPopover><MenuList>
          {FORMATS.map((x) => <MenuItemRadio key={x.label} name="f" value={x.f ?? ''} secondaryContent={x.eg} onClick={() => styled({ f: x.f })}>{x.label}</MenuItemRadio>)}
        </MenuList></MenuPopover>
      </Menu>
      <Menu positioning="above-start">
        {opener('Insert', <PnxAdd />)}
        <MenuPopover><MenuList>
          <Menu>
            <MenuTrigger disableButtonEnhancement><MenuItem icon={<PnxChart />}>Chart</MenuItem></MenuTrigger>
            <MenuPopover><MenuList>{CHARTS.map((c) => <MenuItem key={c.kind} onClick={() => addChart(c.kind)}>{c.label}</MenuItem>)}</MenuList></MenuPopover>
          </Menu>
          <MenuItem icon={<PnxCheckbox />} onClick={() => make('check')}>Checkbox</MenuItem>
          <MenuItem icon={<PnxDropdown />} onClick={() => setChoices((cell?.o ?? ['To do', 'Doing', 'Done']).join('\n'))}>Dropdown</MenuItem>
          <MenuItem icon={<PnxCalendar />} onClick={() => make('date')}>Date</MenuItem>
          <MenuItem icon={<PnxPerson />} onClick={() => make('person')}>Person</MenuItem>
        </MenuList></MenuPopover>
      </Menu>
      <Menu positioning="above-start">
        {opener('More for this sheet', <PnxMore />)}
        <MenuPopover><MenuList style={{ maxHeight: '60vh', overflowY: 'auto' }}>
          <MenuItem icon={<PnxUndo />} secondaryContent={keyHint(['Ctrl', 'Z'])} disabled={!steps.canUndo} onClick={steps.undo}>Undo</MenuItem>
          <MenuItem icon={<PnxRedo />} secondaryContent={keyHint(['Ctrl', 'Y'])} disabled={!steps.canRedo} onClick={steps.redo}>Redo</MenuItem>
          <MenuItem icon={<PnxStrike />} onClick={() => flip('x')}>Strikethrough</MenuItem>
          <MenuDivider />
          {gridMenu}
          <MenuDivider />
          <MenuItem onClick={() => sortIt(false)}>{`Sort by column ${letters(sel.c)}, A to Z`}</MenuItem>
          <MenuItem onClick={() => sortIt(true)}>{`Sort by column ${letters(sel.c)}, Z to A`}</MenuItem>
          <MenuItem onClick={() => setPage((p) => ({ ...p, freeze: p.freeze ? undefined : Math.min(10, sel.r) }))}>
            {page.freeze ? 'Unfreeze rows' : `Freeze ${sel.r === 1 ? 'the top row' : `the top ${Math.min(10, sel.r)} rows`}`}
          </MenuItem>
        </MenuList></MenuPopover>
      </Menu>
    </>
  );

  const moveTab = (from: number, to: number) => {
    steps.set((f) => { const x = [...f.sheets]; x.splice(to, 0, ...x.splice(from, 1)); return { ...f, sheets: x }; });
    setTab(to);
  };
  const clash = naming !== null && file.sheets.some((p, i) => i !== n && p.name.toLowerCase() === naming.trim().toLowerCase());
  const shutDialog = () => { setNaming(null); setChoices(null); };
  const menuAt = () => {
    const g = grid.current!.getBoundingClientRect();
    return menu?.pick ? new DOMRect(g.left + NUMS + lefts[sel.c]! - view.x, g.top + yOf(sel.r) + ROW - (sel.r > frozen ? view.y : 0), 0, 0) : new DOMRect(menu?.x, menu?.y, 0, 0);
  };

  return (
    <div className={s.root}>
      <div className={s.line}>
        <input
          className={s.name} aria-label="Cell" value={goTo ?? areaName(area)} onFocus={(e) => e.target.select()} onChange={(e) => setGoTo(e.target.value)} onBlur={() => setGoTo(null)}
          onKeyDown={(e) => {
            if (e.key !== 'Enter' && e.key !== 'Escape') return;
            e.preventDefault();
            e.stopPropagation();
            const a = e.key === 'Enter' && !isComposing(e) ? readArea(goTo ?? '') : null;
            if (a && a.r2 <= page.rows && a.c2 <= page.cols) {
              setSel({ r: a.r1, c: a.c1, r2: a.r2, c2: a.c2 });
              reveal(a.r1, a.c1);
            }
            setGoTo(null);
            back();
          }}
        />
        <span className={s.fx} aria-hidden="true">fx</span>
        <input
          className={s.words} aria-label="What this cell holds" placeholder="Type a value, or = for a formula" value={edit ? edit.text : cell?.t ?? ''} spellCheck={false} autoComplete="off" disabled={cell?.k === 'check'}
          onFocus={() => setEdit((was) => ({ text: was?.text ?? cell?.t ?? '', all: true, inBar: true }))}
          onChange={(e) => { point.current = null; setEdit({ text: e.target.value, all: true, inBar: true }); }}
          onKeyDown={onEditKey} onBlur={() => { if (edit?.inBar && !pointing) commit(); }}
        />
      </div>
      <div
        ref={grid} className="pnx-sheet" tabIndex={0} role="grid" aria-label={`${title}, ${page.name}`} aria-rowcount={page.rows} aria-colcount={page.cols}
        onScroll={look} onKeyDown={onKey} onPointerDown={onDown}
        onDoubleClick={(e) => { if (!(e.target as HTMLElement).closest('.h,.pnx-sheet-chart,.tick,.pill,.pnx-sheet-in')) start(null); }}
        onCopy={(e) => onCopy(e, false)} onCut={(e) => onCopy(e, true)} onPaste={onPaste}
        onContextMenu={(e) => {
          const t = e.target as HTMLElement;
          if (t.closest('.pnx-sheet-chart,.pnx-sheet-in')) return;
          e.preventDefault();
          const [r, c] = spot(e);
          if (!t.closest('.h') && (r < area.r1 || r > area.r2 || c < area.c1 || c > area.c2)) pick(r, c);
          setMenu({ x: e.clientX, y: e.clientY });
        }}
      >
        <div style={{ position: 'relative', width: full, height: HEAD + page.rows * ROW + 70 }}>
          <div className="pnx-sheet-top" style={{ height: top, width: full, boxShadow: frozen ? '0 1px 0 var(--colorNeutralStroke1)' : undefined }}>
            {frozen > 0 && <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, top: HEAD, background: 'var(--colorNeutralBackground2)' }} />}
            {cols.map((c) => (
              <div
                key={c} className={`h${c >= area.c1 && c <= area.c2 ? ' on' : ''}`} role="columnheader" style={{ left: lefts[c]! + NUMS, top: 0, width: widthOf(c), height: HEAD }}
                onPointerDown={(e) => {
                  if (e.button) return;
                  if (edit) commit();
                  back();
                  const from = e.shiftKey ? sel.c : c;
                  setSel({ r: 1, c: from, r2: page.rows, c2: c });
                  follow((m) => setSel({ r: 1, c: from, r2: page.rows, c2: spot(m)[1] }));
                }}
              >{letters(c)}<i onPointerDown={(e) => onSize(e, c)} onDoubleClick={() => snug(c)} /></div>
            ))}
            <div className="h" style={{ position: 'sticky', left: 0, width: NUMS, height: HEAD, zIndex: 3 }} />
            {Array.from({ length: frozen }, (_, i) => drawRow(i + 1))}
            {copy?.top}{main.top}
          </div>
          {Array.from({ length: Math.max(0, rowB - rowA + 1) }, (_, i) => drawRow(rowA + i))}
          {copy?.body}{main.body}
          {edit && !edit.inBar && (
            <input
              ref={box} className="pnx-sheet-in" aria-label={`Cell ${at(sel.r, sel.c)}`} value={edit.text} spellCheck={false} autoComplete="off"
              style={{ left: lefts[sel.c]! + NUMS - 1, top: yOf(sel.r) - 1 + (sel.r <= frozen ? view.y : 0), height: ROW + 1, width: Math.max(widthOf(sel.c) + 1, Math.min(420, edit.text.length * 8.2 + 22)) }}
              onChange={(e) => { point.current = null; setEdit({ ...edit, text: e.target.value }); }}
              onKeyDown={onEditKey} onBlur={() => { if (!pointing) commit(); }}
            />
          )}
          {page.charts?.map((ch) => (
            <div
              key={ch.id} className={`pnx-sheet-chart${chosen === ch.id ? ' on' : ''}`} role="group" aria-label={`Chart of ${ch.range}`} style={{ left: (tight ? Math.min(ch.x, 8) : ch.x) + NUMS, top: ch.y, width: tight ? Math.max(240, view.w - NUMS - 16) : undefined }}
              onPointerDown={(e) => {
                e.stopPropagation();
                if ((e.target as HTMLElement).closest('button')) return;
                back();
                setChosen(ch.id);
                const [x, y] = [e.clientX, e.clientY];
                follow((m) => setChart(ch.id, { x: Math.max(0, ch.x + m.clientX - x), y: Math.max(top, ch.y + m.clientY - y) }, `m${ch.id}`));
              }}
            >
              {chosen === ch.id && <Button style={{ position: 'absolute', right: 6, top: 6 }} size="small" appearance="subtle" icon={<PnxDismiss />} aria-label="Remove the chart" onClick={() => setChart(ch.id, null)} />}
              <ChartView chart={chartData(file, n, ch, INKS)} ink="currentColor" w={560} h={320} />
            </div>
          ))}
        </div>
      </div>
      <div className={s.foot}>
        <Tooltip content="Add a sheet" relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxAdd />} aria-label="Add a sheet" onClick={() => { steps.set(addSheet); setTab(file.sheets.length); setSel({ r: 1, c: 1, r2: 1, c2: 1 }); }} />
        </Tooltip>
        {file.sheets.length > 1 && (
          <Menu positioning="above-start">
            {opener('All sheets', <PnxList />)}
            <MenuPopover><MenuList>{file.sheets.map((p, i) => <MenuItem key={p.name} onClick={() => setTab(i)}>{p.name}</MenuItem>)}</MenuList></MenuPopover>
          </Menu>
        )}
        <div className={s.tabs} role="tablist" aria-label="Sheets">
          {file.sheets.map((p, i) => (i === n ? (
            <Menu key={i} positioning="above-start">
              <MenuTrigger disableButtonEnhancement>
                <Button appearance="subtle" size="small" role="tab" aria-selected className={mergeClasses(s.tab, s.tabOn)} icon={<PnxChevronDown />} iconPosition="after">{p.name}</Button>
              </MenuTrigger>
              <MenuPopover><MenuList>
                <MenuItem onClick={() => setNaming(p.name)}>Rename</MenuItem>
                <MenuItem disabled={!i} onClick={() => moveTab(i, i - 1)}>Move left</MenuItem>
                <MenuItem disabled={i === file.sheets.length - 1} onClick={() => moveTab(i, i + 1)}>Move right</MenuItem>
                <MenuItem disabled={file.sheets.length === 1} onClick={() => { steps.set((f) => ({ ...f, sheets: f.sheets.filter((_, k) => k !== i) })); setTab(Math.max(0, i - 1)); }}>Delete</MenuItem>
              </MenuList></MenuPopover>
            </Menu>
          ) : <Button key={i} appearance="subtle" size="small" role="tab" aria-selected={false} className={s.tab} onClick={() => setTab(i)}>{p.name}</Button>))}
        </div>
        {numbers.filled > 1 && <Caption1 className={s.sum}>{numbers.out.length > 1 ? `Sum ${brief(total)} · Average ${brief(total / numbers.out.length)}` : `${numbers.filled} cells filled in`}</Caption1>}
      </div>

      {bar && createPortal(tools, bar)}
      {note && createPortal(<SavedNote state={live.state} />, note)}
      {problems && createPortal(<LiveProblem state={live.state} why={live.why} onRetry={() => { live.touch(); void live.save(); }} onMine={() => void settleIt(true)} onTheirs={() => void settleIt(false)} />, problems)}
      {menu && (
        <Menu open onOpenChange={(_, d) => { if (!d.open) { setMenu(null); back(); } }} positioning={{ target: { getBoundingClientRect: menuAt }, position: 'below', align: 'start' }}>
          <MenuTrigger disableButtonEnhancement><span /></MenuTrigger>
          <MenuPopover><MenuList>
            {menu.pick ? (cell?.o ?? []).map((o) => <MenuItem key={o} onClick={() => steps.set((f) => setCells(f, n, [{ r: sel.r, c: sel.c, text: o }]))}>{o}</MenuItem>) : gridMenu}
          </MenuList></MenuPopover>
        </Menu>
      )}
      {(naming !== null || choices !== null) && (
        <Dialog open onOpenChange={(_, d) => { if (!d.open) shutDialog(); }}>
          <DialogSurface style={{ maxWidth: 380 }}>
            <form onSubmit={(e) => {
              e.preventDefault();
              if (naming !== null) {
                const name = naming.replace(/[[\]*?:/\\]/g, ' ').trim().slice(0, 31);
                if (!name || clash) return;
                steps.set((f) => renameSheet(f, n, name));
              } else {
                const o = [...new Set(choices!.split('\n').map((x) => x.trim()).filter(Boolean))].slice(0, 50);
                if (!o.length) return;
                make('list', o);
              }
              shutDialog();
            }}>
              <DialogBody>
                <DialogTitle>{naming !== null ? 'Rename sheet' : 'Dropdown'}</DialogTitle>
                <DialogContent>
                  {naming !== null ? (
                    <Field label="Name" validationMessage={clash ? 'Another sheet has this name.' : undefined}><Input autoFocus value={naming} maxLength={31} onChange={(_, d) => setNaming(d.value)} /></Field>
                  ) : (
                    <Field label="Choices, one to a line"><Textarea autoFocus rows={6} value={choices!} onChange={(_, d) => setChoices(d.value)} /></Field>
                  )}
                </DialogContent>
                <DialogActions>
                  <Button onClick={shutDialog}>Cancel</Button>
                  <Button appearance="primary" type="submit">Save</Button>
                </DialogActions>
              </DialogBody>
            </form>
          </DialogSurface>
        </Dialog>
      )}
    </div>
  );
}
