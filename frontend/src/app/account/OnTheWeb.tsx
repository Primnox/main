import { useState } from 'react';
import { Body1, Button, Caption1, MessageBar, MessageBarBody, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { api, friendlyError } from '../../lib/crs';
import { useAccount } from './context';

const useStyles = makeStyles({
  panel: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL },
  title: { margin: 0 },
  words: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  lead: { color: tokens.colorNeutralForeground2 },
  fine: { color: tokens.colorNeutralForeground3 },
  list: { margin: 0, paddingLeft: tokens.spacingHorizontalXL, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, color: tokens.colorNeutralForeground2 },
  actions: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalS },
  wide: { flexDirection: 'column', '& > button': { width: '100%' } },
});

/* Whether the chats and the memory on this PC are to be on Primnox Web too. They were two separate stores until 2026-12-30,
 * and people took that for a loss: the chat from the PC wasn't there on the phone. It is asked and not assumed, once for each
 * person, because these are private chats and what happens to them has to be read before it happens: who could open them, what
 * stays, and that deleting works in both places. Said here in full, and again in Settings. */
export function WhatGoes() {
  const styles = useStyles();
  return (
    <div className={styles.words}>
      <Body1 className={styles.lead}>
        You see the same chats, projects, artifacts and memory in both. What you delete in one place is deleted in the other.
      </Body1>
      <ul className={styles.list}>
        <li>An encrypted copy is kept on Primnox’s server. Primnox could open it, unless you set your own passphrase in Primnox Web.</li>
        <li>Incognito chats, chats with a model on this PC, Code sessions and the files themselves stay here.</li>
        <li>If you go on with a chat in Primnox Web, names and numbers in it aren’t hidden from the model, as they are here.</li>
      </ul>
    </div>
  );
}

export function OnTheWebAnswer({ onDone, wide }: { onDone?: () => void; wide?: boolean }) {
  const styles = useStyles();
  const { account, setAccount } = useAccount();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const say = async (on: boolean) => {
    setBusy(true);
    setError(null);
    try {
      await api.setWebSync(on);
      onDone?.();
      setAccount({ ...account, sync_asked: true });
    } catch (e) {
      setError(friendlyError(e));
      setBusy(false);
    }
  };
  return (
    <>
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      <div className={wide ? `${styles.actions} ${styles.wide}` : styles.actions}>
        <Button appearance="primary" size={wide ? 'large' : 'medium'} disabled={busy} onClick={() => void say(true)}>
          Yes, in both places
        </Button>
        <Button size={wide ? 'large' : 'medium'} disabled={busy} onClick={() => void say(false)}>
          No, only on this PC
        </Button>
      </div>
    </>
  );
}

/** For who has used Primnox before; the first screens ask new people (setup/Setup.tsx). */
export function OnTheWeb() {
  const styles = useStyles();
  return (
    <div className={styles.panel}>
      <Title2 as="h1" className={styles.title}>Do you want your chats in Primnox Web too?</Title2>
      <WhatGoes />
      <OnTheWebAnswer />
      <Caption1 className={styles.fine}>You can change this in Settings, under Account.</Caption1>
    </div>
  );
}
