import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { ComputerSession, ConversationState } from '@primnox/ui';
import { api } from '../lib/crs';
import { controlMode, hwndOf, shellWindow } from '../lib/presence';
import { takeMissedNotes } from './missedNotes';

/* After the last window is let go, the panel stays this long before the
   window grows back, so the last step's tick is seen rather than jumped over —
   and a window approved again straight away does not make it flicker. */
const LEAVE_AFTER_MS = 1200;

/* Whether the window is the compact on-top panel right now.

   It is while the open conversation holds any window, unless the user chose
   the full window for this stretch of control (Expand). The window goes back
   to exactly where it was once nothing is held. Spec:
   .planning/specs/agent-presence-panel.md. */
export function useControlMode(state: ConversationState) {
  const live = useMemo<ComputerSession[]>(
    () => state.turns.flatMap((t) => t.computer).filter((c) => !c.endedAt),
    [state.turns],
  );
  const holding = live.length > 0;
  const target = holding ? hwndOf(live[live.length - 1].handle) : null;
  const [compact, setCompact] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const compactRef = useRef(false);

  useEffect(() => {
    if (holding) {
      if (expanded || compactRef.current) return;
      compactRef.current = true;
      controlMode(true, target).then((ok) => {
        if (ok) setCompact(true);
        else compactRef.current = false;
      });
      return;
    }
    const timer = window.setTimeout(() => {
      setExpanded(false);
      if (!compactRef.current) return;
      compactRef.current = false;
      // The window grows first and the full layout follows: the other way
      // round showed the whole app squeezed into the panel for a moment.
      void controlMode(false).finally(() => setCompact(false));
    }, LEAVE_AFTER_MS);
    return () => window.clearTimeout(timer);
  }, [holding, expanded, target]);

  const expand = useCallback(() => {
    setExpanded(true);
    compactRef.current = false;
    void controlMode(false).finally(() => setCompact(false));
  }, []);

  return { compact, expand, live };
}

/* Tell the backend which window is Primnox, on every (re)connect: a restarted
   backend has forgotten, and a stale handle is refused there anyway. */
export function useShellRegistration(connected: boolean) {
  useEffect(() => {
    if (!connected) return;
    let cancelled = false;
    shellWindow().then((hwnd) => {
      if (!cancelled && hwnd) api.registerShell(hwnd).catch(() => undefined);
    });
    return () => {
      cancelled = true;
    };
  }, [connected]);
}

/* A correction that reached its turn too late — the model had stopped taking
   steps — goes out as an ordinary message, once, so nothing typed is lost.
   Only for a turn seen running here (missedNotes.ts): opening a chat replays
   its events, and an old missed note was sent again. */
export function useMissedNotes(state: ConversationState, send: (text: string) => Promise<void>) {
  const handled = useRef(new Set<string>());
  const seenRunning = useRef(new Set<string>());
  useEffect(() => {
    const { send: out, restore } = takeMissedNotes(state.turns, seenRunning.current, handled.current);
    for (const text of [...out, ...restore]) send(text).catch(() => undefined);
  }, [state.turns, send]);
}
