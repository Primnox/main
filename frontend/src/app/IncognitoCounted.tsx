import { useEffect, useState } from 'react';
import { Caption1, Link, Switch, makeStyles, tokens } from '@fluentui/react-components';
import { api } from '../lib/crs';
import { failed } from '../lib/notice';

/** On unless they say no (backend settings/service.py, account/reply_stats.py; the web's web/backend.ts). */
export const COUNT_KEY = 'privacy.count_incognito';
export const counts = (stored: Record<string, unknown> | undefined): boolean => stored?.[COUNT_KEY] !== 'off';

const useStyles = makeStyles({ quiet: { display: 'block', marginTop: tokens.spacingVerticalM, marginInline: 'auto', color: tokens.colorNeutralForeground3, textAlign: 'center', maxWidth: '460px', textWrap: 'balance', '& button': { fontSize: 'inherit' } } });

/** Whether incognito replies are counted, and how to change it. Null until it is known. */
export function useCounted(): [boolean | null, (on: boolean) => void] {
  const [on, setOn] = useState<boolean | null>(null);
  useEffect(() => {
    let live = true;
    api.settings().then((r) => live && setOn(counts(r.stored)), () => undefined);
    return () => {
      live = false;
    };
  }, []);
  const change = (next: boolean) => {
    const was = on;
    setOn(next);
    api.writeSettings({ [COUNT_KEY]: next ? 'on' : 'off' }).catch((e) => {
      setOn(was);
      failed('That wasn’t saved.')(e);
    });
  };
  return [on, change];
}

/* An incognito chat keeps nothing, and that has to stay true to the word. What is counted of it is said here, where the chat begins and
   before anything is written in it, with the way to stop it beside it (the owner's decision of 2026-12-31). */
export function IncognitoCounted() {
  const styles = useStyles();
  const [on, change] = useCounted();
  if (on === null) return null;
  return (
    <Caption1 className={styles.quiet}>
      {on
        ? 'Primnox only counts that a reply came, from which model and how long it took. No words, and not whose it was. '
        : 'Your incognito replies aren’t counted. '}
      <Link as="button" inline onClick={() => change(!on)}>{on ? 'Don’t count mine' : 'Count them again'}</Link>
    </Caption1>
  );
}

/** The same choice in Settings › Privacy & Security. */
export function CountedSwitch() {
  const [on, change] = useCounted();
  return <Switch checked={on !== false} disabled={on === null} onChange={(_, d) => change(d.checked)} aria-label="Count incognito replies" />;
}
