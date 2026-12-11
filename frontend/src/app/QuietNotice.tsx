import { useEffect, useRef, useState } from 'react';
import { Caption1 } from '@fluentui/react-components';
import { formatElapsed } from '@primnox/ui';

/* How long a running reply may show nothing new before the chat says so. */
export const QUIET_AFTER_MS = 120_000;
const CHECK_EVERY_MS = 5_000;

/* "Nothing new from Primnox for 2 minutes", counting up, for a reply that is
 * still running but has produced no text, step or stage change. `signature`
 * is anything that changes when the reply moves; a change starts the count
 * over. A reply that is waiting in line is not quiet, only waiting. */
export function QuietNotice({ signature, live }: { signature: string; live: boolean }) {
  const last = useRef({ signature, at: Date.now() });
  const [quietMs, setQuietMs] = useState(0);

  if (last.current.signature !== signature) last.current = { signature, at: Date.now() };

  useEffect(() => {
    if (!live) {
      setQuietMs(0);
      return;
    }
    const tick = () => setQuietMs(Date.now() - last.current.at);
    tick();
    const timer = window.setInterval(tick, CHECK_EVERY_MS);
    return () => window.clearInterval(timer);
  }, [live, signature]);

  if (!live || quietMs < QUIET_AFTER_MS) return null;
  return (
    <Caption1 role="status" style={{ color: 'var(--colorNeutralForeground3)' }}>
      Nothing new from Primnox for {formatElapsed(Math.floor(quietMs / 1000))}
    </Caption1>
  );
}
