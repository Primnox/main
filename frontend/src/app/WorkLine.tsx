/* What Primnox is doing now, on one line: a mark, the words, the time, and › for the steps so far.
 * Chat and Code share it.
 *
 * The words before slide out as the next ones come in, and a light passes over them while the work
 * goes on (.pnx-live-label). Words too long for the line fade out before the time rather than
 * ending in dots. Only the words are announced: a clock in a live region is read out every second. */
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { formatElapsed, PnxChevronRight16 } from '@primnox/ui';

/** Quick steps (a file read in 20 ms) would flicker past: each is held long enough to read. */
export const HOLD_MS = 500;

type Shown = { text: string; mark: ReactNode; was: string | null };

/** The words and their mark, changing together. `vague` words ("Running a tool…", said in the
 *  instant before it is known which) are only shown if nothing better comes. */
function useHeld(text: string, mark: ReactNode, vague: boolean): Shown {
  const [shown, setShown] = useState<Shown>({ text, mark, was: null });
  const since = useRef(0);
  const next = useRef(mark);
  next.current = mark;
  useEffect(() => {
    if (text === shown.text) return undefined;
    const go = () => {
      since.current = Date.now();
      setShown((s) => ({ text, mark: next.current, was: s.text }));
    };
    const left = vague ? HOLD_MS : HOLD_MS - (Date.now() - since.current);
    if (left <= 0) {
      go();
      return undefined;
    }
    const t = window.setTimeout(go, left);
    return () => window.clearTimeout(t);
  }, [text, shown.text, vague]);
  return text === shown.text ? { ...shown, mark } : shown;
}

export function WorkLine({ mark, label, vague = false, secs, note, steps, stepsName = 'the steps', startOpen = false, className }: {
  mark: ReactNode;
  label: string;
  /** The words say little; better ones usually follow at once. */
  vague?: boolean;
  /** Seconds; nothing is shown for the first. */
  secs: number;
  /** Beside the time: "2/5". */
  note?: string;
  /** What › opens; without it the line is only a line. */
  steps?: ReactNode;
  stepsName?: string;
  startOpen?: boolean;
  className?: string;
}) {
  const [open, setOpen] = useState(startOpen);
  const { text, mark: shownMark, was } = useHeld(label, mark, vague);
  const line = (
    <>
      {shownMark}
      {/* The words before are drawn by the stylesheet (data-was), so they are never read out or found. */}
      <span key={text} className="pnx-work-words" data-was={was ?? undefined}>
        <span className="pnx-live-label" role="status">{text}</span>
      </span>
      {(secs > 0 || note) && (
        <span className="pnx-work-time" aria-hidden="true">
          {secs > 0 && <span>{formatElapsed(secs)}</span>}
          {note && <span>{secs > 0 ? ` · ${note}` : note}</span>}
        </span>
      )}
    </>
  );
  if (!steps) return <div className={`pnx-work${className ? ` ${className}` : ''}`}><div className="pnx-work-line">{line}</div></div>;
  return (
    <div className={`pnx-work${className ? ` ${className}` : ''}`}>
      <button type="button" className="pnx-work-line" aria-expanded={open} aria-label={`${text} ${open ? 'Hide' : 'Show'} ${stepsName}`} onClick={() => setOpen((o) => !o)}>
        {line}
        <span className="pnx-work-more" aria-hidden="true"><PnxChevronRight16 /></span>
      </button>
      <Fold open={open}>{steps}</Fold>
    </div>
  );
}

/** Opens by its own height. Closed, what is inside can't be reached or read out. */
function Fold({ open, children }: { open: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // React 18 has no `inert` prop.
    ref.current?.toggleAttribute('inert', !open);
  }, [open]);
  return <div ref={ref} className="pnx-work-fold" data-open={open || undefined} aria-hidden={!open}><div>{children}</div></div>;
}

/** Three steps or more, once done, are one line that opens: what was done, not a wall of it. */
export function StepsDone({ said, startOpen = false, children }: { said: string; startOpen?: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(startOpen);
  useEffect(() => setOpen(startOpen), [startOpen]);
  return (
    <div className="pnx-work">
      <button type="button" className="pnx-work-line" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <span className="pnx-work-said">{said}</span>
        <span className="pnx-work-more" aria-hidden="true"><PnxChevronRight16 /></span>
      </button>
      <Fold open={open}>{children}</Fold>
    </div>
  );
}
