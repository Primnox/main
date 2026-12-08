import { useId, type CSSProperties } from 'react';
import './step-glyph.css';

/* Animated icons for what Code is doing, one per kind of step, and the marks
 * a step settles into: a check that draws itself on, a cross with a small
 * shake, a shield for a step a rule blocked. 16px SVG on a 16px box, strokes
 * 1.5 with round ends to sit beside Fluent's own icons; colour comes from the
 * palette (--pnx-main / --pnx-light) like the fluid loaders. Decorative: the
 * words beside them are what is announced. All still under reduced motion
 * (step-glyph.css, last block).
 *
 * The motions were picked from docs/step-icon-options.html. Some steps have
 * more than one, for the situation (nowDoing.ts::stepKind chooses):
 *   helpers: one sent → agents (cards dealt), two or three → agents-few (the
 *     centre reaches to each), four or more → agents-many (all pull at once);
 *   plan: a new list → plan (rows pull out), a list being ticked off or
 *     changed → plan-update (two rows swap);
 *   MCP: a server's first call in a request → mcp-connect (plug in), later
 *     calls → mcp (activity lights). */

export type StepKind =
  | 'read' | 'search' | 'list' | 'edit' | 'run' | 'browse' | 'think'
  | 'plan' | 'plan-update'
  | 'agents' | 'agents-few' | 'agents-many'
  | 'map' | 'schedule' | 'checks'
  | 'mcp' | 'mcp-connect';

const S = { width: 16, height: 16, viewBox: '0 0 16 16', fill: 'none', 'aria-hidden': true, focusable: false } as const;

/* Drops that touch run together: blur, then cut the alpha back hard. */
function Goo({ id }: { id: string }) {
  return (
    <defs>
      <filter id={id} x="-50%" y="-50%" width="200%" height="200%">
        <feGaussianBlur in="SourceGraphic" stdDeviation="0.55" result="b" />
        <feColorMatrix in="b" mode="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 18 -7" result="g" />
        <feBlend in="SourceGraphic" in2="g" />
      </filter>
    </defs>
  );
}

const HELPERS = [
  ['0px', '-5.2px'],
  ['4.5px', '2.6px'],
  ['-4.5px', '2.6px'],
] as const;
const at = (x: string, y: string) => ({ '--x': x, '--y': y }) as CSSProperties;

export function StepGlyph({ kind, className }: { kind: StepKind; className?: string }) {
  const goo = `sg-goo${useId().replace(/:/g, '')}`;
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
      // Found: the glass sweeps along a row; each dot lights as it passes.
      return (
        <svg {...S} className={cls}>
          {[4, 8, 12].map((cx, i) => (
            <circle key={cx} className={`sg-hit sg-hit${i} sg-own`} cx={cx} cy="6" r="1" />
          ))}
          <g className="sg-lens">
            <circle className="sg-frame" cx="8" cy="6" r="3" />
            <path className="sg-frame" d="M10.16 8.16 12.5 10.5" />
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
      // Insert: a new line drops in at the top and pushes the others down.
      return (
        <svg {...S} className={cls}>
          <path className="sg-frame" d="M3.75 1.75h8.5v12.5h-8.5z" />
          <path className="sg-acc sg-new" d="M5.75 5h4.5" />
          <g className="sg-old">
            <path className="sg-frame" d="M5.75 8h4.5" />
            <path className="sg-frame" d="M5.75 11h3" />
          </g>
        </svg>
      );
    case 'run':
      // Scroll: output lines rise up the terminal.
      return (
        <svg {...S} className={cls}>
          <rect className="sg-frame" x="1.75" y="2.75" width="12.5" height="10.5" rx="2" />
          <path className="sg-acc sg-out sg-out0" d="M4.5 0h6" />
          <path className="sg-acc sg-out sg-out1" d="M4.5 0h4" />
          <path className="sg-acc sg-out sg-out2" d="M4.5 0h5" />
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
      // Taffy: each step pulls out, overshoots, and snaps back.
      return (
        <svg {...S} className={cls}>
          {[8.2, 7.2, 6.2].map((w, i) => (
            <g key={i}>
              <circle className="sg-fm" cx="3.2" cy={4 + 4 * i} r="1.2" />
              <rect className={`sg-fa sg-bar sg-bar${i} sg-left`} x="5.8" y={3.3 + 4 * i} width={w} height="1.4" rx="0.7" />
            </g>
          ))}
        </svg>
      );
    case 'plan-update':
      // Reorder: two steps trade places.
      return (
        <svg {...S} className={cls}>
          <g className="sg-rowA">
            <circle className="sg-fa" cx="3.5" cy="4" r="1.2" />
            <path className="sg-acc" d="M7 4h7" />
          </g>
          <g className="sg-rowB">
            <circle className="sg-fm" cx="3.5" cy="8" r="1.2" />
            <path className="sg-frame" d="M7 8h5" />
          </g>
          <circle className="sg-fm" cx="3.5" cy="12" r="1.2" />
          <path className="sg-frame sg-dim" d="M7 12h6" />
        </svg>
      );
    case 'agents':
      // Shuffle: one helper's task dealt out, the next card comes forward.
      return (
        <svg {...S} className={cls}>
          <rect className="sg-frame sg-card sg-card2" x="3.5" y="6.5" width="6.5" height="7.5" rx="1.2" />
          <rect className="sg-frame sg-card sg-card1" x="3.5" y="6.5" width="6.5" height="7.5" rx="1.2" />
          <rect className="sg-acc sg-card" x="3.5" y="6.5" width="6.5" height="7.5" rx="1.2" />
        </svg>
      );
    case 'agents-few':
      // Reach: the centre reaches out to each helper in turn with a gooey arm.
      return (
        <svg {...S} className={cls}>
          <Goo id={goo} />
          <g filter={`url(#${goo})`}>
            <circle className="sg-fm" cx="8" cy="8" r="2.3" />
            {HELPERS.map(([x, y]) => (
              <circle key={x + y} className="sg-fa" cx={8 + parseFloat(x)} cy={8 + parseFloat(y)} r="1.6" />
            ))}
            {HELPERS.map(([x, y], i) => (
              <circle key={i} className={`sg-fm sg-probe sg-probe${i}`} cx="8" cy="8" r="1.1" style={at(x, y)} />
            ))}
          </g>
        </svg>
      );
    case 'agents-many':
      // Tether: helpers on stretchy strands pull outward and spring back.
      return (
        <svg {...S} className={cls}>
          <Goo id={goo} />
          <g filter={`url(#${goo})`}>
            <circle className="sg-fm" cx="8" cy="8" r="2.3" />
            {HELPERS.map(([x, y], i) => (
              <g key={i}>
                <circle className="sg-fm sg-strand" cx="8" cy="8" r="0.85" style={at(x, y)} />
                <circle className="sg-fa sg-helper" cx="8" cy="8" r="1.5" style={at(x, y)} />
              </g>
            ))}
          </g>
        </svg>
      );
    case 'map':
      // Connect: lines reach from block to block, linking them up.
      return (
        <svg {...S} className={cls}>
          <rect className="sg-frame" x="1.5" y="1.5" width="3" height="3" rx="0.6" />
          <rect className="sg-frame sg-box1 sg-own" x="11.5" y="1.5" width="3" height="3" rx="0.6" />
          <rect className="sg-frame sg-box2 sg-own" x="6.5" y="11.5" width="3" height="3" rx="0.6" />
          <path className="sg-acc sg-link1" d="M4.5 3h7" />
          <path className="sg-acc sg-link2" d="M8 4.5v7" />
        </svg>
      );
    case 'schedule':
      // Tick: the hand ticks round, one step at a time.
      return (
        <svg {...S} className={cls}>
          <circle className="sg-frame" cx="8" cy="8" r="6.25" />
          <path className="sg-frame sg-dim sg-thin" d="M8 2.75v1M13.25 8h-1M8 13.25v-1M2.75 8h1" />
          <path className="sg-acc sg-hand" d="M8 8V4" />
          <circle className="sg-fm" cx="8" cy="8" r="0.9" />
        </svg>
      );
    case 'mcp-connect':
      // Plug in: the plug pushes into its socket and sparks.
      return (
        <svg {...S} className={cls}>
          <rect className="sg-frame" x="10" y="4.5" width="4.5" height="7" rx="1" />
          <g className="sg-plug">
            <rect className="sg-acc" x="2.5" y="5.5" width="4" height="5" rx="1" />
            <path className="sg-acc" d="M6.5 6.75h2M6.5 9.25h2M2.5 8H1" />
          </g>
          <path className="sg-acc sg-spark" d="M9.6 3.4l.6-1.3M9.6 12.6l.6 1.3" />
        </svg>
      );
    case 'mcp':
      // Activity: two lights on the socket blink in turn.
      return (
        <svg {...S} className={cls}>
          <rect className="sg-frame" x="1.75" y="2.75" width="12.5" height="10.5" rx="2" />
          <path className="sg-frame" d="M6.25 5.25v2.5M9.75 5.25v2.5" />
          <path className="sg-frame sg-dim sg-thin" d="M4.5 10.75h3" />
          <circle className="sg-led sg-led0" cx="10" cy="10.75" r="0.8" />
          <circle className="sg-led sg-led1" cx="12" cy="10.75" r="0.8" />
        </svg>
      );
    case 'checks':
      // Run down: a dot runs down the checklist; each box turns green as it passes.
      return (
        <svg {...S} className={cls}>
          {[4, 8, 12].map((y, i) => (
            <g key={y}>
              <rect className={`sg-frame sg-thin sg-box sg-box${i}`} x="2" y={y - 1.25} width="2.5" height="2.5" rx="0.6" />
              <path className="sg-frame sg-dim" d={`M6.5 ${y}h7.5`} />
            </g>
          ))}
          <circle className="sg-fa sg-runner" cx="0" cy="0" r="0.7" />
        </svg>
      );
    case 'think':
    default:
      // Wobble: a drop of jelly, wobbling as if just set down.
      return (
        <svg {...S} className={cls}>
          <circle className="sg-fm sg-jelly sg-own" cx="8" cy="8" r="3.6" />
          <circle className="sg-fa sg-shine" cx="6.7" cy="6.7" r="0.9" />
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

/** A step a deny rule or a hook stopped: a shield drops in with a jelly
 *  wobble and a bar slides across it, once. */
export function StepBlocked({ className }: { className?: string }) {
  return (
    <svg {...S} className={`pnx-sg pnx-sg-blocked${className ? ` ${className}` : ''}`}>
      <path className="sg-shield" d="M8 1.75 13.25 3.75V8c0 3-2.25 5.25-5.25 6.25C4.75 13.25 2.5 11 2.5 8V3.75z" />
      <rect className="sg-bar sg-own" x="5" y="7.1" width="6" height="1.8" rx="0.9" />
    </svg>
  );
}
