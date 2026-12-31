import { useState } from 'react';
import { Button, MessageBar, MessageBarActions, MessageBarBody, MessageBarTitle, makeStyles, tokens } from '@fluentui/react-components';
import { PnxDismiss16 } from '@primnox/ui';
import { useSaid } from './fromPrimnox';

const useStyles = makeStyles({
  /* Over the page and not in it: it comes and goes, and nothing under it may jump. Only the message itself takes the pointer. */
  over: { position: 'fixed', top: '44px', left: 0, right: 0, zIndex: 900, display: 'flex', justifyContent: 'center', padding: `0 ${tokens.spacingHorizontalM}`, pointerEvents: 'none' },
  bar: { pointerEvents: 'auto', maxWidth: '640px', width: 'fit-content', boxShadow: tokens.shadow16, overflowWrap: 'anywhere' },
});

const SEEN = 'pnx.said.seen';
const seen = (): string | null => {
  try {
    return localStorage.getItem(SEEN);
  } catch {
    return null;
  }
};

/** A sentence from Primnox's team, for everybody, on the sign-in screen too. Put away once, it stays away; the next one shows. */
export function FromPrimnox() {
  const s = useStyles();
  const { notice } = useSaid();
  const [gone, setGone] = useState(seen);
  if (!notice || notice.id === gone) return null;
  const away = () => {
    try {
      localStorage.setItem(SEEN, notice.id);
    } catch {
      /* then it is away until the next start */
    }
    setGone(notice.id);
  };
  return (
    <div className={s.over}>
      <MessageBar className={s.bar} intent={notice.kind} layout="multiline" politeness="polite">
        <MessageBarBody>
          <MessageBarTitle>From Primnox</MessageBarTitle>
          {notice.text}
        </MessageBarBody>
        <MessageBarActions containerAction={<Button appearance="transparent" size="small" icon={<PnxDismiss16 />} aria-label="Put this message away" onClick={away} />} />
      </MessageBar>
    </div>
  );
}
