import { useCallback, useEffect, useRef, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { useHost } from '../host';

/* Regenerate a completed reply — a new turn, not a rewrite of this one.
 *
 * `host.retry(turnId)` already existed (CRS §5.2.3) and was already wired to
 * a genuinely completed backend endpoint — `retry_turn()` has no status
 * check, it just re-asks the same user message as a fresh turn referencing
 * this one. It was only ever called from RecoveryBlock, on a FAILED turn.
 * Nothing about it is failure-specific; it was just never exposed on a
 * successful reply. This is that exposure, not new backend work.
 *
 * Mirrors CopyButton's shape on purpose: same size, same states-as-text
 * convention (Regenerating… / Failed), same aria-live announcement — so the
 * two buttons read as one family instead of two different components
 * bolted together.
 */
export function RegenerateButton({ turnId, className = '' }: {
  turnId: string; className?: string;
}) {
  const host = useHost();
  const [state, setState] = useState<'idle' | 'busy' | 'failed'>('idle');
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  const regenerate = useCallback(async () => {
    if (timer.current) clearTimeout(timer.current);
    setState('busy');
    try {
      await host.retry(turnId);
      // No 'done' state: the new turn appears below as its own live turn,
      // which is the actual confirmation. Holding this button in a 'done'
      // state after that would be a second, redundant signal.
      setState('idle');
    } catch {
      setState('failed');
      timer.current = setTimeout(() => setState('idle'), 2000);
    }
  }, [host, turnId]);

  return (
    <button type="button" onClick={regenerate} disabled={state === 'busy'}
      aria-label={state === 'failed' ? 'Regenerate failed' : 'Regenerate reply'}
      className={`px-interactive inline-flex items-center gap-1.5 rounded-lg px-2 py-1
                  text-[11px] text-on-surface/50 hover:text-on-surface
                  hover:bg-on-surface/[0.06] disabled:opacity-50 ${className}`}>
      <RefreshCw size={12} aria-hidden="true" className={state === 'busy' ? 'px-spin' : undefined} />
      <span aria-live="polite">
        {state === 'busy' ? 'Regenerating…' : state === 'failed' ? 'Failed' : 'Regenerate'}
      </span>
    </button>
  );
}
