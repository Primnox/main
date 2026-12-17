/* A whiteboard, a design or a deck of slides, worked on where it is. lib/canvas.ts says what the
 * things on it are; this turns pointers and keys into changes to them.
 *
 * Two places: the world, where things have their own sizes, and the screen. `cam` is how the
 * first is laid on the second: screen = world * z + (x, y). */
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import {
  Button, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Input, Menu, MenuDivider, MenuItem, MenuItemRadio, MenuList, MenuPopover, MenuTrigger, ToggleButton, Tooltip, makeStyles, mergeClasses, tokens,
} from '@fluentui/react-components';
import {
  PnxAdd, PnxAlignCenter, PnxAlignLeft, PnxAlignRight, PnxArrowDown, PnxArrowUp, PnxBold, PnxConnector, PnxComment, PnxCopy, PnxCursor, PnxDelete, PnxEdit, PnxEmoji, PnxFrame, PnxHand, PnxImage, PnxItalic, PnxLine,
  PnxLock, PnxLockOpen, PnxMinus, PnxMore, PnxNote, PnxRedo, PnxSquare, PnxStrike, PnxTextT, PnxUndo,
} from '@primnox/ui';
import {
  TEMPLATES, around, boxOf, copies, holds, lineEnds, linePath, newId, paint, penItem, readCanvas, sizeOf, snap, svgOf, textBox, themeOf, touches, withPage, without, writeCanvas,
  type Box, type CanvasFile, type Item, type Kind, type Page, type Theme,
} from '../../lib/canvas';
import { svgDataUrl } from '@primnox/ui';
import { openCanvas } from '../../lib/slideLayouts';
import { Dialog } from '../Dialog';
import { keyHint } from '../shortcuts';
import { SavedNote } from './DocEditor';
import { CanvasItem, CanvasLine } from './CanvasItem';
import { Colour, PagesMenu, Timer } from './canvasBits';
import { pictureFor } from './picture';
import { follow, useWorkFile, type WorkProps } from './useWorkFile';
import './canvas.css';
import './slides.css';

export type Mode = 'board' | 'design' | 'slides';
type Tool = 'select' | 'hand' | 'text' | 'note' | 'pen' | 'eraser' | 'shape' | 'line' | 'stamp' | 'frame';
type P = [number, number];
type Cam = { x: number; y: number; z: number };
export type CanvasKit = {
  file: CanvasFile; at: number; page: Page; theme: Theme | null; sel: Set<string>; size: { w: number; h: number };
  set: (go: (f: CanvasFile) => CanvasFile, tag?: string) => void;
  edit: (go: (p: Page) => Page, tag?: string) => void;
  patch: (ids: Iterable<string>, how: Partial<Item> | ((i: Item) => Item), tag?: string) => void;
  go: (i: number) => void; select: (ids: Iterable<string>) => void; add: (items: Item[]) => void; focus: () => void; fit: () => void;
};

const STAMPS = ['👍', '❤️', '⭐', '✅', '❓', '🎉', '👀', '🔥', '💡', '⚠️'];
const SHAPES: { k: Kind; label: string }[] = [{ k: 'rect', label: 'Rectangle' }, { k: 'ellipse', label: 'Ellipse' }, { k: 'diamond', label: 'Diamond' }, { k: 'tri', label: 'Triangle' }];
const LETTERS: Record<string, Tool> = { v: 'select', h: 'hand', t: 'text', n: 'note', p: 'pen', e: 'eraser', r: 'shape', o: 'shape', l: 'line', f: 'frame' };
const GRIPS = [[-1, -1], [0, -1], [1, -1], [1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0]] as const;
const CURSOR = ['nwse-resize', 'ns-resize', 'nesw-resize', 'ew-resize'];
const WORDY = new Set<Kind>(['note', 'text', 'rect', 'ellipse', 'diamond', 'tri', 'frame']);
const CLIP = 'application/x-primnox-canvas';

const useStyles = makeStyles({
  root: { flex: 1, minHeight: 0, minWidth: 0, display: 'flex', flexDirection: 'column' },
  second: { display: 'inline-flex', alignItems: 'center', gap: '2px' },
  quiet: { color: tokens.colorNeutralForeground3 },
  rule: { width: '1px', height: '20px', margin: '0 4px', backgroundColor: tokens.colorNeutralStroke2 },
  roomy: { '@media (max-width: 600px)': { display: 'none' } },
  num: { minWidth: '34px', paddingInline: 0, fontVariantNumeric: 'tabular-nums' },
  stamps: { display: 'grid', gridTemplateColumns: 'repeat(5, 36px)', gap: '4px', padding: '6px' },
  stampBtn: { minWidth: 0, width: '36px', height: '36px', fontSize: '20px', padding: 0 },
  sr: { position: 'absolute', width: '1px', height: '1px', overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap' },
  tip: { fontSize: tokens.fontSizeBase400, color: tokens.colorNeutralForeground3 },
  strong: { color: tokens.colorNeutralForeground1, fontWeight: tokens.fontWeightSemibold },
});

export function CanvasEditor(props: WorkProps & {
  mode: Mode;
  /** Which page is being looked at: what Share saves. */
  onPage?: (i: number) => void;
  onAsk?: (what: string) => void;
  /** Parts only some kinds have. */
  left?: (k: CanvasKit) => ReactNode;
  under?: (k: CanvasKit) => ReactNode;
  second?: (k: CanvasKit) => ReactNode;
  empty?: (k: CanvasKit) => ReactNode;
  more?: (k: CanvasKit) => ReactNode;
}) {
  const { title, mode, bar, note, problems, onPage, onAsk, noted, onPicked, onRemark, onNoted, show } = props;
  const s = useStyles();
  const { steps, live, problem } = useWorkFile(props, (t) => openCanvas(mode, t), writeCanvas);
  const file = steps.now;
  const [pageAt, setPageAt] = useState(0);
  const at = Math.min(pageAt, file.pages.length - 1);
  const page = file.pages[at]!;
  const fixed = file.size;
  const theme = mode === 'board' ? null : themeOf(file);
  useEffect(() => onPage?.(at), [at, onPage]);

  const root = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [cam, setCamState] = useState<Cam>({ x: 0, y: 0, z: 1 });
  const camera = useRef(cam);
  /** Nobody has moved the view since it was fitted, so a change of room fits it again. */
  const untouched = useRef(true);
  const setCam = useCallback((c: Cam) => { untouched.current = false; camera.current = c; setCamState(c); }, []);
  const [tool, setTool] = useState<Tool>('select');
  const [shape, setShape] = useState<Kind>('rect');
  const [stamp, setStamp] = useState(STAMPS[0]!);
  const [ink, setInk] = useState({ s: 'ink', sw: 3 });
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [writing, setWriting] = useState<string | null>(null);
  const [draft, setDraft] = useState<P[] | null>(null);
  const [marquee, setMarquee] = useState<Box | null>(null);
  const [guides, setGuides] = useState<ReturnType<typeof snap>['lines']>([]);
  const [ghost, setGhost] = useState<Item | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const [moving, setMoving] = useState(false);
  const [menu, setMenu] = useState<{ x: number; y: number } | null>(null);
  const [naming, setNaming] = useState<string | null>(null);
  const [barWide, setBarWide] = useState(340);
  const [trouble, setTrouble] = useState('');
  const files = useRef<HTMLInputElement>(null);
  const space = useRef(false);

  const byId = useMemo(() => new Map(page.items.map((i) => [i.id, i])), [page.items]);
  const find = (id: string) => byId.get(id);
  const frames = useMemo(() => page.items.filter((i) => i.k === 'frame'), [page.items]);
  /** On a design, things off the artboards sit on the app's own dark ground. */
  const themeFor = (i: Item): Theme | null => (mode !== 'design' || i.k === 'frame' || frames.some((f) => touches({ x: f.x, y: f.y, w: f.w, h: f.h }, { x: i.x + i.w / 2, y: i.y + i.h / 2, w: 0, h: 0 })) ? theme : null);
  const picked = page.items.filter((i) => sel.has(i.id));
  const one = picked.length === 1 ? picked[0]! : null;

  const edit = useCallback((go: (p: Page) => Page, tag = '') => steps.set((f) => withPage(f, Math.min(at, f.pages.length - 1), go), tag), [steps.set, at]); // eslint-disable-line react-hooks/exhaustive-deps
  const patch: CanvasKit['patch'] = useCallback((ids, how, tag = '') => {
    const set = new Set(ids);
    edit((p) => ({ ...p, items: p.items.map((i) => (set.has(i.id) ? (typeof how === 'function' ? how(i) : clean({ ...i, ...how })) : i)) }), tag);
  }, [edit]);
  const focus = () => root.current?.focus({ preventScroll: true });
  const add = (items: Item[], tag = '') => {
    edit((p) => ({ ...p, items: [...p.items, ...items] }), tag);
    setSel(new Set(items.map((i) => i.id)));
  };

  // ── the view ─────────────────────────────────────────────────────────────
  const fit = useCallback((p = page, most = fixed ? 4 : 1.1) => {
    const r = root.current;
    if (!r?.clientWidth) return;
    const find2 = (id: string) => p.items.find((i) => i.id === id);
    const b = fixed ? { x: 0, y: 0, w: fixed[0], h: fixed[1] } : around(p.items.map((i) => {
      const [m, n] = i.k === 'line' ? lineEnds(i, find2) : [[0, 0], [0, 0]];
      return i.k === 'line' ? { x: Math.min(m[0], n[0]), y: Math.min(m[1], n[1]), w: Math.abs(m[0] - n[0]), h: Math.abs(m[1] - n[1]) } : boxOf(i);
    })) ?? { x: -200, y: -150, w: 400, h: 300 };
    const [w, h] = [r.clientWidth, r.clientHeight];
    const pad = fixed ? (w < 600 ? 16 : 32) : 40;
    // The tools float over the foot.
    const foot = 64;
    const z = Math.max(0.05, Math.min(most, (w - pad * 2) / Math.max(1, b.w), (h - pad - foot - (fixed ? 8 : 24)) / Math.max(1, b.h)));
    setCam({ z, x: (w - b.w * z) / 2 - b.x * z, y: (h - foot + (fixed ? 0 : 20) - b.h * z) / 2 - b.y * z });
    untouched.current = true;
  }, [page, fixed, setCam]);
  /** As the page is when it is called, not when it was asked for. */
  const fitNow = useRef(() => fit());
  fitNow.current = () => fit();
  const fitted = useRef(false);
  useLayoutEffect(() => {
    const r = root.current;
    if (!r) return undefined;
    const read = () => setSize({ w: r.clientWidth, h: r.clientHeight });
    read();
    const o = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(read);
    o?.observe(r);
    return () => o?.disconnect();
  }, []);
  useLayoutEffect(() => {
    // A slide always fills its place. A board is shown whole until someone moves about on it.
    if (size.w && (fixed || !fitted.current || untouched.current)) {
      fitted.current = true;
      fit();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [size.w, size.h, fixed, at]);

  const world = (e: { clientX: number; clientY: number }): P => {
    const b = root.current!.getBoundingClientRect();
    const c = camera.current;
    return [(e.clientX - b.left - c.x) / c.z, (e.clientY - b.top - c.y) / c.z];
  };
  const middle = (): P => {
    const c = camera.current;
    return [((size.w || 600) / 2 - c.x) / c.z, ((size.h || 400) / 2 - 20 - c.y) / c.z];
  };
  const zoomAt = useCallback((z: number, cx: number, cy: number) => {
    const c = camera.current;
    const to = Math.max(0.05, Math.min(8, z));
    setCam({ z: to, x: cx - ((cx - c.x) / c.z) * to, y: cy - ((cy - c.y) / c.z) * to });
  }, [setCam]);
  const zoomBy = (k: number) => zoomAt(camera.current.z * k, size.w / 2, size.h / 2);
  useEffect(() => {
    const r = root.current!;
    // React listens to wheels passively, and then the page zooms along with the board.
    const wheel = (e: WheelEvent) => {
      if ((e.target as HTMLElement).closest('.pnx-canvas-bar,.pnx-canvas-empty .picks')) return;
      e.preventDefault();
      const b = r.getBoundingClientRect();
      const c = camera.current;
      const k = e.deltaMode === 1 ? 16 : 1;
      if (e.ctrlKey || e.metaKey) zoomAt(c.z * Math.exp(-Math.max(-60, Math.min(60, e.deltaY * k)) / 140), e.clientX - b.left, e.clientY - b.top);
      else setCam({ ...c, x: c.x - (e.shiftKey && !e.deltaX ? e.deltaY : e.deltaX) * k, y: c.y - (e.shiftKey && !e.deltaX ? 0 : e.deltaY) * k });
    };
    r.addEventListener('wheel', wheel, { passive: false });
    return () => r.removeEventListener('wheel', wheel);
  }, [zoomAt, setCam]);

  // ── what is picked ───────────────────────────────────────────────────────
  const whole = (ids: Iterable<string>) => {
    const out = new Set(ids);
    const groups = new Set(page.items.filter((i) => out.has(i.id) && i.g).map((i) => i.g));
    if (groups.size) for (const i of page.items) if (i.g && groups.has(i.g)) out.add(i.id);
    return out;
  };
  const remove = (ids = sel) => {
    edit((p) => without(p, ids));
    setSel(new Set());
    focus();
  };
  const duplicate = (by = 24) => add(copies(picked, by, by));
  const order = (front: boolean) => edit((p) => {
    const mine = p.items.filter((i) => sel.has(i.id));
    const rest = p.items.filter((i) => !sel.has(i.id));
    return { ...p, items: front ? [...rest, ...mine] : [...mine, ...rest] };
  });
  const group = () => {
    const g = newId();
    const off = picked.length > 1 && picked.every((i) => i.g && i.g === picked[0]!.g);
    patch(sel, { g: off ? undefined : g });
  };
  const place = (how: 'l' | 'c' | 'r' | 't' | 'm' | 'b' | 'across' | 'down') => {
    const boxes = picked.filter((i) => i.k !== 'line').map((i) => ({ i, b: boxOf(i) }));
    // One thing is lined up with the slide or artboard it is on; several, with each other.
    const home = one && (fixed ? { x: 0, y: 0, w: fixed[0], h: fixed[1] } : frames.map(boxOf).find((f) => holds(f, boxOf(one))));
    const a = home || around(boxes.map((x) => x.b));
    if (!a) return;
    const shift = new Map<string, P>();
    if (how === 'across' || how === 'down') {
      const k = how === 'across' ? ('x' as const) : ('y' as const);
      const d = how === 'across' ? ('w' as const) : ('h' as const);
      const sorted = [...boxes].sort((p, q) => p.b[k] - q.b[k]);
      const gap = (a[d] - sorted.reduce((n, x) => n + x.b[d], 0)) / Math.max(1, sorted.length - 1);
      let to = a[k];
      for (const x of sorted) { shift.set(x.i.id, k === 'x' ? [to - x.b.x, 0] : [0, to - x.b.y]); to += x.b[d] + gap; }
    } else for (const { i, b } of boxes) shift.set(i.id, how === 'l' ? [a.x - b.x, 0] : how === 'c' ? [a.x + a.w / 2 - b.x - b.w / 2, 0] : how === 'r' ? [a.x + a.w - b.x - b.w, 0] : how === 't' ? [0, a.y - b.y] : how === 'm' ? [0, a.y + a.h / 2 - b.y - b.h / 2] : [0, a.y + a.h - b.y - b.h]);
    patch(shift.keys(), (i) => ({ ...i, x: i.x + shift.get(i.id)![0], y: i.y + shift.get(i.id)![1] }));
  };
  const write = (id: string) => { setSel(new Set([id])); setWriting(id); };
  const onText = useCallback((id: string, t: string) => patch([id], (i) => {
    const next = { ...i, t };
    return i.k === 'text' ? { ...next, ...textBox(next) } : next;
  }, `t${id}`), [patch]);
  const onDone = useCallback(() => {
    setWriting((id) => {
      // Words that were never written leave nothing behind.
      if (id) queueMicrotask(() => edit((p) => (p.items.some((i) => i.id === id && i.k === 'text' && !i.t?.trim()) ? without(p, new Set([id])) : p), `t${id}`));
      return null;
    });
  }, [edit]);

  const itemAt = ([x, y]: P, not?: string) => [...page.items].reverse().find((i) => i.id !== not && !i.hide && !['line', 'pen', 'frame'].includes(i.k) && touches(boxOf(i), { x, y, w: 0, h: 0 }));
  const begin = (k: Kind, [x, y]: P, more: Partial<Item> = {}): Item => ({ id: newId(), k, x, y, w: 160, h: 100, ...more });

  // ── the pointer ──────────────────────────────────────────────────────────
  const fingers = useRef(new Map<number, P>());
  const stopNow = useRef<(() => void) | null>(null);
  const track = (move: (e: PointerEvent) => void, done?: (e: PointerEvent) => void) => {
    const stop = follow(move, (e) => { stopNow.current = null; done?.(e); });
    stopNow.current = stop;
  };
  const pan = (e: { clientX: number; clientY: number }) => {
    const c = camera.current;
    track((m) => setCam({ ...c, x: c.x + m.clientX - e.clientX, y: c.y + m.clientY - e.clientY }));
  };
  const connect = (from: Item | undefined, start: P) => {
    const base = begin('line', start, { w: 0, h: 0, ...(from ? { from: from.id } : {}), ...(mode === 'board' ? {} : { s: 'ink' }) });
    let last = base;
    track((m) => {
      const p = world(m);
      const hit = itemAt(p, from?.id);
      last = { ...base, w: p[0] - start[0], h: p[1] - start[1], ...(hit ? { to: hit.id } : {}) };
      setOver(hit?.id ?? null);
      setGhost(last);
    }, () => {
      setGhost(null);
      setOver(null);
      setTool('select');
      if (last.to || Math.hypot(last.w, last.h) > 8) add([last]);
    });
  };
  const drag = (e: React.PointerEvent, ids: Set<string>) => {
    const start = world(e);
    const tag = `#${newId()}`;
    const take = new Set(ids);
    // A frame carries what is on it.
    for (const f of page.items) if (ids.has(f.id) && f.k === 'frame') for (const i of page.items) if (i.k !== 'frame' && touches(f, { x: i.x + i.w / 2, y: i.y + i.h / 2, w: 0, h: 0 })) take.add(i.id);
    let from = new Map(page.items.filter((i) => take.has(i.id) && !i.lock).map((i) => [i.id, i]));
    const box = around([...from.values()].map(boxOf));
    const near = page.items.filter((i) => !take.has(i.id) && i.k !== 'line' && i.k !== 'pen' && !i.hide).slice(-250).map(boxOf);
    if (fixed) near.push({ x: 0, y: 0, w: fixed[0], h: fixed[1] });
    let moved = false;
    track((m) => {
      const p = world(m);
      let [dx, dy] = [p[0] - start[0], p[1] - start[1]];
      if (!moved) {
        if (Math.hypot(dx, dy) * camera.current.z < 4) return;
        moved = true;
        setMoving(true);
        if (m.altKey) {
          const made = copies([...from.values()], 0, 0);
          edit((q) => ({ ...q, items: [...q.items, ...made] }), tag);
          from = new Map(made.map((i) => [i.id, i]));
          setSel(new Set(made.map((i) => i.id)));
        }
      }
      if (m.shiftKey) { if (Math.abs(dx) > Math.abs(dy)) dy = 0; else dx = 0; }
      if (box && !m.ctrlKey) {
        const g = snap({ ...box, x: box.x + dx, y: box.y + dy }, near, 6 / camera.current.z);
        if (!(m.shiftKey && !dx)) dx += g.dx;
        if (!(m.shiftKey && !dy)) dy += g.dy;
        setGuides(g.lines);
      } else setGuides([]);
      patch(from.keys(), (i) => ({ ...i, x: from.get(i.id)!.x + dx, y: from.get(i.id)!.y + dy }), tag);
    }, () => { setMoving(false); setGuides([]); });
    return () => moved;
  };
  const resize = (it: Item, hx: number, hy: number) => {
    const tag = `#${newId()}`;
    const r = ((it.r ?? 0) * Math.PI) / 180;
    const c: P = [it.x + it.w / 2, it.y + it.h / 2];
    setMoving(true);
    track((m) => {
      const p = world(m);
      const [dx, dy] = [p[0] - c[0], p[1] - c[1]];
      const [lx, ly] = [dx * Math.cos(-r) - dy * Math.sin(-r), dx * Math.sin(-r) + dy * Math.cos(-r)];
      let w = hx ? Math.max(12, hx * lx + it.w / 2) : it.w;
      let h = hy ? Math.max(it.k === 'pen' ? 2 : 12, hy * ly + it.h / 2) : it.h;
      const corner = hx !== 0 && hy !== 0;
      if (corner && (m.shiftKey || ['note', 'image', 'stamp', 'text'].includes(it.k))) {
        const k = Math.max(w / it.w, h / it.h);
        [w, h] = [it.w * k, it.h * k];
      }
      let more: Partial<Item> = {};
      if (it.k === 'text') {
        if (corner) more = { fs: Math.max(6, Math.round((it.fs ?? 20) * (w / it.w) * 2) / 2) };
        else more = { auto: undefined };
        const b = textBox({ ...it, ...more, w });
        w = it.auto && corner ? b.w : w;
        h = b.h;
      }
      const [mx, my] = [(hx * (w - it.w)) / 2, (hy * (h - it.h)) / 2];
      const to: P = [c[0] + mx * Math.cos(r) - my * Math.sin(r), c[1] + mx * Math.sin(r) + my * Math.cos(r)];
      patch([it.id], { ...more, w, h, x: to[0] - w / 2, y: to[1] - h / 2 }, tag);
    }, () => setMoving(false));
  };
  const resizeAll = (b: Box, hx: number, hy: number) => {
    const tag = `#${newId()}`;
    const from = new Map(picked.map((i) => [i.id, i]));
    const a: P = [hx > 0 ? b.x : b.x + b.w, hy > 0 ? b.y : b.y + b.h];
    setMoving(true);
    track((m) => {
      const p = world(m);
      const k = Math.max(0.05, Math.max((hx * (p[0] - a[0])) / Math.max(1, b.w), (hy * (p[1] - a[1])) / Math.max(1, b.h)));
      patch(from.keys(), (now) => {
        const i = from.get(now.id)!;
        return { ...i, x: a[0] + (i.x - a[0]) * k, y: a[1] + (i.y - a[1]) * k, w: i.w * k, h: i.h * k, ...(i.fs || i.k === 'text' ? { fs: Math.max(4, sizeOf(i) * k) } : {}) };
      }, tag);
    }, () => setMoving(false));
  };
  const spin = (it: Item) => {
    const tag = `#${newId()}`;
    const c: P = [it.x + it.w / 2, it.y + it.h / 2];
    setMoving(true);
    track((m) => {
      const p = world(m);
      let deg = (Math.atan2(p[1] - c[1], p[0] - c[0]) * 180) / Math.PI + 90;
      if (m.shiftKey) deg = Math.round(deg / 15) * 15;
      else if (Math.abs(deg - Math.round(deg / 90) * 90) < 3) deg = Math.round(deg / 90) * 90;
      deg = ((deg % 360) + 360) % 360;
      patch([it.id], { r: deg || undefined }, tag);
    }, () => setMoving(false));
  };
  const moveEnd = (it: Item, last: boolean) => {
    const tag = `#${newId()}`;
    const [p0, q0] = lineEnds(it, find);
    const far = last ? it.from : it.to;
    track((m) => {
      const p = world(m);
      const hit = itemAt(p, far);
      setOver(hit?.id ?? null);
      const a = last ? p0 : p;
      const b = last ? p : q0;
      patch([it.id], { x: a[0], y: a[1], w: b[0] - a[0], h: b[1] - a[1], ...(last ? { to: hit?.id } : { from: hit?.id }) }, tag);
    }, () => setOver(null));
  };

  const onDown = (e: React.PointerEvent) => {
    const t = e.target as HTMLElement;
    // React hands on what happens in a menu opened from here, though it isn't on the canvas.
    if (!root.current!.contains(t) || t.closest('.pnx-canvas-bar,.pnx-canvas-empty button,.writing')) return;
    if (e.pointerType === 'touch') {
      fingers.current.set(e.pointerId, [e.clientX, e.clientY]);
      const up = (x: PointerEvent) => { fingers.current.delete(x.pointerId); if (!fingers.current.size) { window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up); } };
      if (fingers.current.size === 1) { window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up); }
      if (fingers.current.size === 2) {
        // Two fingers move and zoom, whatever the first one had begun.
        stopNow.current?.();
        setDraft(null);
        setMarquee(null);
        setGhost(null);
        setMoving(false);
        const b = root.current!.getBoundingClientRect();
        const c = camera.current;
        const spread = () => { const [p, q] = [...fingers.current.values()] as [P, P]; return { d: Math.hypot(p[0] - q[0], p[1] - q[1]), x: (p[0] + q[0]) / 2 - b.left, y: (p[1] + q[1]) / 2 - b.top }; };
        const a = spread();
        track((m) => {
          if (!fingers.current.has(m.pointerId)) return;
          fingers.current.set(m.pointerId, [m.clientX, m.clientY]);
          if (fingers.current.size < 2) return;
          const n = spread();
          const z = Math.max(0.05, Math.min(8, c.z * (n.d / Math.max(1, a.d))));
          setCam({ z, x: n.x - ((a.x - c.x) / c.z) * z, y: n.y - ((a.y - c.y) / c.z) * z });
        });
        return;
      }
      if (fingers.current.size > 2) return;
    }
    if (writing) (document.activeElement as HTMLElement | null)?.blur();
    focus();
    if (e.button === 2) return;
    e.preventDefault();
    if (e.button === 1 || tool === 'hand' || space.current) return pan(e);
    const p = world(e);
    const grip = t.closest<HTMLElement>('[data-grip]')?.dataset.grip;
    if (grip && picked.length) {
      const [kind, a, b] = grip.split(' ') as [string, string?, string?];
      if (kind === 'turn' && one) return spin(one);
      if (kind === 'join' && one) return connect(one, p);
      if (kind === 'end' && one) return moveEnd(one, a === 'q');
      if (kind === 'size') return one ? resize(one, Number(a), Number(b)) : resizeAll(around(picked.map(boxOf))!, Number(a), Number(b));
    }
    switch (tool) {
      case 'pen': {
        const raw: P[] = [p];
        setDraft(raw);
        return track((m) => {
          for (const x of m.getCoalescedEvents?.() ?? [m]) raw.push(world(x));
          if (!raw.length) return;
          setDraft([...raw]);
        }, () => {
          setDraft(null);
          const made = penItem(raw, ink.s, ink.sw, ink.sw >= 14 ? 0.45 : undefined);
          edit((q) => ({ ...q, items: [...q.items, made] }));
          setSel(new Set());
        });
      }
      case 'eraser': {
        const tag = `#${newId()}`;
        const rub = (x: { clientX: number; clientY: number }) => {
          const id = document.elementFromPoint(x.clientX, x.clientY)?.closest<HTMLElement>('[data-id]')?.dataset.id;
          edit((q) => (id && q.items.some((i) => i.id === id && i.k === 'pen') ? without(q, new Set([id])) : q), tag);
        };
        rub(e);
        return track(rub);
      }
      case 'note': {
        const made = begin('note', [p[0] - 80, p[1] - 80], { w: 160, h: 160, c: 'yellow', t: '' });
        add([made]);
        setTool('select');
        return setWriting(made.id);
      }
      case 'text': {
        const made = begin('text', [p[0], p[1] - 13], { w: 20, h: 26, t: '', auto: 1 });
        add([made], `t${made.id}`);
        setTool('select');
        return setWriting(made.id);
      }
      case 'stamp':
        add([begin('stamp', [p[0] - 24, p[1] - 24], { w: 48, h: 48, t: stamp })]);
        return setSel(new Set());
      case 'line':
        return connect(itemAt(p), p);
      case 'shape':
      case 'frame': {
        const k = tool === 'frame' ? 'frame' : shape;
        const base: Partial<Item> = k === 'frame' ? { t: mode === 'board' ? 'Section' : `Artboard ${frames.length + 1}` } : {};
        const made = begin(k, p, { w: 1, h: 1, ...base });
        const tag = `#${made.id}`;
        let big = false;
        return track((m) => {
          const q = world(m);
          let [w, h] = [q[0] - p[0], q[1] - p[1]];
          if (!big && Math.hypot(w, h) * camera.current.z < 5) return;
          if (!big) add([made], tag);
          big = true;
          if (m.shiftKey) { const d = Math.max(Math.abs(w), Math.abs(h)); [w, h] = [Math.sign(w || 1) * d, Math.sign(h || 1) * d]; }
          patch([made.id], { x: Math.min(p[0], p[0] + w), y: Math.min(p[1], p[1] + h), w: Math.max(4, Math.abs(w)), h: Math.max(4, Math.abs(h)) }, tag);
        }, () => {
          setTool('select');
          const [w, h] = k === 'frame' ? [340, 440] : k === 'rect' ? [170, 100] : [140, 120];
          // A click, with nothing dragged, puts down one of the usual size.
          if (!big) add([{ ...made, x: p[0] - w / 2, y: p[1] - h / 2, w, h }]);
          else if (k === 'frame') edit((q) => ({ ...q, items: [...q.items.filter((i) => i.id === made.id), ...q.items.filter((i) => i.id !== made.id)] }), tag);
        });
      }
      default:
    }
    // Select.
    const id = t.closest<HTMLElement>('[data-id]')?.dataset.id;
    const it = id ? find(id) : undefined;
    if (it && !it.lock) {
      const mine = whole([it.id]);
      const had = sel.has(it.id);
      const alone = had && sel.size === mine.size;
      let next = sel;
      if (e.shiftKey) next = new Set(had ? [...sel].filter((x) => !mine.has(x)) : [...sel, ...mine]);
      else if (!had) next = mine;
      setSel(next);
      if (!next.has(it.id)) return;
      const moved = drag(e, next);
      if (e.pointerType === 'touch' && alone && WORDY.has(it.k)) {
        window.addEventListener('pointerup', () => { if (!moved() && fingers.current.size < 2) write(it.id); }, { once: true });
      }
      return;
    }
    if (e.pointerType === 'touch') {
      setSel(new Set());
      return pan(e);
    }
    const keep = e.shiftKey ? sel : new Set<string>();
    setSel(keep);
    track((m) => {
      const q = world(m);
      const b = { x: Math.min(p[0], q[0]), y: Math.min(p[1], q[1]), w: Math.abs(p[0] - q[0]), h: Math.abs(p[1] - q[1]) };
      setMarquee(b);
      setSel(whole([...keep, ...page.items.filter((i) => {
        if (i.lock || i.hide) return false;
        if (i.k !== 'line') return i.k === 'frame' ? holds(b, boxOf(i)) : touches(b, boxOf(i));
        const [a, z] = lineEnds(i, find);
        return holds(b, { x: Math.min(a[0], z[0]), y: Math.min(a[1], z[1]), w: Math.abs(a[0] - z[0]), h: Math.abs(a[1] - z[1]) });
      }).map((i) => i.id)]));
    }, () => setMarquee(null));
  };
  const onDouble = (e: React.MouseEvent) => {
    if (tool !== 'select' || !root.current!.contains(e.target as Node) || (e.target as HTMLElement).closest('.pnx-canvas-bar,.pnx-canvas-empty,.writing,[data-grip]')) return;
    const it = find((e.target as HTMLElement).closest<HTMLElement>('[data-id]')?.dataset.id ?? '');
    if (it?.lock) return;
    if (it?.k === 'line') setNaming(`line ${it.t ?? ''}`);
    else if (it && WORDY.has(it.k)) write(it.id);
    else if (!it) {
      const p = world(e);
      const made = begin('text', [p[0], p[1] - 13], { w: 20, h: 26, t: '', auto: 1 });
      add([made], `t${made.id}`);
      setWriting(made.id);
    }
  };

  // ── keys ─────────────────────────────────────────────────────────────────
  const onKey = (e: React.KeyboardEvent) => {
    if (e.target !== root.current) return;
    const ctrl = e.ctrlKey || e.metaKey;
    const k = e.key.toLowerCase();
    const stop = () => { e.preventDefault(); e.stopPropagation(); };
    const arrow = ({ arrowup: [0, -1], arrowdown: [0, 1], arrowleft: [-1, 0], arrowright: [1, 0] } as Record<string, P>)[k];
    if (arrow) {
      stop();
      const by = e.shiftKey ? 10 : 1;
      if (sel.size) patch(sel, (i) => (i.lock ? i : { ...i, x: i.x + arrow[0] * by, y: i.y + arrow[1] * by }), 'nudge');
      else if (mode === 'slides') go(at + (arrow[0] || arrow[1]));
      else setCam({ ...camera.current, x: camera.current.x - arrow[0] * 60, y: camera.current.y - arrow[1] * 60 });
      return;
    }
    if (ctrl && !e.altKey) {
      const go2: Record<string, () => void> = {
        z: () => (e.shiftKey ? steps.redo() : steps.undo()), y: steps.redo, s: () => void live.save(), d: () => picked.length && duplicate(), a: () => setSel(new Set(page.items.filter((i) => !i.lock && !i.hide).map((i) => i.id))),
        g: () => picked.length > 1 && group(), b: () => patch(sel, { b: one?.b ? undefined : 1 }), i: () => patch(sel, { i: one?.i ? undefined : 1 }), u: () => patch(sel, { u: one?.u ? undefined : 1 }),
        ']': () => order(true), '[': () => order(false), 0: () => zoomAt(1, size.w / 2, size.h / 2), '=': () => zoomBy(1.25), '+': () => zoomBy(1.25), '-': () => zoomBy(0.8),
      };
      if (go2[k]) { stop(); go2[k]!(); }
      return;
    }
    if (e.altKey) return;
    if (k === ' ') { stop(); space.current = true; return; }
    if (k === 'delete' || k === 'backspace') { if (sel.size) { stop(); remove(); } return; }
    if (k === 'escape') {
      if (tool !== 'select') { stop(); setTool('select'); } else if (sel.size) { stop(); setSel(new Set()); }
      return;
    }
    if (k === 'enter' && one && WORDY.has(one.k)) { stop(); setWriting(one.id); return; }
    if (k === 'tab') {
      // Tab goes from thing to thing, and out at either end.
      const all = page.items.filter((i) => !i.hide);
      const next = one ? all.indexOf(one) + (e.shiftKey ? -1 : 1) : e.shiftKey ? -1 : 0;
      if (all[next]) { stop(); setSel(new Set([all[next]!.id])); } else setSel(new Set());
      return;
    }
    if (k === '!' || (e.shiftKey && e.code === 'Digit1')) { stop(); fit(); return; }
    const to = LETTERS[k];
    if (to && !e.shiftKey && (to !== 'note' || mode !== 'slides') && (to !== 'frame' || mode !== 'slides')) {
      stop();
      if (k === 'r') setShape('rect');
      if (k === 'o') setShape('ellipse');
      setTool(to);
    }
  };

  // ── pages, pictures, pasting ─────────────────────────────────────────────
  const go = (i: number) => {
    if (i < 0 || i >= file.pages.length) return;
    setSel(new Set());
    setWriting(null);
    setPageAt(i);
    if (!fixed) requestAnimationFrame(() => fit(file.pages[i]!));
  };
  const addPicture = async (f: File | undefined, where?: P) => {
    if (!f) return;
    try {
      const src = await pictureFor(f);
      const img = new Image();
      img.src = src;
      await img.decode();
      const k = Math.min(1, (fixed ? fixed[0] * 0.5 : 360) / img.naturalWidth);
      const [w, h] = [img.naturalWidth * k, img.naturalHeight * k];
      const [x, y] = where ?? middle();
      add([begin('image', [x - w / 2, y - h / 2], { w, h, src, name: f.name.replace(/\.[^.]*$/, '') })]);
    } catch {
      setTrouble('That picture could not be read. Try a PNG or a JPEG.');
    }
  };
  const onCopy = (e: React.ClipboardEvent, cut: boolean) => {
    if (e.target !== root.current || !picked.length) return;
    e.preventDefault();
    e.clipboardData.setData(CLIP, JSON.stringify(picked));
    e.clipboardData.setData('text/plain', picked.map((i) => i.t).filter(Boolean).join('\n') || ' ');
    if (cut) remove();
  };
  const onPaste = (e: React.ClipboardEvent) => {
    if (e.target !== root.current) return;
    e.preventDefault();
    const mine = e.clipboardData.getData(CLIP);
    const text = e.clipboardData.getData('text/plain').trim();
    const pic = Array.from(e.clipboardData.files).find((f) => f.type.startsWith('image/'));
    if (mine) {
      const items = readCanvas(JSON.stringify({ items: JSON.parse(mine) })).pages[0]!.items;
      const here = items.some((i) => find(i.id));
      const b = around(items.map(boxOf))!;
      const m = middle();
      add(copies(items, here ? 24 : m[0] - b.x - b.w / 2, here ? 24 : m[1] - b.y - b.h / 2));
    } else if (pic) void addPicture(pic);
    else if (text) {
      const [x, y] = middle();
      if (mode === 'board') add(text.split(/\n{2,}/).slice(0, 40).map((t, n) => begin('note', [x - 80 + (n % 5) * 176, y - 80 + Math.floor(n / 5) * 176], { w: 160, h: 160, c: 'yellow', t })));
      else { const t = { t: text, w: 420, fs: 20 }; add([begin('text', [x - 210, y - 40], { ...t, ...textBox(t) })]); }
    }
  };

  const kit: CanvasKit = { file, at, page, theme, sel, size, set: steps.set, edit, patch, go, select: (ids) => setSel(new Set(ids)), add, focus, fit: () => fitNow.current() };
  useEffect(() => {
    // Something done from the tools: the keys go back to the canvas.
    const t = window.setTimeout(() => {
      const a = document.activeElement;
      if (!writing && (a === document.body || a?.closest('[aria-label="Artifact tools"],[role="menu"],.pnx-canvas-bar'))) focus();
    }, 80);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file]);

  // ── comments ─────────────────────────────────────────────────────────────
  const told = useRef(onPicked);
  told.current = onPicked;
  const chosen = picked.map((i) => i.id).join(' ');
  useEffect(() => {
    if (!picked.length) { told.current?.(null); return; }
    const say = (i: Item) => `${i.k}${i.t ? ` "${i.t.replace(/\s+/g, ' ').slice(0, 60)}"` : ''} (id ${i.id})`;
    const label = picked.length > 1 ? `${picked.length} things` : picked[0]!.t?.split('\n')[0]?.slice(0, 40) || { note: 'Note', text: 'Text', rect: 'Rectangle', ellipse: 'Ellipse', diamond: 'Diamond', tri: 'Triangle', frame: 'Section', pen: 'Drawing', line: 'Line', stamp: picked[0]!.t ?? 'Stamp', image: 'Picture' }[picked[0]!.k];
    told.current?.({ label, what: `${picked.slice(0, 12).map(say).join(', ')} on "${page.name}"`, place: { k: 'item', page: page.id, id: picked[0]!.id } });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- when something else is picked, not while it is dragged
  }, [chosen, page.id]);
  useEffect(() => () => told.current?.(null), []);
  useEffect(() => {
    const p = show?.place;
    const i = p?.k === 'item' ? file.pages.findIndex((x) => x.id === p.page) : -1;
    if (p?.k !== 'item' || i < 0) return;
    if (i !== at) go(i);
    if (file.pages[i]!.items.some((x) => x.id === p.id)) setSel(new Set([p.id]));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once for each time it is asked for
  }, [show?.n]);
  const pins = new Map<string, { id: string; n: number }>();
  for (const r of noted ?? []) if (r.place?.k === 'item' && !r.done && r.place.page === page.id) pins.set(r.place.id, { id: r.id, n: (pins.get(r.place.id)?.n ?? 0) + 1 });

  // ── drawing ──────────────────────────────────────────────────────────────
  const bounds = picked.length ? around(picked.map((i) => { if (i.k !== 'line') return boxOf(i); const [a, b] = lineEnds(i, find); return { x: Math.min(a[0], b[0]), y: Math.min(a[1], b[1]), w: Math.abs(a[0] - b[0]), h: Math.abs(a[1] - b[1]) }; })) : null;
  const screen = (x: number, y: number) => ({ left: x * cam.z + cam.x, top: y * cam.z + cam.y });
  const hold = { onMouseDown: (e: React.MouseEvent) => e.preventDefault() };
  const button = (label: string, icon: JSX.Element, go3: () => void, on = false) => (
    <Tooltip content={label} relationship="label">
      <ToggleButton appearance="subtle" size="small" icon={icon} checked={on} aria-label={label.replace(/ \([^)]*\)$/, '')} {...hold} onClick={go3} />
    </Tooltip>
  );
  const opener = (label: string, icon: JSX.Element) => (
    <MenuTrigger disableButtonEnhancement><Tooltip content={label} relationship="label"><Button appearance="subtle" size="small" icon={icon} aria-label={label} /></Tooltip></MenuTrigger>
  );
  const choose = (t: Tool) => { setTool(t); setSel(new Set()); focus(); };
  const changeSize = (by: number) => patch(sel, (i) => {
    if (!WORDY.has(i.k)) return i;
    const next = { ...i, fs: Math.max(6, Math.min(400, Math.round(sizeOf(i) + by * Math.max(1, Math.round(sizeOf(i) / 12))))) };
    return i.k === 'text' ? { ...next, ...textBox(next) } : next;
  }, 'fs');
  const wordy = picked.some((i) => WORDY.has(i.k));
  const filled = picked.some((i) => ['note', 'rect', 'ellipse', 'diamond', 'tri', 'frame'].includes(i.k));
  const lined = picked.some((i) => ['line', 'pen', 'rect', 'ellipse', 'diamond', 'tri', 'frame'].includes(i.k));
  const lines = picked.filter((i) => i.k === 'line');
  const barTop = bounds ? bounds.y * cam.z + cam.y - (one && one.k !== 'line' ? 84 : 60) : 0;
  const barStyle = bounds && { left: Math.max(8, Math.min((bounds.x + bounds.w / 2) * cam.z + cam.x - barWide / 2, size.w - barWide - 8)), top: barTop > 6 ? barTop : Math.min(size.h - 120, (bounds.y + bounds.h) * cam.z + cam.y + 36) };
  const selMenu = (
    <>
      {onRemark && <MenuItem icon={<PnxComment />} onClick={onRemark}>Comment</MenuItem>}
      <MenuItem icon={<PnxCopy />} secondaryContent={keyHint(['Ctrl', 'D'])} onClick={() => duplicate()}>Duplicate</MenuItem>
      <MenuItem icon={<PnxArrowUp />} secondaryContent={keyHint(['Ctrl', ']'])} onClick={() => order(true)}>Bring to front</MenuItem>
      <MenuItem icon={<PnxArrowDown />} secondaryContent={keyHint(['Ctrl', '['])} onClick={() => order(false)}>Send to back</MenuItem>
      {picked.length > 1 && <MenuItem secondaryContent={keyHint(['Ctrl', 'G'])} onClick={group}>{picked.every((i) => i.g && i.g === picked[0]!.g) ? 'Ungroup' : 'Group'}</MenuItem>}
      <Menu>
        <MenuTrigger disableButtonEnhancement><MenuItem icon={<PnxAlignLeft />}>Line up</MenuItem></MenuTrigger>
        <MenuPopover><MenuList>
          {([['l', 'Left edges'], ['c', 'Centres, across'], ['r', 'Right edges'], ['t', 'Top edges'], ['m', 'Middles, down'], ['b', 'Bottom edges']] as const).map(([v, label]) => <MenuItem key={v} onClick={() => place(v)}>{label}</MenuItem>)}
          {picked.length > 2 && <><MenuDivider /><MenuItem onClick={() => place('across')}>Space out across</MenuItem><MenuItem onClick={() => place('down')}>Space out down</MenuItem></>}
        </MenuList></MenuPopover>
      </Menu>
      <MenuItem icon={<PnxLock />} onClick={() => { patch(sel, { lock: 1 }); setSel(new Set()); }}>Lock</MenuItem>
      <MenuDivider />
      <MenuItem icon={<PnxDelete />} onClick={() => remove()}>Delete</MenuItem>
    </>
  );
  const locked = page.items.some((i) => i.lock);
  const tools = (
    <>
      {button(`Select (${'V'})`, <PnxCursor />, () => choose('select'), tool === 'select')}
      {button(`Move around (${'H'})`, <PnxHand />, () => choose('hand'), tool === 'hand')}
      <span className={s.rule} />
      {button(`Text (${'T'})`, <PnxTextT />, () => choose('text'), tool === 'text')}
      {mode === 'design' && button(`Artboard (${'F'})`, <PnxFrame />, () => choose('frame'), tool === 'frame')}
      {mode !== 'slides' && button(`Sticky note (${'N'})`, <PnxNote />, () => choose('note'), tool === 'note')}
      {button(`Pen (${'P'})`, <PnxEdit />, () => choose('pen'), tool === 'pen' || tool === 'eraser')}
      <Menu positioning="above-start" checkedValues={{ shape: tool === 'shape' ? [shape] : [] }}>
        <MenuTrigger disableButtonEnhancement><Tooltip content="Shapes" relationship="label"><ToggleButton appearance="subtle" size="small" checked={tool === 'shape'} icon={<PnxSquare />} aria-label="Shapes" /></Tooltip></MenuTrigger>
        <MenuPopover><MenuList>
          {SHAPES.map((x) => <MenuItemRadio key={x.k} name="shape" value={x.k} onClick={() => { setShape(x.k); choose('shape'); }}>{x.label}</MenuItemRadio>)}
        </MenuList></MenuPopover>
      </Menu>
      {button(`Connector (${'L'})`, <PnxConnector />, () => choose('line'), tool === 'line')}
      {mode === 'board' && (
        <Menu positioning="above">
          <MenuTrigger disableButtonEnhancement><Tooltip content="Stamps" relationship="label"><ToggleButton appearance="subtle" size="small" checked={tool === 'stamp'} icon={<PnxEmoji />} aria-label="Stamps" /></Tooltip></MenuTrigger>
          <MenuPopover><div className={s.stamps}>{STAMPS.map((x) => <MenuItem key={x} className={s.stampBtn} aria-label={`Stamp ${x}`} onClick={() => { setStamp(x); choose('stamp'); }}>{x}</MenuItem>)}</div></MenuPopover>
        </Menu>
      )}
      <Menu positioning="above-start">
        {opener('More', <PnxMore />)}
        <MenuPopover><MenuList>
          <MenuItem icon={<PnxUndo />} secondaryContent={keyHint(['Ctrl', 'Z'])} disabled={!steps.canUndo} onClick={steps.undo}>Undo</MenuItem>
          <MenuItem icon={<PnxRedo />} secondaryContent={keyHint(['Ctrl', 'Y'])} disabled={!steps.canRedo} onClick={steps.redo}>Redo</MenuItem>
          <MenuDivider />
          <MenuItem icon={<PnxImage />} onClick={() => files.current?.click()}>Picture</MenuItem>
          {mode === 'board' && <MenuItem icon={<PnxFrame />} onClick={() => choose('frame')}>Section</MenuItem>}
          {mode === 'board' && (
            <Menu>
              <MenuTrigger disableButtonEnhancement><MenuItem icon={<PnxAdd />}>Ready-made board</MenuItem></MenuTrigger>
              <MenuPopover><MenuList>{TEMPLATES.map((t) => <MenuItem key={t.name} onClick={() => useTemplate(t)}>{t.name}</MenuItem>)}</MenuList></MenuPopover>
            </Menu>
          )}
          {props.more?.(kit)}
          {locked && <MenuItem icon={<PnxLockOpen />} onClick={() => edit((p) => ({ ...p, items: p.items.map((i) => (i.lock ? clean({ ...i, lock: undefined }) : i)) }))}>Unlock everything</MenuItem>}
        </MenuList></MenuPopover>
      </Menu>
    </>
  );
  /** Put to the right of what is there already, and shown. */
  function useTemplate(t: (typeof TEMPLATES)[number]) {
    const made = t.make();
    const b = around(page.items.map(boxOf));
    const m = around(made.map(boxOf))!;
    const put = b ? copies(made, b.x + b.w + 80 - m.x, b.y - m.y) : made;
    edit((p) => ({ ...p, items: [...p.items, ...put] }));
    setSel(new Set());
    requestAnimationFrame(() => fit({ ...page, items: put }));
  }
  const blank = !page.items.length && tool === 'select' && !writing && !ghost;
  const grid = mode === 'board' ? { backgroundSize: `${48 * cam.z}px ${48 * cam.z}px`, backgroundPosition: `${cam.x}px ${cam.y}px` } : undefined;

  return (
    <div
      className={s.root}
      onKeyDown={(e) => {
        // Undo works from the layers and the slides too, not only with the keys on the canvas.
        const k = e.key.toLowerCase();
        // Just after a colour is picked the keys are still on its button: a shortcut then is meant for what is picked.
        if (!e.defaultPrevented && (e.target as HTMLElement).closest('.pnx-canvas-bar button') && (e.ctrlKey || e.metaKey || k === 'delete' || k === 'backspace')) {
          focus();
          onKey(e as React.KeyboardEvent<HTMLDivElement>);
          e.stopPropagation();
          return;
        }
        if (e.defaultPrevented || !(e.ctrlKey || e.metaKey) || (k !== 'z' && k !== 'y') || (e.target as HTMLElement).closest('input,textarea,[contenteditable]')) return;
        e.preventDefault();
        e.stopPropagation();
        if (k === 'y' || e.shiftKey) steps.redo(); else steps.undo();
      }}
    >
      <div className="pnx-canvas-row"><div className="pnx-canvas-in">
        {props.left?.(kit)}
        <div
          ref={root} className={`pnx-canvas${mode === 'board' ? ' grid' : ''}`} data-tool={space.current ? 'hand' : tool} style={grid} tabIndex={0} role="application" aria-label={`${title}, ${page.name}`} aria-describedby={`${props.id}-said`}
          onPointerDown={onDown} onDoubleClick={onDouble} onKeyDown={onKey} onKeyUp={(e) => { if (e.key === ' ') space.current = false; }} onBlur={() => { space.current = false; }}
          onCopy={(e) => onCopy(e, false)} onCut={(e) => onCopy(e, true)} onPaste={onPaste}
          onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); e.stopPropagation(); void addPicture(Array.from(e.dataTransfer.files).find((f) => f.type.startsWith('image/')), world(e)); }}
          onContextMenu={(e) => {
            if (!root.current!.contains(e.target as Node) || (e.target as HTMLElement).closest('.writing')) return;
            e.preventDefault();
            const it = find((e.target as HTMLElement).closest<HTMLElement>('[data-id]')?.dataset.id ?? '');
            if (it && !sel.has(it.id)) setSel(whole([it.id]));
            if (it?.lock) { patch([it.id], { lock: undefined }); return; }
            if (it) setMenu({ x: e.clientX, y: e.clientY });
          }}
        >
          <div className="pnx-world" style={{ transform: `translate(${cam.x}px, ${cam.y}px) scale(${cam.z})`, '--z': cam.z } as React.CSSProperties}>
            {fixed && <div className="pnx-sheet-page" style={{ width: fixed[0], height: fixed[1], background: paint(page.bg, theme, theme!.bg) }} />}
            {page.items.map((it) => {
              if (it.k !== 'line') return <CanvasItem key={it.id} it={it} theme={themeFor(it)} writing={writing === it.id} onText={onText} onDone={onDone} />;
              const [a, b] = lineEnds(it, find);
              return <CanvasLine key={it.id} it={it} theme={themeFor({ ...it, x: a[0], y: a[1], w: b[0] - a[0], h: b[1] - a[1] })} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} />;
            })}
            {ghost && (() => { const [a, b] = lineEnds(ghost, find); return <CanvasLine it={ghost} theme={theme} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} />; })()}
            {draft && <svg className="cl"><path d={draft.length > 1 ? `M${draft.map((q) => q.join(' ')).join('L')}` : linePath([draft[0]!, draft[0]!], false)} fill="none" stroke={paint(ink.s, theme, 'currentColor')} strokeWidth={ink.sw} strokeLinecap="round" strokeLinejoin="round" opacity={ink.sw >= 14 ? 0.45 : 1} /></svg>}
          </div>

          {/* Over the world, in screen sizes: what is picked stays as easy to hold however far out you are. */}
          <svg className="pnx-over" aria-hidden="true">
            <g transform={`translate(${cam.x} ${cam.y}) scale(${cam.z})`} fill="none" stroke="var(--pnx-main, #8e95e1)" strokeWidth={1.5}>
              {picked.filter((i) => i.k !== 'line' && writing !== i.id).map((i) => <rect key={i.id} x={i.x} y={i.y} width={i.w} height={i.h} transform={i.r ? `rotate(${i.r} ${i.x + i.w / 2} ${i.y + i.h / 2})` : undefined} strokeWidth={picked.length > 1 ? 1 : 1.5} />)}
              {picked.length > 1 && bounds && <rect x={bounds.x} y={bounds.y} width={bounds.w} height={bounds.h} />}
              {over && find(over) && (() => { const b = boxOf(find(over)!); return <rect x={b.x - 4} y={b.y - 4} width={b.w + 8} height={b.h + 8} strokeWidth={2.5} rx={4} />; })()}
              {marquee && <rect x={marquee.x} y={marquee.y} width={marquee.w} height={marquee.h} fill="color-mix(in srgb, var(--pnx-main, #8e95e1) 14%, transparent)" strokeWidth={1} />}
              {guides.map((g, n) => (g.x !== undefined ? <line key={n} x1={g.x} x2={g.x} y1={g.a} y2={g.b} stroke="#e5646a" strokeWidth={1} /> : <line key={n} y1={g.y} y2={g.y} x1={g.a} x2={g.b} stroke="#e5646a" strokeWidth={1} />))}
            </g>
          </svg>
          {tool === 'select' && !moving && !marquee && !writing && one && one.k !== 'line' && !one.lock && (() => {
            const c: P = [one.x + one.w / 2, one.y + one.h / 2];
            const r = ((one.r ?? 0) * Math.PI) / 180;
            const spot = (x: number, y: number, out = 0) => {
              const [lx, ly] = [x * (one.w / 2 + out / cam.z), y * (one.h / 2 + out / cam.z)];
              return screen(c[0] + lx * Math.cos(r) - ly * Math.sin(r), c[1] + lx * Math.sin(r) + ly * Math.cos(r));
            };
            const small = Math.min(one.w, one.h) * cam.z < 34;
            return (
              <>
                {GRIPS.filter(([x, y]) => (one.k === 'text' ? x !== 0 : true) && (!small || (x && y))).map(([x, y]) => <span key={`${x}${y}`} className="pnx-grip" data-grip={`size ${x} ${y}`} style={{ ...spot(x, y), cursor: CURSOR[(GRIPS.findIndex((g) => g[0] === x && g[1] === y) + Math.round((one.r ?? 0) / 45)) % 4] }} />)}
                <span className="pnx-grip dot" data-grip="turn" title="Turn" style={{ ...spot(0, -1, 26), cursor: 'grab' }} />
                {mode !== 'slides' && ['note', 'rect', 'ellipse', 'diamond', 'tri'].includes(one.k) && !small && ([[1, 0], [0, 1], [-1, 0]] as const).map(([x, y]) => <span key={`j${x}${y}`} className="pnx-grip join" data-grip="join" title="Drag to connect" style={spot(x, y, 20)} />)}
              </>
            );
          })()}
          {tool === 'select' && !moving && one?.k === 'line' && lineEnds(one, find).map((p, n) => <span key={n} className="pnx-grip dot" data-grip={`end ${n ? 'q' : 'p'}`} style={{ ...screen(p[0], p[1]), cursor: 'move' }} />)}
          {tool === 'select' && !moving && !marquee && picked.length > 1 && bounds && ([[-1, -1], [1, -1], [1, 1], [-1, 1]] as const).map(([x, y], n) => <span key={n} className="pnx-grip" data-grip={`size ${x} ${y}`} style={{ ...screen(bounds.x + (bounds.w * (x + 1)) / 2, bounds.y + (bounds.h * (y + 1)) / 2), cursor: CURSOR[n % 2 ? 2 : 0] }} />)}

          {!moving && page.items.map((i) => {
            const pin = pins.get(i.id);
            if (!pin || i.hide) return null;
            const b = i.k === 'line' ? (() => { const [p, q] = lineEnds(i, find); return { x: (p[0] + q[0]) / 2, y: (p[1] + q[1]) / 2, w: 0 }; })() : i;
            return <button key={`pin${i.id}`} type="button" className="pnx-pin" style={screen(b.x + b.w, b.y)} aria-label={`${pin.n === 1 ? '1 comment' : `${pin.n} comments`} on ${i.t?.slice(0, 40) || 'this'}`} onPointerDown={(e) => e.stopPropagation()} onClick={(e) => { e.stopPropagation(); onNoted?.(pin.id); }}>{pin.n}</button>;
          })}
          {barStyle && !moving && !marquee && tool === 'select' && (
            <div className="pnx-canvas-bar" ref={(b) => { if (b && Math.abs(b.offsetWidth - barWide) > 1) setBarWide(b.offsetWidth); }} style={barStyle} role="toolbar" aria-label="What is picked">
              {filled && <Colour label="Fill" now={one?.c ?? (one?.k === 'note' ? 'yellow' : undefined)} theme={theme} onPick={(c, tag) => patch(sel, (i) => (i.k === 'line' || i.k === 'pen' || i.k === 'text' ? i : { ...i, c }), tag && `c${tag}`)} />}
              {lined && <Colour label="Line" ring now={one?.s} theme={theme} onPick={(c, tag) => patch(sel, (i) => (i.k === 'text' || i.k === 'note' ? i : { ...i, s: c }), tag && `s${tag}`)} />}
              {lined && <Menu positioning="above" checkedValues={{ sw: [String(one?.sw ?? 2)], ar: [String(one?.ar ?? 1)], bend: one?.bend ? ['1'] : ['0'], dash: one?.dash ? ['1'] : ['0'] }}>
                {opener('Line style', <PnxLine />)}
                <MenuPopover><MenuList>
                  {[['1', 'Thin'], ['2', 'Regular'], ['4', 'Thick'], ['8', 'Heavy']].map(([v, l]) => <MenuItemRadio key={v} name="sw" value={v!} onClick={() => patch(sel, { sw: Number(v) })}>{l}</MenuItemRadio>)}
                  <MenuDivider />
                  <MenuItemRadio name="dash" value="0" onClick={() => patch(sel, { dash: undefined })}>Solid</MenuItemRadio>
                  <MenuItemRadio name="dash" value="1" onClick={() => patch(sel, { dash: 1 })}>Dashed</MenuItemRadio>
                  {lines.length > 0 && <>
                    <MenuDivider />
                    {[['0', 'No arrow'], ['1', 'Arrow'], ['2', 'Arrows at both ends']].map(([v, l]) => <MenuItemRadio key={v} name="ar" value={v!} onClick={() => patch(sel, { ar: Number(v) as 0 | 1 | 2 })}>{l}</MenuItemRadio>)}
                    <MenuDivider />
                    <MenuItemRadio name="bend" value="0" onClick={() => patch(sel, { bend: undefined })}>Straight</MenuItemRadio>
                    <MenuItemRadio name="bend" value="1" onClick={() => patch(sel, { bend: 1 })}>With corners</MenuItemRadio>
                  </>}
                </MenuList></MenuPopover>
              </Menu>}
              {lines.length === 1 && one && button('Label', <PnxTextT />, () => setNaming(`line ${one.t ?? ''}`))}
              {wordy && <>
                <Colour label="Text colour" none={false} now={one?.ink} theme={theme} icon={<span style={{ color: one?.ink ? paint(one.ink, theme) : undefined, display: 'grid' }}><PnxTextT /></span>} onPick={(c, tag) => patch(sel, { ink: c }, tag && `i${tag}`)} />
                {button('Smaller', <PnxMinus />, () => changeSize(-1))}
                <span className={s.num} style={{ textAlign: 'center', fontSize: 12 }}>{one ? Math.round(sizeOf(one)) : '–'}</span>
                {button('Larger', <PnxAdd />, () => changeSize(1))}
                {button(`Bold (${keyHint(['Ctrl', 'B'])})`, <PnxBold />, () => patch(sel, { b: picked[0]!.b ? undefined : 1 }), !!one?.b)}
                {button(`Italic (${keyHint(['Ctrl', 'I'])})`, <PnxItalic />, () => patch(sel, { i: picked[0]!.i ? undefined : 1 }), !!one?.i)}
                <Menu positioning="above" checkedValues={{ a: one?.a ? [one.a] : [] }}>
                  {opener('Align text', one?.a === 'r' ? <PnxAlignRight /> : one?.a === 'l' ? <PnxAlignLeft /> : <PnxAlignCenter />)}
                  <MenuPopover><MenuList>
                    {([['l', 'Left', <PnxAlignLeft key="l" />], ['c', 'Centre', <PnxAlignCenter key="c" />], ['r', 'Right', <PnxAlignRight key="r" />]] as const).map(([v, l, icon]) => <MenuItemRadio key={v} name="a" value={v} icon={icon} onClick={() => patch(sel, { a: v })}>{l}</MenuItemRadio>)}
                    <MenuDivider />
                    {([['t', 'Top'], ['m', 'Middle'], ['b', 'Bottom']] as const).map(([v, l]) => <MenuItem key={v} onClick={() => patch(sel, { v })}>{l}</MenuItem>)}
                    <MenuDivider />
                    {([['sans', 'Plain'], ['serif', 'Serif'], ['mono', 'Typewriter'], ['hand', 'Handwriting']] as const).map(([v, l]) => <MenuItem key={v} onClick={() => patch(sel, (i) => { const n = { ...i, font: v }; return i.k === 'text' ? { ...n, ...textBox(n) } : n; })}>{l}</MenuItem>)}
                  </MenuList></MenuPopover>
                </Menu>
              </>}
              <Menu positioning="above-end">{opener('More for this', <PnxMore />)}<MenuPopover><MenuList>{selMenu}</MenuList></MenuPopover></Menu>
              {button('Delete', <PnxDelete />, () => remove())}
            </div>
          )}
          {(tool === 'pen' || tool === 'eraser') && (
            <div className="pnx-canvas-bar" style={{ left: '50%', bottom: 62, transform: 'translateX(-50%)' }} role="toolbar" aria-label="Pen">
              {['ink', 'red', 'orange', 'green', 'blue', 'purple'].map((c) => <Button key={c} appearance={ink.s === c && tool === 'pen' ? 'secondary' : 'subtle'} size="small" aria-label={c === 'ink' ? 'Plain ink' : c} aria-pressed={ink.s === c} icon={<span style={{ width: 14, height: 14, borderRadius: '50%', background: paint(c, theme, 'currentColor') }} />} onClick={() => { setInk({ ...ink, s: c }); setTool('pen'); focus(); }} />)}
              <span className={s.rule} />
              {([[2, 'Fine'], [3, 'Medium'], [6, 'Thick'], [16, 'Highlighter']] as const).map(([sw, l]) => <Button key={sw} appearance={ink.sw === sw && tool === 'pen' ? 'secondary' : 'subtle'} size="small" aria-label={l} title={l} aria-pressed={ink.sw === sw} icon={<span style={{ width: 16, height: Math.min(sw, 10), borderRadius: 5, background: 'currentColor', opacity: sw === 16 ? 0.45 : 1 }} />} onClick={() => { setInk({ ...ink, sw }); setTool('pen'); focus(); }} />)}
              <span className={s.rule} />
              {button('Eraser (E)', <PnxStrike />, () => choose('eraser'), tool === 'eraser')}
            </div>
          )}
          {blank && (props.empty ? props.empty(kit) : (
            <div className="pnx-canvas-empty">
              <span className={s.strong}>Nothing here yet</span>
              <span className={s.tip}>{onAsk ? 'Start from one of these, or ask Primnox to set one up.' : 'Start from one of these.'}</span>
              <div className="picks">
                {TEMPLATES.map((t) => <button key={t.name} type="button" className="pick" title={t.hint} onClick={() => useTemplate(t)}><span><img alt="" src={svgDataUrl(svgOf({ v: 1, pages: [{ id: '1', name: '', items: t.make() }] }, 0, { ink: '#a9adbb' }))} /></span><span>{t.name}</span></button>)}
              </div>
            </div>
          ))}
          <span id={`${props.id}-said`} className={s.sr} role="status">{one ? `${one.k === 'rect' ? 'Shape' : one.k}${one.t ? `, ${one.t}` : ''}` : picked.length ? `${picked.length} picked` : ''}</span>
        </div>
      </div></div>
      {props.under?.(kit)}

      {bar && createPortal(tools, bar)}
      {note && createPortal(
        <span className={s.second}>
          <PagesMenu
            pages={file.pages} at={at} one={mode === 'slides' ? 'slide' : 'page'} onGo={go} onRename={() => setNaming(page.name)}
            onAdd={() => { steps.set((f) => ({ ...f, pages: [...f.pages, { id: newId(), name: `${mode === 'slides' ? 'Slide' : 'Page'} ${f.pages.length + 1}`, items: [] }] })); setSel(new Set()); setPageAt(file.pages.length); }}
            onCopy={() => { steps.set((f) => { const p = { ...page, id: newId(), name: `${page.name} (copy)`, items: copies(page.items, 0, 0) }; return { ...f, pages: [...f.pages.slice(0, at + 1), p, ...f.pages.slice(at + 1)] }; }); setPageAt(at + 1); setSel(new Set()); }}
            onDelete={() => { steps.set((f) => ({ ...f, pages: f.pages.filter((_, i) => i !== at) })); go(Math.max(0, at - 1)); }}
          />
          <Menu positioning="below-start">
            <MenuTrigger disableButtonEnhancement><Button appearance="subtle" size="small" className={mergeClasses(s.num, s.roomy)} aria-label={`Zoom ${Math.round(cam.z * 100)}%`}>{`${Math.round(cam.z * 100)}%`}</Button></MenuTrigger>
            <MenuPopover><MenuList>
              <MenuItem secondaryContent={keyHint(['Ctrl', '+'])} onClick={() => zoomBy(1.25)}>Zoom in</MenuItem>
              <MenuItem secondaryContent={keyHint(['Ctrl', '-'])} onClick={() => zoomBy(0.8)}>Zoom out</MenuItem>
              <MenuItem secondaryContent={keyHint(['Ctrl', '0'])} onClick={() => zoomAt(1, size.w / 2, size.h / 2)}>Full size</MenuItem>
              <MenuItem onClick={() => fit()}>Show everything</MenuItem>
            </MenuList></MenuPopover>
          </Menu>
          {mode === 'board' && <Timer />}
          {props.second?.(kit)}
          <SavedNote state={live.state} />
        </span>, note)}
      {problems && createPortal(<>{problem}{trouble && <div role="alert" style={{ padding: '8px 12px' }}>{trouble} <Button size="small" onClick={() => setTrouble('')}>OK</Button></div>}</>, problems)}
      <input ref={files} type="file" accept="image/*" hidden aria-label="Choose a picture" onChange={(e) => { void addPicture(e.target.files?.[0]); e.target.value = ''; }} />
      {menu && (
        <Menu open onOpenChange={(_, d) => { if (!d.open) { setMenu(null); focus(); } }} positioning={{ target: { getBoundingClientRect: () => new DOMRect(menu.x, menu.y, 0, 0) }, position: 'below', align: 'start' }}>
          <MenuTrigger disableButtonEnhancement><span /></MenuTrigger>
          <MenuPopover><MenuList>{selMenu}</MenuList></MenuPopover>
        </Menu>
      )}
      {naming !== null && (
        <Dialog open onOpenChange={(_, d) => { if (!d.open) setNaming(null); }}>
          <DialogSurface style={{ maxWidth: 380 }}>
            <form onSubmit={(e) => {
              e.preventDefault();
              const line = naming.startsWith('line ');
              const t = (line ? naming.slice(5) : naming).trim();
              if (line && one) patch([one.id], { t: t || undefined });
              else if (!line && t) steps.set((f) => withPage(f, at, (p) => ({ ...p, name: t.slice(0, 60) })));
              setNaming(null);
            }}>
              <DialogBody>
                <DialogTitle>{naming.startsWith('line ') ? 'Label' : 'Rename'}</DialogTitle>
                <DialogContent><Input autoFocus style={{ width: '100%' }} aria-label={naming.startsWith('line ') ? 'Words on the line' : 'Name'} value={naming.startsWith('line ') ? naming.slice(5) : naming} onChange={(_, d) => setNaming(naming.startsWith('line ') ? `line ${d.value}` : d.value)} /></DialogContent>
                <DialogActions><Button onClick={() => setNaming(null)}>Cancel</Button><Button appearance="primary" type="submit">Save</Button></DialogActions>
              </DialogBody>
            </form>
          </DialogSurface>
        </Dialog>
      )}
    </div>
  );
}

/** Without what was set to nothing, so the file doesn't fill up with it. */
function clean(i: Item): Item {
  for (const k of Object.keys(i) as (keyof Item)[]) if (i[k] === undefined) delete i[k];
  return i;
}
