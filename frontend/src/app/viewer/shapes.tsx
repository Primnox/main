import { useId } from 'react';

/* The shapes PowerPoint names instead of drawing: an arrow, a chevron, a star. Each is cut out
 * of its box, with the handles (adj) its author dragged. Both readers pass only these names. */

const poly = (...p: [number, number][]) => `M${p.map(([x, y]) => `${+x.toFixed(2)} ${+y.toFixed(2)}`).join('L')}Z`;

/** The outline of a named shape in a box `w` by `h`, or null for one not known. */
export function cut(name: string, w: number, h: number, adj: number[] = []): string | null {
  const ss = Math.min(w, h);
  const a = (n: number, or: number) => adj[n] ?? or;
  const star = (points: number, inner: number) =>
    poly(...Array.from({ length: points * 2 }, (_, i): [number, number] => {
      const r = i % 2 ? inner : 1;
      const t = (Math.PI * i) / points - Math.PI / 2;
      return [w / 2 + (w / 2) * r * Math.cos(t), h / 2 + (h / 2) * r * Math.sin(t)];
    }));
  // Shaft across, head at the far end; the other three arrows are this one turned.
  const arrow = (long: number, wide: number, both = false): [number, number][] => {
    const shaft = (wide * (1 - a(0, 0.5))) / 2;
    const head = Math.min(long * (both ? 0.5 : 1), Math.min(long, wide) * a(1, 0.5));
    const far: [number, number][] = [[long - head, shaft], [long - head, 0], [long, wide / 2], [long - head, wide], [long - head, wide - shaft]];
    return both ? [[head, shaft], ...far, [head, wide - shaft], [head, wide], [0, wide / 2], [head, 0]] : [[0, shaft], ...far, [0, wide - shaft]];
  };
  switch (name) {
    case 'triangle':
      return poly([0, h], [w * a(0, 0.5), 0], [w, h]);
    case 'rtTriangle':
      return poly([0, 0], [w, h], [0, h]);
    case 'diamond':
      return poly([w / 2, 0], [w, h / 2], [w / 2, h], [0, h / 2]);
    case 'parallelogram':
      return poly([ss * a(0, 0.25), 0], [w, 0], [w - ss * a(0, 0.25), h], [0, h]);
    case 'trapezoid':
      return poly([0, h], [ss * a(0, 0.25), 0], [w - ss * a(0, 0.25), 0], [w, h]);
    case 'pentagon':
      return poly([w / 2, 0], [w, h * 0.382], [w * 0.809, h], [w * 0.191, h], [0, h * 0.382]);
    case 'hexagon': {
      const x = ss * a(0, 0.25);
      return poly([x, 0], [w - x, 0], [w, h / 2], [w - x, h], [x, h], [0, h / 2]);
    }
    case 'octagon': {
      const x = ss * a(0, 0.29289);
      return poly([x, 0], [w - x, 0], [w, x], [w, h - x], [w - x, h], [x, h], [0, h - x], [0, x]);
    }
    case 'chevron': {
      const x = ss * a(0, 0.5);
      return poly([0, 0], [w - x, 0], [w, h / 2], [w - x, h], [0, h], [x, h / 2]);
    }
    case 'homePlate': {
      const x = ss * a(0, 0.5);
      return poly([0, 0], [w - x, 0], [w, h / 2], [w - x, h], [0, h]);
    }
    case 'rightArrow':
      return poly(...arrow(w, h));
    case 'leftArrow':
      return poly(...arrow(w, h).map(([x, y]): [number, number] => [w - x, y]));
    case 'leftRightArrow':
      return poly(...arrow(w, h, true));
    case 'downArrow':
      return poly(...arrow(h, w).map(([x, y]): [number, number] => [y, x]));
    case 'upArrow':
      return poly(...arrow(h, w).map(([x, y]): [number, number] => [y, h - x]));
    case 'star4':
      return star(4, a(0, 0.125) * 2);
    case 'star5':
      return star(5, 0.382);
    case 'plus': {
      const x = ss * a(0, 0.25);
      return poly([x, 0], [w - x, 0], [w - x, x], [w, x], [w, h - x], [w - x, h - x], [w - x, h], [x, h], [x, h - x], [0, h - x], [0, x], [x, x]);
    }
    case 'wedgeRectCallout': {
      const tip: [number, number] = [w * (0.5 + a(0, -0.20833)), h * (0.5 + a(1, 0.625))];
      const at = tip[0] < w / 2 ? 0.17 : 0.58;
      const down = tip[1] > h / 2;
      return poly([0, 0], ...(down ? [] : ([[w * at, 0], tip, [w * (at + 0.25), 0]] as [number, number][])), [w, 0], [w, h], ...(down ? ([[w * (at + 0.25), h], tip, [w * at, h]] as [number, number][]) : []), [0, h]);
    }
    default:
      return null;
  }
}

/** How far in from each side (left, top, right, bottom) a shape's words start, as shares of the box:
 *  an arrow's point and a triangle's corners have no room for them. */
export function roomIn(name: string | undefined, w: number, h: number, adj: number[] = []): [number, number, number, number] {
  const notch = Math.min(0.4, (Math.min(w, h) * (adj[0] ?? 0.5)) / w);
  const shaft = (1 - (adj[0] ?? 0.5)) / 2;
  switch (name) {
    case 'triangle':
      return [0.25, 0.5, 0.25, 0];
    case 'rtTriangle':
      return [0.08, 0.5, 0.4, 0.08];
    case 'diamond':
      return [0.25, 0.25, 0.25, 0.25];
    case 'star4':
    case 'star5':
      return [0.28, 0.36, 0.28, 0.24];
    case 'hexagon':
    case 'pentagon':
    case 'trapezoid':
    case 'parallelogram':
      return [0.14, name === 'pentagon' ? 0.2 : 0.08, 0.14, 0.08];
    case 'chevron':
      return [notch, 0, notch, 0];
    case 'homePlate':
      return [0, 0, notch / 2, 0];
    case 'rightArrow':
    case 'leftArrow':
    case 'leftRightArrow':
      return [name === 'rightArrow' ? 0 : notch / 2, shaft, name === 'leftArrow' ? 0 : notch / 2, shaft];
    case 'upArrow':
    case 'downArrow':
      return [shaft, 0, shaft, 0];
    default:
      return [0, 0, 0, 0];
  }
}

/** An outline filled and edged as the slide says; the fill is CSS, as everywhere else in a slide. */
export function CutShape({ d, w, h, fill, line, fh, fv }: { d: string; w: number; h: number; fill?: string; line?: { color: string; w: number; dash?: boolean }; fh?: boolean; fv?: boolean }) {
  const id = useId();
  const grad = /^linear-gradient\((-?[\d.]+)deg, (.+)\)$/.exec(fill ?? '');
  const t = ((Number(grad?.[1]) || 0) * Math.PI) / 180;
  const [dx, dy] = [Math.sin(t) / 2, -Math.cos(t) / 2];
  return (
    <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-hidden="true" style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', overflow: 'visible', transform: fh || fv ? `scale(${fh ? -1 : 1}, ${fv ? -1 : 1})` : undefined }}>
      {grad && (
        <linearGradient id={id} x1={0.5 - dx} y1={0.5 - dy} x2={0.5 + dx} y2={0.5 + dy}>
          {grad[2]!.split(/, (?=#|rgba)/).map((s, i) => {
            const [, color, at] = /^(.+) ([\d.]+)%$/.exec(s) ?? [];
            return <stop key={i} offset={`${at ?? 0}%`} stopColor={color} />;
          })}
        </linearGradient>
      )}
      <path d={d} fill={grad ? `url(#${id})` : fill ?? 'none'} stroke={line?.color} strokeWidth={line ? Math.max(1, line.w) : undefined} strokeDasharray={line?.dash ? '6 5' : undefined} vectorEffect="non-scaling-stroke" strokeLinejoin="round" fillRule="evenodd" />
    </svg>
  );
}
