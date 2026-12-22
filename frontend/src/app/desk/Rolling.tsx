/* A figure that changes while you look at it: only the digits that changed roll up into place, as on
 * a station clock. Read aloud whole, not digit by digit. */
const HIDDEN = { position: 'absolute', width: 1, height: 1, margin: -1, overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap' } as const;

export function Rolling({ text, className }: { text: string; className?: string }) {
  return (
    <span className={className}>
      <span style={HIDDEN}>{text}</span>
      <span aria-hidden="true">
        {/* Keyed from the right, so 10 turning into 9 keeps the last place where it is. */}
        {[...text].map((c, i) => <span key={`${text.length - i}${c}`} className="pnx-roll">{c === ' ' ? '\u00a0' : c}</span>)}
      </span>
    </span>
  );
}
