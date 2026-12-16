/* Colours and charts, shared by the three readers. The same answers as the desktop's
 * backend/primnox2/assets/office_view.py: tests/webOffice.test.ts holds them together. */
import type { ChartData } from '../../app/viewer/ChartView';
import { all, att, kid, kids, num, parse } from './zip';

const MAX_POINTS = 60;
const hex2 = (n: number) => Math.round(Math.max(0, Math.min(255, n))).toString(16).padStart(2, '0').toUpperCase();

/** PowerPoint's "lighter 40%": the lightness is scaled, then raised. */
export function mix(hex: string, mod: number, off: number): string {
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255) as [number, number, number];
  const hi = Math.max(r, g, b);
  const lo = Math.min(r, g, b);
  const d = hi - lo;
  let l = (hi + lo) / 2;
  const s = d === 0 ? 0 : l <= 0.5 ? d / (hi + lo) : d / (2 - hi - lo);
  const h = d === 0 ? 0 : ((hi === r ? (g - b) / d : hi === g ? 2 + (b - r) / d : 4 + (r - g) / d) / 6 + 1) % 1;
  l = Math.max(0, Math.min(1, l * mod + off));
  const m2 = l <= 0.5 ? l * (1 + s) : l + s - l * s;
  const m1 = 2 * l - m2;
  const part = (at: number) => {
    const t = ((at % 1) + 1) % 1;
    return t < 1 / 6 ? m1 + (m2 - m1) * t * 6 : t < 0.5 ? m2 : t < 2 / 3 ? m1 + (m2 - m1) * (2 / 3 - t) * 6 : m1;
  };
  return [h + 1 / 3, h, h - 1 / 3].map((t) => hex2(part(t) * 255)).join('');
}

const NAMED: Record<string, string> = { tx1: 'dk1', bg1: 'lt1', tx2: 'dk2', bg2: 'lt2' };

/** The twelve named colours and two typefaces everything else refers to. */
export class Theme {
  colours: Record<string, string> = {
    dk1: '000000', lt1: 'FFFFFF', dk2: '44546A', lt2: 'E7E6E6', accent1: '4472C4', accent2: 'ED7D31', accent3: 'A5A5A5',
    accent4: 'FFC000', accent5: '5B9BD5', accent6: '70AD47', hlink: '0563C1', folHlink: '954F72',
  };
  major: string | null = null;
  minor: string | null = null;
  /** A dark template swaps which is paper and which is ink, on its master. */
  map: Record<string, string> = NAMED;

  constructor(part?: string | null, clrMap?: Element | null) {
    const root = part ? parse(part) : null;
    for (const el of kids(all(root, 'clrScheme')[0])) {
      const inner = el.children[0];
      const value = inner && (inner.localName === 'srgbClr' ? att(inner, 'val') : att(inner, 'lastClr'));
      if (value) this.colours[el.localName] = value.toUpperCase();
    }
    this.major = att(kid(all(root, 'majorFont')[0], 'latin'), 'typeface') || null;
    this.minor = att(kid(all(root, 'minorFont')[0], 'latin'), 'typeface') || null;
    if (clrMap) this.map = { ...NAMED, ...Object.fromEntries(['tx1', 'bg1', 'tx2', 'bg2'].map((k) => [k, att(clrMap, k) ?? NAMED[k]!])) };
  }

  get ink(): string {
    return `#${this.colours[this.map.tx1!] ?? '000000'}`;
  }

  /** CSS colour for an element holding <a:srgbClr> or <a:schemeClr>. */
  colour(el: Element | null | undefined): string | null {
    const c = kids(el).find((x) => ['srgbClr', 'schemeClr', 'sysClr', 'prstClr'].includes(x.localName));
    if (!c) return null;
    const val = att(c, 'val') ?? '';
    let value: string | null | undefined =
      c.localName === 'srgbClr' ? val : c.localName === 'sysClr' ? att(c, 'lastClr') : c.localName === 'prstClr' ? ({ white: 'FFFFFF', black: '000000' }[val] ?? '808080') : this.colours[this.map[val] ?? val];
    if (!value || !/^[0-9a-f]{6}$/i.test(value)) return null;
    const pct = (tag: string, or: number) => {
      const found = kid(c, tag);
      return found ? num(att(found, 'val')) / 100000 : or;
    };
    const mod = pct('lumMod', 1);
    const off = pct('lumOff', 0);
    if (mod !== 1 || off) value = mix(value, mod, off);
    const shade = pct('shade', 1);
    const tint = pct('tint', 1);
    if (shade !== 1 || tint !== 1) value = [0, 2, 4].map((i) => hex2(parseInt(value!.slice(i, i + 2), 16) * shade * tint + 255 * (1 - tint))).join('');
    const alpha = pct('alpha', 1);
    if (alpha >= 0.999) return `#${value.toUpperCase()}`;
    return `rgba(${[0, 2, 4].map((i) => parseInt(value!.slice(i, i + 2), 16)).join(',')},${Number(alpha.toPrecision(3))})`;
  }

  /** A CSS background for a shape's or background's properties: one colour or a gradient. */
  fill(props: Element | null | undefined): string | null {
    if (!props || kid(props, 'noFill')) return null;
    const solid = kid(props, 'solidFill');
    if (solid) return this.colour(solid);
    const grad = kid(props, 'gradFill');
    if (!grad) return null;
    const stops = all(grad, 'gs')
      .map((g) => [num(att(g, 'pos')) / 1000, this.colour(g)] as const)
      .filter((s): s is readonly [number, string] => !!s[1])
      .sort((a, b) => a[0] - b[0]);
    const lin = kid(grad, 'lin');
    const angle = lin ? num(att(lin, 'ang')) / 60000 + 90 : 180;
    return stops.length > 1 ? `linear-gradient(${angle}deg, ${stops.map(([p, c]) => `${c} ${p}%`).join(', ')})` : null;
  }
}

/** The numbers behind a range, for a chart that kept no copy of its own. */
export type Range = (ref: string) => (string | number | null)[];

const KINDS: Record<string, ChartData['kind']> = { lineChart: 'line', radarChart: 'line', pieChart: 'pie', doughnutChart: 'doughnut', ofPieChart: 'pie', areaChart: 'area', scatterChart: 'scatter', bubbleChart: 'scatter', stockChart: 'line' };

/** `fresh`: from the cells themselves, not the copy the chart keeps, which is old once one is edited. */
export function chartOf(root: Element | null, theme: Theme, range?: Range, fresh = false): ChartData | null {
  const area = kid(root, 'chart/plotArea');
  const plots = kids(area).filter((p) => /Chart$/.test(p.localName));
  if (!plots.length) return null;
  const kindOf = (p: Element): ChartData['kind'] => KINDS[p.localName.replace('3D', '')] ?? (att(kid(p, 'barDir'), 'val') === 'bar' ? 'bar' : 'column');
  const main = plots.find((p) => kindOf(p) !== 'line') ?? plots[0]!;
  const kind = kindOf(main);
  const axes = (p: Element) => kids(p, 'axId').map((a) => att(a, 'val')).join();
  // A cached point names its place: the ones left out are gaps.
  const points = (el: Element | null): (string | number | null)[] => {
    const link = fresh && range ? kid(el, 'numRef/f')?.textContent ?? kid(el, 'strRef/f')?.textContent : null;
    const now = link ? range!(link).slice(0, MAX_POINTS) : [];
    if (now.some((v) => v !== null)) return now;
    const cache = kid(el, 'numRef/numCache') ?? kid(el, 'strRef/strCache') ?? kid(el, 'numLit') ?? kid(el, 'strLit') ?? kid(el, 'multiLvlStrRef/multiLvlStrCache');
    const from = cache?.localName === 'multiLvlStrCache' ? kid(cache, 'lvl') : cache;
    const pts = kids(from, 'pt');
    if (!pts.length) {
      const ref = kid(el, 'numRef/f')?.textContent ?? kid(el, 'strRef/f')?.textContent;
      return ref && range ? range(ref).slice(0, MAX_POINTS) : [];
    }
    const n = Math.min(MAX_POINTS, Math.max(num(att(kid(cache, 'ptCount'), 'val')), ...pts.map((p) => num(att(p, 'idx')) + 1)));
    const out: (string | null)[] = Array.from({ length: n }, () => null);
    for (const p of pts) if (num(att(p, 'idx')) < n) out[num(att(p, 'idx'))] = kid(p, 'v')?.textContent ?? null;
    return out;
  };
  const asNumber = (v: string | number | null) => (v === null || v === '' || !Number.isFinite(Number(v)) ? null : Number(v));
  const series: ChartData['series'] = [];
  let cats: string[] = [];
  let fmt = '';
  for (const plot of plots) {
    const shape = kindOf(plot);
    for (const s of kids(plot, 'ser')) {
      if (!cats.length) cats = points(kid(s, 'cat')).map((c) => String(c ?? ''));
      const values = points(kid(s, 'val') ?? kid(s, 'yVal')).map(asNumber);
      const sp = kid(s, 'spPr');
      const accent = (n: number) => `#${theme.colours[`accent${(n % 6) + 1}`]}`;
      const own = (shape === 'line' ? theme.fill(kid(sp, 'ln')) : null) ?? theme.fill(sp);
      const one: ChartData['series'][number] = { name: String(points(kid(s, 'tx'))[0] ?? kid(s, 'tx/v')?.textContent ?? ''), values, color: own ?? accent(series.length) };
      const marked = new Map<number, string>();
      for (const d of kids(s, 'dPt')) {
        const c = theme.fill(kid(d, 'spPr'));
        if (c) marked.set(num(att(kid(d, 'idx'), 'val'), -1), c);
      }
      if (marked.size || shape === 'pie' || shape === 'doughnut') one.colors = values.map((_, i) => marked.get(i) ?? accent(i));
      if (shape === 'scatter') {
        const xs = points(kid(s, 'xVal')).map(asNumber);
        if (xs.length && xs.every((x) => x !== null)) one.x = xs as number[];
      }
      // Bars with a line over them: the line keeps its own shape, and its own scale if it has one.
      if (shape === 'line' && kind !== 'line') {
        one.line = true;
        if (axes(plot) !== axes(main)) one.own = true;
      }
      const said = kid(s, 'val/numRef/numCache/formatCode')?.textContent ?? '';
      if (!one.own) fmt ||= said;
      else if (/[%₹$€£¥]/.test(said)) one.fmt = said; // percent beside money
      series.push(one);
    }
  }
  if (!series.length) return null;
  const title = all(kid(root, 'chart/title'), 't').map((t) => t.textContent ?? '').join('').trim();
  const grouping = att(kid(main, 'grouping'), 'val') ?? '';
  return { kind, cats, series: series.slice(0, 8), title, stacked: /stacked/i.test(grouping), ...(/[%₹$€£¥]/.test(fmt) ? { fmt } : {}) };
}
