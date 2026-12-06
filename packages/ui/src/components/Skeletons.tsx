import type { CSSProperties } from 'react';
import './skeletons.css';

/* Skeleton screens: the shape of what is about to appear, drawn before it
 * arrives, so the screen doesn't jump from a spinner to a full page. Each one
 * copies the geometry of the real thing (the chat column, a rail row, a card
 * line), so the content lands where the placeholder was.
 *
 * One lilac sheen sweeps across every block of a skeleton together, and the
 * blocks rise in one after another (skeletons.css). Under reduced motion they
 * sit still. Each skeleton is one status for assistive tech, named by
 * `label`; the blocks themselves are hidden from it. */

function Bar({ w, h = 10, r, style }: { w: string; h?: number; r?: number; style?: CSSProperties }) {
  return <i className="pnx-sk-b" style={{ width: w, height: h, borderRadius: r ?? Math.min(h / 2, 8), ...style }} />;
}

function Shell({ label, className, children }: { label: string; className: string; children: React.ReactNode }) {
  return (
    <div className={`pnx-sk ${className}`} role="status" aria-label={label} aria-busy="true">
      <span className="pnx-sk-sr">{label}</span>
      <div className="pnx-sk-in" aria-hidden="true">
        {children}
      </div>
    </div>
  );
}

/* Widths that read as sentences rather than a barcode, reused in order. */
const LINE_WIDTHS = ['100%', '94%', '97%', '62%', '88%', '100%', '74%'];

/** A conversation opening: your message on the right, the reply's lines on
 *  the left, twice, in the transcript's 680px column. */
export function ConversationSkeleton({ label = 'Opening the conversation…', turns = 2 }: { label?: string; turns?: number }) {
  return (
    <Shell label={label} className="pnx-sk-convo">
      {Array.from({ length: Math.max(0, Math.floor(turns)) }, (_, t) => (
        <div className="pnx-sk-turn" key={t}>
          <Bar w={t % 2 ? '38%' : '52%'} h={t % 2 ? 40 : 60} r={16} style={{ alignSelf: 'flex-end' }} />
          <div className="pnx-sk-lines">
            {LINE_WIDTHS.slice(t, t + (t % 2 ? 3 : 4)).map((w, i) => (
              <Bar key={i} w={w} h={12} />
            ))}
          </div>
        </div>
      ))}
    </Shell>
  );
}

/** A sidebar list arriving: a short group label, then rows the height of the
 *  real ones. `twoLine` for rows with a second line under the title (Code
 *  sessions: name, then "2h ago"). */
export function RailListSkeleton({
  label = 'Loading…',
  rows = 5,
  twoLine = false,
  groups = 1,
}: {
  label?: string;
  rows?: number;
  twoLine?: boolean;
  groups?: number;
}) {
  const total = Math.max(0, Math.floor(rows));
  const groupCount = Math.max(1, Math.min(Math.floor(groups), total || 1));
  const per = Math.max(1, Math.ceil(total / groupCount));
  return (
    <Shell label={label} className="pnx-sk-list">
      {Array.from({ length: groupCount }, (_, g) => (
        <div className="pnx-sk-group" key={g}>
          <Bar w="34%" h={8} />
          {Array.from({ length: Math.max(0, Math.min(per, total - g * per)) }, (_, i) => (
            <div className={`pnx-sk-row${twoLine ? ' two' : ''}`} key={i}>
              <Bar w={['82%', '66%', '74%', '58%', '70%'][(g + i) % 5]} h={10} />
              {twoLine && <Bar w="26%" h={7} />}
            </div>
          ))}
        </div>
      ))}
    </Shell>
  );
}

/** A few lines inside a card, for a panel whose list is on its way. */
export function CardLinesSkeleton({ label = 'Loading…', lines = 3 }: { label?: string; lines?: number }) {
  return (
    <Shell label={label} className="pnx-sk-card">
      {Array.from({ length: Math.max(0, Math.floor(lines)) }, (_, i) => (
        <div className="pnx-sk-cardrow" key={i}>
          <Bar w="28px" h={28} r={8} />
          <div className="pnx-sk-lines">
            <Bar w={['72%', '58%', '80%'][i % 3]} h={10} />
            <Bar w="34%" h={7} />
          </div>
        </div>
      ))}
    </Shell>
  );
}
