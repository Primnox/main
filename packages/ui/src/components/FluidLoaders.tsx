import { useId, type CSSProperties, type ReactNode } from 'react';
import { PrimnoxMark } from './PrimnoxMark';
import './fluid-loaders.css';

/* Primnox's fluid loaders: one for each kind of waiting, picked by the user
 * from the loader samples. GooSpinner stays the general fallback; these say
 * *what* is being waited on — queued, gathering context, thinking, a tool,
 * reading code in a particular mood, a list arriving, a file moving.
 *
 * All visuals live in fluid-loaders.css. Each loader that merges shapes
 * carries its own SVG filter, as GooSpinner does: a filter referenced from
 * elsewhere in the page vanishes with whatever drew it. Every loader is
 * decorative (aria-hidden); the words next to it are what is announced. */

function useGoo(): [string, ReactNode] {
  // useId gives ":r1:"; a colon in url(#…) is read as part of a URL scheme.
  const id = `pnx-ldgoo-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`;
  const svg = (
    <svg className="pnx-ld-filter" aria-hidden="true" focusable="false">
      <defs>
        <filter id={id} x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur in="SourceGraphic" stdDeviation="1.6" result="b" />
          <feColorMatrix in="b" mode="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 16 -6" result="g" />
          <feBlend in="SourceGraphic" in2="g" />
        </filter>
      </defs>
    </svg>
  );
  return [id, svg];
}

/* A loader drawn at its real size, optionally scaled. The outer box takes the
   scaled room so layout around it stays right. */
function Box({
  w,
  h,
  scale = 1,
  className,
  style,
  children,
}: {
  w: number;
  h: number;
  scale?: number;
  className: string;
  style?: CSSProperties;
  children: ReactNode;
}) {
  return (
    <span className="pnx-ld" aria-hidden="true" style={{ width: w * scale, height: h * scale }}>
      <span
        className={`pnx-ld pnx-ld-scaled ${className}`}
        style={{ ...style, ['--ld-scale' as string]: scale, position: 'absolute', left: 0, top: 0 }}
      >
        {children}
      </span>
    </span>
  );
}

/** Q2 · Queued: a lava lamp, calm on purpose — nothing has started. */
export function QueuedLoader({ scale = 1 }: { scale?: number }) {
  const [id, svg] = useGoo();
  return (
    <Box w={26} h={16} scale={scale} className="pnx-ld-queued" style={{ filter: `url(#${id})` }}>
      {svg}
      <i />
      <i />
    </Box>
  );
}

/** G1b · Gathering context: drops arrive one at a time and the core squashes as each lands. */
export function GatherLoader({ scale = 0.7 }: { scale?: number }) {
  const [id, svg] = useGoo();
  return (
    <Box w={34} h={34} scale={scale} className="pnx-ld-gather" style={{ filter: `url(#${id})` }}>
      {svg}
      <i className="dot core" />
      <i className="dot orb" />
      <i className="dot orb" />
      <i className="dot orb" />
      <i className="dot orb" />
    </Box>
  );
}

/** T4 · Thinking: a drop falls, squashes on impact, and rings spread. */
export function ThinkLoader({ scale = 0.8 }: { scale?: number }) {
  return (
    <Box w={26} h={26} scale={scale} className="pnx-ld-think">
      <i className="drop" />
      <b />
      <b />
    </Box>
  );
}

/** W1 · Writing: the soft caret that sits at the end of the arriving text. */
export function WriteCaret() {
  return <span className="pnx-ld pnx-ld-caret" aria-hidden="true" />;
}

/** R1 · Running a tool: a comet orbits the tool's own icon. */
export function ToolOrbit({ icon, scale = 0.8 }: { icon?: ReactNode; scale?: number }) {
  const [id, svg] = useGoo();
  return (
    <Box w={44} h={44} scale={scale} className="pnx-ld-tool">
      {svg}
      <span className="ic">{icon ?? <i className="dot" style={{ position: 'static', width: 6, height: 6 }} />}</span>
      <span className="orbit" style={{ filter: `url(#${id})` }}>
        <span><i /></span>
        <span><i /></span>
        <span><i /></span>
        <span><i /></span>
      </span>
    </Box>
  );
}

/** Y2 · Waiting for you: a drop resting on the question card's top edge,
 *  hopping now and then. The card must be position: relative. */
export function WaitingPip() {
  return (
    <span className="pnx-ld pnx-ld-wait" aria-hidden="true">
      <i className="shadow" />
      <i className="pip" />
    </span>
  );
}

/** D2+D5 · Drawing a lesson: a glowing pen outlines a small diagram, then each shape fills. */
export function DrawFillLoader({ scale = 1 }: { scale?: number }) {
  return (
    <Box w={160} h={100} scale={scale} className="pnx-ld-draw">
      <svg viewBox="0 0 160 100">
        <path className="ink" d="M58 50 A18 18 0 1 0 22 50 A18 18 0 1 0 58 50 L102 50 L102 32 L138 32 L138 68 L102 68 L102 50" />
      </svg>
      <span className="fill c"><i /></span>
      <span className="fill s"><i /></span>
      <i className="pen" />
    </Box>
  );
}

/* ── Reading code, by mood ───────────────────────────────────────────────── */

export type CodeMood = 'focused' | 'curious' | 'investigating' | 'eager' | 'satisfied';

export const CODE_MOOD_LABEL: Record<CodeMood, string> = {
  focused: 'Reading',
  curious: 'Looking around',
  investigating: 'Investigating',
  eager: 'Reading a lot',
  satisfied: 'Checking its work',
};

/** C1–C5. Which mood comes from what Code is really doing (see codeMoodFor). */
export function CodeReadLoader({ mood, scale = 1 }: { mood: CodeMood; scale?: number }) {
  return (
    <Box w={150} h={62} scale={scale} className={`pnx-ld-code ${mood}`}>
      {mood === 'focused' && <i className="band" />}
      {mood === 'curious' && <i className="scan" />}
      <i className="ln" />
      <i className="ln" />
      <i className="ln" />
      <i className="ln" />
      <i className="ln" />
      {mood === 'investigating' && <i className="lens" />}
      {mood === 'satisfied' && (
        <span className="tick">
          <svg viewBox="0 0 16 16" fill="none" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M3.5 8.5 6.5 11.5 12.5 5" />
          </svg>
        </span>
      )}
    </Box>
  );
}

/** Reading-code mood from the facts Code has, never a guess:
 *  - a failed command or test just before → investigating (hunting the cause)
 *  - reading back a file this session just wrote → satisfied (checking its work)
 *  - search / list / glob → curious (hopping between files)
 *  - a big read, or the third read in a row → eager (taking in a lot)
 *  - otherwise → focused (one file) */
export function codeMoodFor(facts: {
  tool: string;
  afterFailure?: boolean;
  rereadingOwnEdit?: boolean;
  readsInARow?: number;
  bytes?: number;
}): CodeMood {
  const t = facts.tool.toLowerCase();
  if (facts.afterFailure) return 'investigating';
  if (facts.rereadingOwnEdit) return 'satisfied';
  if (/search|grep|glob|list|find|ls/.test(t)) return 'curious';
  if ((facts.readsInARow ?? 0) >= 3 || (facts.bytes ?? 0) > 40_000) return 'eager';
  return 'focused';
}

/* ── Lists, buttons, app start ───────────────────────────────────────────── */

/** S5 · Opening a screen: placeholder rows that pour out of drops, in the
 *  shape of the list that is coming. `flat` drops the icon column. */
export function SkeletonRows({ rows = 3, flat = false, label = 'Loading' }: { rows?: number; flat?: boolean; label?: string }) {
  const widths = [1, 0.72, 0.86, 0.64, 0.9, 0.78];
  return (
    <span className={`pnx-ld pnx-ld-rows${flat ? ' flat' : ''}`} role="progressbar" aria-label={label}>
      {Array.from({ length: rows }, (_, i) => (
        <span className="row" key={i}>
          <i className="av" style={{ animationDelay: `${i * 0.14}s` }} />
          <i className="bar" style={{ flex: widths[i % widths.length], animationDelay: `${i * 0.14}s` }} />
        </span>
      ))}
    </span>
  );
}

export type BusyKind = 'network' | 'local' | 'transfer' | 'long' | 'retry';

/** The busy icon for a button, by what it waits for:
 *  network (B1, goo dots) — the internet or a model;
 *  local (B3, drop ring) — quick work on this PC.
 *  transfer, long and retry dress the whole button instead: see busyButtonClass. */
export function BusyIcon({ kind }: { kind: BusyKind }) {
  const [id, svg] = useGoo();
  if (kind === 'network') {
    return (
      <span className="pnx-ld pnx-ld-dots" aria-hidden="true" style={{ filter: `url(#${id})` }}>
        {svg}
        <i />
        <i />
        <i />
      </span>
    );
  }
  return (
    <span className="pnx-ld pnx-ld-ring" aria-hidden="true">
      <i />
      <i />
    </span>
  );
}

/** Class for a busy button: B2 fill (transfer), B5 edge current (long), B4 jelly (retry). */
export function busyButtonClass(kind: BusyKind, busy: boolean): string | undefined {
  if (!busy) return undefined;
  if (kind === 'transfer') return 'pnx-busy-fill';
  if (kind === 'long') return 'pnx-busy-edge';
  if (kind === 'retry') return 'pnx-busy-jelly';
  return undefined;
}

/** B2 · the liquid that fills a transfer button from behind its label.
 *  `percent` when known; without it the wave rolls through. */
export function BusyFill({ percent }: { percent?: number }) {
  const known = typeof percent === 'number' && Number.isFinite(percent);
  return (
    <span
      className={`pnx-ld pnx-ld-fill${known ? '' : ' indeterminate'}`}
      aria-hidden="true"
      style={known ? { ['--ld-pct' as string]: `${Math.max(0, Math.min(100, percent!))}%` } : undefined}
    >
      <i />
    </span>
  );
}

/** A4 · App start: rings rise, the mark springs up, the name follows. */
export function SplashLoader({ label = 'Starting Primnox…' }: { label?: string }) {
  return (
    <span className="pnx-ld pnx-ld-splash" role="status">
      <span className="rings" aria-hidden="true">
        <b />
        <b />
        <b />
      </span>
      <span className="lock" aria-hidden="true">
        <span className="mark">
          <PrimnoxMark size={44} intro />
        </span>
        <span className="name">PRIMNOX</span>
      </span>
      {/* Said on screen too: a slow start should say what it is doing. */}
      <span className="sub">{label}</span>
    </span>
  );
}

/* ── Background work, and updates ────────────────────────────────────────── */

export type ReadyKind = 'sandbox' | 'memory' | 'provider' | 'model-download' | 'backup';

/** P1–P5 · A small chip for background work, its look chosen by the job, so
 *  two running at once can be told apart. A number only where one is known. */
export function ReadyChip({ kind, label, percent }: { kind: ReadyKind; label: string; percent?: number }) {
  const [id, svg] = useGoo();
  const known = typeof percent === 'number' && Number.isFinite(percent);
  const pct = known ? Math.max(0, Math.min(100, percent!)) : undefined;
  let mark: ReactNode;
  if (kind === 'memory') {
    mark = (
      <span className={`pnx-ld pnx-ld-flask${known ? '' : ' indeterminate'}`} style={known ? { ['--ld-pct' as string]: `${pct}%` } : undefined}>
        <i />
      </span>
    );
  } else if (kind === 'provider') {
    mark = (
      <span className="pnx-ld pnx-ld-dots" style={{ filter: `url(#${id})`, color: 'var(--colorBrandForeground1)' }}>
        {svg}
        <i />
        <i />
        <i />
      </span>
    );
  } else if (kind === 'model-download') {
    mark = (
      <span className="pnx-ld pnx-ld-drip" style={{ width: 48, ['--ld-pct' as string]: `${pct ?? 30}%` }}>
        <i className="run" />
      </span>
    );
  } else if (kind === 'backup') {
    mark = (
      <span className={`pnx-ld pnx-ld-ringp${known ? '' : ' indeterminate'}`} style={{ ['--ld-frac' as string]: known ? pct! / 100 : 0.3 }}>
        <svg viewBox="0 0 18 18">
          <circle className="tr" cx="9" cy="9" r="7" />
          <circle className="pr" cx="9" cy="9" r="7" />
        </svg>
      </span>
    );
  } else {
    mark = (
      <span className="pnx-ld pnx-ld-orb">
        <i />
      </span>
    );
  }
  return (
    <span className="pnx-ld pnx-ld-chip" role="status">
      {kind === 'sandbox' && (
        <span className="lv" aria-hidden="true">
          <i />
        </span>
      )}
      <span aria-hidden="true" style={{ display: 'inline-flex' }}>{mark}</span>
      <span>
        {label}
        {known && kind !== 'sandbox' ? ` ${Math.round(pct!)}%` : ''}
      </span>
    </span>
  );
}

/** U2 · the small update icon while it downloads: a drop falling into a tray. */
export function UpdateDropIcon() {
  return (
    <span className="pnx-ld pnx-ld-tray" aria-hidden="true">
      <i className="dot d" />
      <i className="t" />
    </span>
  );
}

/** U1 · the open update view's progress: a bar filled with a rolling wave. */
export function WaveBar({ percent, label }: { percent: number | null; label: string }) {
  const known = typeof percent === 'number' && Number.isFinite(percent);
  const pct = known ? Math.max(0, Math.min(100, percent!)) : 0;
  return (
    <span
      className={`pnx-ld pnx-ld-wave${known ? '' : ' indeterminate'}`}
      role="progressbar"
      aria-label={label}
      aria-valuemin={known ? 0 : undefined}
      aria-valuemax={known ? 100 : undefined}
      aria-valuenow={known ? Math.round(pct) : undefined}
      style={known ? { ['--ld-pct' as string]: `${pct}%` } : undefined}
    >
      <i />
    </span>
  );
}

/* ── A chat reply's stage ────────────────────────────────────────────────── */

/** The loader for a reply's status, so each stage looks like what it is.
 *  `streaming` and `awaiting_input` have none here: writing shows the caret
 *  at the end of the text, and a question shows the drop on its card. */
export function TurnLoader({ status }: { status: string }) {
  if (status === 'queued') return <QueuedLoader />;
  if (status === 'building_context') return <GatherLoader />;
  if (status === 'tool_running') return <ToolOrbit scale={0.6} />;
  if (status === 'streaming' || status === 'awaiting_input') return null;
  return <ThinkLoader />;
}
