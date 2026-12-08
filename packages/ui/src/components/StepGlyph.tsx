import './step-glyph.css';

/* Animated icons for what Code is doing, one per kind of step, and the marks
 * a step settles into: a check that draws itself on, a cross with a small
 * shake. 16px SVG strokes so they stay sharp at any zoom; colour comes from
 * the palette (--pnx-main / --pnx-light) like the fluid loaders. Decorative:
 * the words beside them are what is announced. All still under reduced motion
 * (step-glyph.css, last block). */

export type StepKind = 'read' | 'search' | 'list' | 'edit' | 'run' | 'browse' | 'plan' | 'think' | 'agents';

const S = { width: 16, height: 16, viewBox: '0 0 16 16', fill: 'none', 'aria-hidden': true, focusable: false } as const;

export function StepGlyph({ kind, className }: { kind: StepKind; className?: string }) {
  const cls = `pnx-sg pnx-sg-${kind}${className ? ` ${className}` : ''}`;
  switch (kind) {
    case 'read':
      // A page; a highlight scans down its lines.
      return (
        <svg {...S} className={cls}>
          <path className="sg-frame" d="M4 1.75h5.25L12.5 5v9.25H4z" />
          <path className="sg-fold" d="M9.25 1.75V5h3.25" />
          <path className="sg-line" d="M6 7.5h4.5M6 9.75h4.5M6 12h3" />
          <rect className="sg-scan" x="5" y="6.5" width="6.5" height="2" rx="1" />
        </svg>
      );
    case 'search':
      // A magnifier circling, as if looking about.
      return (
        <svg {...S} className={cls}>
          <g className="sg-orbit">
            <circle className="sg-frame" cx="7" cy="7" r="3.75" />
            <path className="sg-frame" d="M9.75 9.75l3.5 3.5" />
            <path className="sg-glint" d="M5.25 6.25a2 2 0 0 1 1.5-1.5" />
          </g>
        </svg>
      );
    case 'list':
      // A folder; rows slide in, one after another.
      return (
        <svg {...S} className={cls}>
          <path className="sg-frame" d="M1.75 4.25a1 1 0 0 1 1-1h3l1.5 1.5h6a1 1 0 0 1 1 1v6.5a1 1 0 0 1-1 1H2.75a1 1 0 0 1-1-1z" />
          <path className="sg-row sg-row1" d="M4.5 8h7" />
          <path className="sg-row sg-row2" d="M4.5 10.25h5" />
        </svg>
      );
    case 'edit':
      // A page being written: the line draws, the caret leads it.
      return (
        <svg {...S} className={cls}>
          <path className="sg-frame" d="M3.75 1.75h8.5v12.5h-8.5z" />
          <path className="sg-line" d="M5.75 5h4.5" />
          <path className="sg-write" d="M5.75 8h4.5M5.75 11h3" pathLength={1} />
          <path className="sg-caret" d="M10.75 6.75v2.5" />
        </svg>
      );
    case 'run':
      // A prompt and a blinking cursor; the chevron nudges forward.
      return (
        <svg {...S} className={cls}>
          <rect className="sg-frame" x="1.75" y="2.75" width="12.5" height="10.5" rx="2" />
          <path className="sg-chev" d="M4.5 6.25 6.75 8 4.5 9.75" />
          <rect className="sg-cursor" x="8" y="9.1" width="3.5" height="1.4" rx=".6" />
        </svg>
      );
    case 'browse':
      // A globe whose meridian turns.
      return (
        <svg {...S} className={cls}>
          <circle className="sg-frame" cx="8" cy="8" r="6.25" />
          <path className="sg-line" d="M1.75 8h12.5" />
          <ellipse className="sg-meridian" cx="8" cy="8" rx="2.75" ry="6.25" />
        </svg>
      );
    case 'plan':
      // Three rows; their ticks draw in turn.
      return (
        <svg {...S} className={cls}>
          {[4, 8, 12].map((y, i) => (
            <g key={y}>
              <path className={`sg-tick sg-tick${i}`} d={`M1.75 ${y} 3 ${y + 1.25} 5.25 ${y - 1.25}`} pathLength={1} />
              <path className="sg-line" d={`M7.25 ${y}h7`} />
            </g>
          ))}
        </svg>
      );
    case 'agents':
      // Helpers out looking: three small satellites circling a centre.
      return (
        <svg {...S} className={cls}>
          <circle className="sg-core" cx="8" cy="8" r="2.1" />
          <circle className="sg-ring" cx="8" cy="8" r="5.6" />
          <g className="sg-sats">
            <circle className="sg-sat" cx="8" cy="2.4" r="1.45" />
            <circle className="sg-sat" cx="12.85" cy="10.8" r="1.45" />
            <circle className="sg-sat" cx="3.15" cy="10.8" r="1.45" />
          </g>
        </svg>
      );
    case 'think':
    default:
      // Four dots breathing in turn round a square.
      return (
        <svg {...S} className={cls}>
          {[
            [5, 5],
            [11, 5],
            [11, 11],
            [5, 11],
          ].map(([cx, cy], i) => (
            <circle key={i} className={`sg-dot sg-dot${i}`} cx={cx} cy={cy} r="1.9" />
          ))}
        </svg>
      );
  }
}

/** The mark a finished step settles into: drawn on once, when it lands. */
export function StepDone({ className }: { className?: string }) {
  return (
    <svg {...S} className={`pnx-sg pnx-sg-done${className ? ` ${className}` : ''}`}>
      <circle className="sg-disc" cx="8" cy="8" r="6.5" />
      <path className="sg-check" d="M5.1 8.2 7.1 10.1 10.9 6" pathLength={1} />
    </svg>
  );
}

export function StepFailed({ className }: { className?: string }) {
  return (
    <svg {...S} className={`pnx-sg pnx-sg-failed${className ? ` ${className}` : ''}`}>
      <circle className="sg-disc" cx="8" cy="8" r="6.5" />
      <path className="sg-cross" d="M5.75 5.75l4.5 4.5M10.25 5.75l-4.5 4.5" pathLength={1} />
    </svg>
  );
}
