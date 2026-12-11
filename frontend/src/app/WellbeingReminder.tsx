import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, MessageBar, MessageBarActions, MessageBarBody, makeStyles, tokens } from '@fluentui/react-components';
import { WELLBEING_CHANGED, quietWindow, readWellbeing, type Wellbeing } from './wellbeing';

const TICK_MS = 15_000;
const SNOOZE_MS = 10 * 60_000;

const useStyles = makeStyles({
  wrap: {
    position: 'fixed',
    top: tokens.spacingVerticalM,
    left: '50%',
    transform: 'translateX(-50%)',
    zIndex: 1000,
    width: 'min(520px, calc(100vw - 24px))',
    boxShadow: tokens.shadow16,
  },
});

type Notice = { kind: 'break'; minutes: number } | { kind: 'quiet'; label: string };

/* The break and quiet-hours reminders. Time counts only while Primnox is the
   window in front, so leaving it open in the background does not run the clock. */
export function WellbeingReminder() {
  const styles = useStyles();
  const [w, setW] = useState<Wellbeing>(readWellbeing);
  const [notice, setNotice] = useState<Notice | null>(null);
  const usedMs = useRef(0);
  const dueAtMs = useRef(0);
  const quietShownFor = useRef(new Set<string>());

  useEffect(() => {
    const reread = () => {
      const next = readWellbeing();
      setW(next);
      dueAtMs.current = next.breakMinutes * 60_000;
    };
    reread();
    window.addEventListener(WELLBEING_CHANGED, reread);
    return () => window.removeEventListener(WELLBEING_CHANGED, reread);
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => {
      const now = new Date();
      const quiet = quietWindow(w, now);
      if (quiet) {
        const started = new Date(now);
        if (now.getDay() !== quiet.day) started.setDate(started.getDate() - 1);
        const id = `${started.getFullYear()}-${started.getMonth()}-${started.getDate()}`;
        if (!quietShownFor.current.has(id)) {
          quietShownFor.current.add(id);
          setNotice({ kind: 'quiet', label: `${w.quietStart} to ${w.quietEnd}` });
          return;
        }
      }
      if (w.breakMinutes > 0 && document.visibilityState === 'visible' && document.hasFocus()) {
        usedMs.current += TICK_MS;
        if (usedMs.current >= dueAtMs.current) {
          setNotice((cur) => cur ?? { kind: 'break', minutes: Math.round(usedMs.current / 60_000) });
        }
      }
    }, TICK_MS);
    return () => window.clearInterval(timer);
  }, [w]);

  const tookBreak = useCallback(() => {
    usedMs.current = 0;
    dueAtMs.current = w.breakMinutes * 60_000;
    setNotice(null);
  }, [w.breakMinutes]);
  const snooze = useCallback(() => {
    dueAtMs.current = usedMs.current + SNOOZE_MS;
    setNotice(null);
  }, []);

  if (!notice) return null;
  return (
    <div className={styles.wrap} role="status">
      <MessageBar intent="info" layout="multiline">
        <MessageBarBody>
          {notice.kind === 'break'
            ? `You have been using Primnox for about ${notice.minutes} minutes. A short break might help.`
            : `It is your quiet hours (${notice.label}). Primnox will keep working if you want to continue.`}
        </MessageBarBody>
        <MessageBarActions>
          {notice.kind === 'break' ? (
            <>
              <Button size="small" onClick={snooze}>Snooze 10 minutes</Button>
              <Button size="small" appearance="primary" onClick={tookBreak}>I took a break</Button>
            </>
          ) : (
            <Button size="small" appearance="primary" onClick={() => setNotice(null)}>Continue</Button>
          )}
        </MessageBarActions>
      </MessageBar>
    </div>
  );
}
