/* Across the top of a tab that is using a PC: which PC, whether it is
 * reachable, and the way back to Primnox Web. Everything under it is that
 * PC's, so the bar never goes away while it is. */
import { useEffect, useState } from 'react';
import { Button, Caption1, makeStyles, tokens } from '@fluentui/react-components';
import { StatusDot } from '../../app/settings/shared';
import { onUsingChange, usingBackend } from './hub';
import { switchTo } from './using';

const useStyles = makeStyles({
  bar: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingHorizontalM,
    flexWrap: 'wrap',
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalL}`,
    backgroundColor: tokens.colorNeutralBackground3,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    minHeight: '36px',
  },
  words: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, minWidth: 0 },
});

export function RemoteBar() {
  const styles = useStyles();
  const [backend, setBackend] = useState(usingBackend());
  const [, bump] = useState(0);
  useEffect(() => onUsingChange(() => setBackend(usingBackend())), []);
  useEffect(() => backend?.subscribe(() => bump((n) => n + 1)), [backend]);

  const st = backend?.status;
  const name = st?.name || 'your PC';
  // While it tries again the reason stays: "Connecting…" took its place at every try, and for good when the
  // relay turned the tab away.
  const text = !st || (st.state === 'connecting' && !st.message)
    ? `Connecting to ${name}…`
    : st.state === 'online'
      ? `You’re using ${name}. Everything here runs on it.`
      : st.message ?? `${name} isn’t reachable right now.`;
  const tone = st?.state === 'online' ? 'ok' : st?.state === 'offline' ? 'bad' : 'warn';
  return (
    <div className={styles.bar} role="status">
      <span className={styles.words}>
        <StatusDot tone={tone} />
        <Caption1>{text}</Caption1>
      </span>
      <Button size="small" appearance="subtle" onClick={() => switchTo(null)}>
        Back to Primnox Web
      </Button>
    </div>
  );
}
