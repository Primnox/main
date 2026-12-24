import { useEffect, useState } from 'react';
import { Button, Caption1, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxDismiss16 } from '@primnox/ui';
import { NOTICE } from '../lib/notice';

/* Shows lib/notice.ts's lines, one at a time, for long enough to read. */
const SHOWN_MS = 6000;

const useStyles = makeStyles({
  host: {
    position: 'fixed',
    left: '50%',
    bottom: '24px',
    translate: '-50% 0',
    zIndex: 1000,
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    maxWidth: 'min(560px, calc(100vw - 32px))',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS} ${tokens.spacingVerticalS} ${tokens.spacingHorizontalL}`,
    borderRadius: '999px',
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground1,
    boxShadow: tokens.shadow16,
  },
});

export function NoticeHost() {
  const styles = useStyles();
  const [text, setText] = useState<string | null>(null);
  useEffect(() => {
    const on = (e: Event) => setText((e as CustomEvent<string>).detail);
    window.addEventListener(NOTICE, on);
    return () => window.removeEventListener(NOTICE, on);
  }, []);
  useEffect(() => {
    if (!text) return;
    const t = window.setTimeout(() => setText(null), SHOWN_MS);
    return () => window.clearTimeout(t);
  }, [text]);
  if (!text) return null;
  return (
    <div className={mergeClasses('pnx-said', styles.host)} role="alert">
      <Caption1>{text}</Caption1>
      <Button appearance="subtle" size="small" icon={<PnxDismiss16 />} aria-label="Dismiss" onClick={() => setText(null)} />
    </div>
  );
}
