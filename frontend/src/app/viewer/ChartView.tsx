/* A chart from a deck or a workbook, drawn from its own numbers and colours. */
export type ChartData = {
  kind: 'column' | 'bar' | 'line' | 'area' | 'pie' | 'doughnut' | 'scatter';
  cats: string[];
  series: { name: string; values: (number | null)[]; color: string; colors?: string[]; x?: number[]; /** Drawn as a line over the bars; `own`: to a scale of its own. */ line?: boolean; own?: boolean; fmt?: string }[];
  title: string;
  stacked: boolean;
  /** The number format its values have in the file. */
  fmt?: string;
};

/** Round steps for an axis that holds `lo` to `hi`: 0, 500, 1000… */
export function steps(lo: number, hi: number, about = 5): number[] {
  const span = hi - lo || Math.abs(hi) || 1;
  const raw = span / about;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const from = Math.floor(lo / step) * step;
  const out: number[] = [];
  for (let v = from; v < hi + step * 0.999 && out.length < 20; v += step) out.push(Number(v.toPrecision(12)));
  return out;
}

/** "₹" or "%" from a number format: enough to say what the numbers are of. */
export function unitOf(fmt = ''): { before: string; after: string; times: number } {
  const part = fmt.split(';')[0]!;
  return part.includes('%') ? { before: '', after: '%', times: 100 } : { before: /[₹$€£¥]/.exec(part.replace(/\[\$([^\]-]*)[^\]]*\]/g, '$1'))?.[0] ?? '', after: '', times: 1 };
}

const brief = (v: number) =>
  Math.abs(v) >= 1e6 ? `${+(v / 1e6).toFixed(1)}M` : Math.abs(v) >= 1e4 ? `${+(v / 1e3).toFixed(1)}K` : v.toLocaleString(undefined, { maximumFractionDigits: 2 });

/** Letters of a name beside a bar. */
const NAME = 28;
const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, Math.max(1, n - 1))}…` : s);

/** `ink` is the colour of the words on what it is drawn on; `font` their size in the drawing's own units. */
export function ChartView({ chart, ink, w = 640, h = 360, font = 13 }: { chart: ChartData; ink: string; w?: number; h?: number; font?: number }) {
  const { kind, cats, title } = chart;
  const over = chart.series.filter((x) => x.line);
  // Bars first, so a line lies on top of them.
  const series = over.length ? [...chart.series.filter((x) => !x.line), ...over] : chart.series;
  const unit = unitOf(chart.fmt);
  const say = (u: typeof unit) => (v: number) => `${v < 0 ? '-' : ''}${u.before}${brief(Math.abs(v * u.times))}${u.after}`;
  const short = say(unit);
  const short2 = say(unitOf(series.find((s) => s.own)?.fmt));
  const round = kind === 'pie' || kind === 'doughnut';
  const keyed = !round && series.length > 1;
  const top = (title ? font * 2.4 : font) + 2;
  const bottom = h - (keyed ? font * 2.2 : font * 0.5);
  const about = `${title || 'Chart'}. ${series
    .map((s) => `${s.name ? `${s.name}: ` : ''}${s.values.map((v, i) => `${cats[i] ?? i + 1} ${v ?? 'none'}`).join(', ')}`)
    .join('. ')}`;
  const text = { fontSize: font, fill: ink };
  const parts: JSX.Element[] = [];

  if (round) {
    const s = series[0]!;
    const values = s.values.map((v) => Math.max(0, v ?? 0));
    const total = values.reduce((a, b) => a + b, 0) || 1;
    const cy = (top + bottom) / 2;
    const r = Math.min((bottom - top) / 2 - font * 0.6, w * 0.24);
    const cx = w * 0.32;
    let a = -Math.PI / 2;
    const row = Math.min(font * 1.9, (bottom - top) / Math.max(values.length, 1));
    const y0 = cy - ((values.length - 1) * row) / 2;
    values.forEach((v, i) => {
      const color = s.colors?.[i] ?? s.color;
      const to = a + (v / total) * Math.PI * 2;
      const inner = kind === 'doughnut' ? r * 0.58 : 0;
      const at = (ang: number, rad: number) => `${cx + Math.cos(ang) * rad} ${cy + Math.sin(ang) * rad}`;
      const big = to - a > Math.PI ? 1 : 0;
      // A whole circle starts where it ends, which an arc draws as nothing.
      const end = v / total > 0.9999 ? to - 0.0001 : to;
      parts.push(
        <path
          key={`s${i}`}
          d={`M${at(a, r)}A${r} ${r} 0 ${big} 1 ${at(end, r)}L${inner ? at(end, inner) : `${cx} ${cy}`}${inner ? `A${inner} ${inner} 0 ${big} 0 ${at(a, inner)}` : ''}Z`}
          fill={color}
        />,
        <g key={`k${i}`} transform={`translate(${w * 0.62} ${y0 + i * row})`}>
          <rect width={font * 0.8} height={font * 0.8} y={-font * 0.7} rx={2} fill={color} />
          <text x={font * 1.4} {...text}>{clip(cats[i] ?? `${i + 1}`, 18)}</text>
          <text x={w * 0.34} textAnchor="end" {...text} opacity={0.7}>{Math.round((v / total) * 100)}%</text>
        </g>,
      );
      a = to;
    });
  } else {
    const n = Math.max(cats.length, ...series.map((s) => s.values.length), 1);
    const across = kind === 'bar';
    const based = series.filter((s) => !s.own);
    const bars = series.filter((s) => !s.line);
    const numbers = (list: typeof series) => list.flatMap((s) => s.values.filter((v): v is number => v !== null));
    const sums = chart.stacked
      ? [...Array.from({ length: n }, (_, i) => bars.reduce((t, s) => t + (s.values[i] ?? 0), 0)), ...numbers(based.filter((s) => s.line))]
      : numbers(based);
    const filled = kind !== 'line' && kind !== 'scatter';
    const ticks = steps(Math.min(filled ? 0 : Infinity, ...(sums.length ? sums : [0])), Math.max(filled ? 0 : -Infinity, ...(sums.length ? sums : [1])), across ? 4 : 5);
    const lo = ticks[0]!;
    const hi = ticks[ticks.length - 1]!;
    const left = across ? Math.min(w * 0.4, Math.max(...cats.map((c) => Math.min(c.length, NAME)), 3) * font * 0.54 + 12) : Math.max(...ticks.map((t) => short(t).length)) * font * 0.6 + 12;
    const apart = series.filter((s) => s.own);
    const second = apart.length ? steps(Math.min(0, ...numbers(apart)), Math.max(...numbers(apart), 0), 4) : [];
    const right = w - font - (second.length ? Math.max(...second.map((t) => short2(t).length)) * font * 0.6 + 8 : 0);
    const base = bottom - font * 1.8;
    const pos = (v: number) => (across ? left + ((v - lo) / (hi - lo || 1)) * (right - left) : base - ((v - lo) / (hi - lo || 1)) * (base - top));
    for (const t of ticks) {
      const p = pos(t);
      parts.push(
        across ? <line key={`g${t}`} x1={p} x2={p} y1={top} y2={base} stroke={ink} opacity={0.12} /> : <line key={`g${t}`} x1={left} x2={right} y1={p} y2={p} stroke={ink} opacity={0.12} />,
        <text key={`t${t}`} x={across ? p : left - 6} y={across ? base + font * 1.4 : p + font * 0.35} textAnchor={across ? 'middle' : 'end'} {...text} opacity={0.65}>{short(t)}</text>,
      );
    }
    const [lo2, hi2] = [second[0] ?? 0, second[second.length - 1] ?? 1];
    const pos2 = (v: number) => base - ((v - lo2) / (hi2 - lo2 || 1)) * (base - top);
    for (const t of second) parts.push(<text key={`r${t}`} x={right + 8} y={pos2(t) + font * 0.35} {...text} opacity={0.65}>{short2(t)}</text>);
    const band = (across ? base - top : right - left) / n;
    const start = across ? top : left;
    const every = across ? 1 : Math.ceil((Math.max(...cats.map((c) => Math.min(c.length, 12)), 1) * font * 0.6) / band);
    if (kind !== 'scatter')
      cats.forEach((c, i) => {
        if (i % every) return;
        const mid = start + band * (i + 0.5);
        parts.push(<text key={`c${i}`} x={across ? left - 8 : mid} y={across ? mid + font * 0.35 : base + font * 1.4} textAnchor={across ? 'end' : 'middle'} {...text} opacity={0.8}>{clip(c, across ? NAME : Math.max(4, Math.floor((band * every) / (font * 0.56))))}</text>);
      });
    if (kind === 'line' || kind === 'area' || kind === 'scatter') {
      series.forEach((s, k) => {
        const xs = s.x?.length ? s.x : null;
        const xlo = xs ? Math.min(...xs) : 0;
        const xhi = xs ? Math.max(...xs) : 1;
        const pts = s.values.map((v, i) => (v === null ? null : ([xs ? left + ((xs[i]! - xlo) / (xhi - xlo || 1)) * (right - left) : start + band * (i + 0.5), pos(v)] as const)));
        const line = pts.reduce((d, p, i) => (p ? `${d}${i && pts[i - 1] ? 'L' : 'M'}${p[0]} ${p[1]}` : d), '');
        const seen = pts.filter((p): p is readonly [number, number] => !!p);
        if (kind === 'area' && seen.length) parts.push(<path key={`a${k}`} d={`${line}L${seen[seen.length - 1]![0]} ${pos(Math.max(lo, 0))}L${seen[0]![0]} ${pos(Math.max(lo, 0))}Z`} fill={s.color} opacity={0.28} />);
        if (kind !== 'scatter') parts.push(<path key={`l${k}`} d={line} fill="none" stroke={s.color} strokeWidth={2.5} strokeLinejoin="round" strokeLinecap="round" />);
        if (kind === 'scatter' || seen.length <= 14) seen.forEach((p, i) => parts.push(<circle key={`p${k}-${i}`} cx={p[0]} cy={p[1]} r={kind === 'scatter' ? 4.5 : 3.2} fill={s.color} />));
      });
    } else {
      const zero = pos(Math.max(lo, 0));
      for (let i = 0; i < n; i++) {
        let up = 0;
        bars.forEach((s, k) => {
          const v = s.values[i];
          if (v === null || v === undefined) return;
          const wide = band * 0.68;
          const thick = chart.stacked ? wide : wide / bars.length;
          const at = start + band * (i + 0.5) - wide / 2 + (chart.stacked ? 0 : k * thick);
          const a = chart.stacked ? pos(up) : zero;
          const b = pos(chart.stacked ? up + v : v);
          up += chart.stacked ? v : 0;
          const size = Math.abs(b - a);
          const r = Math.min(3, size / 2, thick / 4);
          const color = s.colors?.[i] ?? s.color;
          const gap = chart.stacked || bars.length === 1 ? 0 : 1;
          parts.push(
            across ? <rect key={`b${i}-${k}`} x={Math.min(a, b)} y={at + gap} width={size} height={Math.max(1, thick - gap * 2)} rx={r} fill={color} /> : <rect key={`b${i}-${k}`} x={at + gap} y={Math.min(a, b)} width={Math.max(1, thick - gap * 2)} height={size} rx={r} fill={color} />,
          );
          if (series.length === 1 && n <= 12) parts.push(<text key={`v${i}`} x={across ? b + (v < 0 ? -6 : 6) : at + thick / 2} y={across ? at + thick / 2 + font * 0.35 : v < 0 ? b + font * 1.1 : b - 6} textAnchor={across ? (v < 0 ? 'end' : 'start') : 'middle'} {...text}>{short(v)}</text>);
        });
      }
      if (!across) over.forEach((s, k) => {
        const y = s.own ? pos2 : pos;
        const pts = s.values.map((v, i) => (v === null ? null : ([start + band * (i + 0.5), y(v)] as const)));
        parts.push(<path key={`o${k}`} d={pts.reduce((d, p, i) => (p ? `${d}${i && pts[i - 1] ? 'L' : 'M'}${p[0]} ${p[1]}` : d), '')} fill="none" stroke={s.color} strokeWidth={2.5} strokeLinejoin="round" strokeLinecap="round" />);
        if (pts.length <= 14) pts.forEach((p, i) => p && parts.push(<circle key={`q${k}-${i}`} cx={p[0]} cy={p[1]} r={3.2} fill={s.color} />));
      });
    }
    if (keyed) {
      const widths = series.map((s) => clip(s.name || 'Series', 22).length * font * 0.56 + font * 2.6);
      let x = Math.max(left, (w - widths.reduce((a, b) => a + b, 0)) / 2);
      series.forEach((s, k) => {
        parts.push(
          <g key={`e${k}`} transform={`translate(${x} ${h - font * 0.5})`}>
            <rect width={font * 0.8} height={font * 0.8} y={-font * 0.72} rx={2} fill={s.color} />
            <text x={font * 1.2} {...text}>{clip(s.name || 'Series', 22)}</text>
          </g>,
        );
        x += widths[k]!;
      });
    }
  }
  return (
    <svg viewBox={`0 0 ${w} ${h}`} width="100%" height="100%" role="img" aria-label={about} style={{ display: 'block', fontFamily: '"Segoe UI", system-ui, sans-serif' }}>
      {title && <text x={round ? w * 0.04 : font * 0.5} y={font * 1.3} fontSize={font * 1.15} fontWeight={600} fill={ink}>{clip(title, Math.floor(w / (font * 0.62)))}</text>}
      {parts}
    </svg>
  );
}
